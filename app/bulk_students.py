"""إضافة الطلاب بالاسم فقط + توليد بيانات الدخول + التنزيل (PDF/XLSX/CSV/TXT/DOCX/ZIP) + الإرسال (واتساب/تيليجرام).

إضافة إلى النظام الحالي لا بديل عنه: الحسابات تُنشأ في جدول users نفسه (role=student) بلا بريد،
وتُربط بالدفعة (batch) المختارة، وتخضع لعزل المستأجر نفسه (TenantSession).

الأسرار: كلمات المرور تُخزَّن في users كـ Hash فقط. بيانات الدخول الأولية تُحفظ مشفّرة (AES-GCM) في
bulk_jobs لمدة محدودة (bulk_ttl_min) كي يتمكّن المعيد من تنزيل الملفات المتعددة، ثم تُمسح. لا تُسجَّل في السجلات أبداً.
مفاتيح واتساب/تيليجرام متغيرات بيئة على الخادم فقط (WA_TOKEN, WA_PHONE_ID, TG_BOT_TOKEN, TG_BOT_USERNAME)."""
from __future__ import annotations

import base64
import hashlib
import csv
import hmac
import io
import json
import os
import re
import secrets
import threading
import unicodedata as U
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import bulkfmt as F
from . import config as C
from .core import get_db, log, lt, need, rate, set_setting, setting, super_only
from .database import Batch, BulkJob, BulkSend, SessionLocal, User, now
from .security import hash_pw

router = APIRouter()
S = Depends(need("students.manage"))
SUP = Depends(super_only)

DEF = {"bulk_enabled": "1", "bulk_roles": "admin,teacher", "bulk_max": "300", "bulk_formats": "pdf,xlsx,csv,txt,docx",
       "bulk_ttl_min": "60", "bulk_link_min": "30", "bulk_pw_len": "12", "bulk_force_change": "1",
       "bulk_modes": "auto,name,prefix,manual", "bulk_daily_send": "100",
       "wa_enabled": "0", "wa_tpl_link": "", "wa_tpl_cred": "", "wa_lang": "ar", "tg_enabled": "0"}
BULK_KEYS = tuple(DEF)
BULK_ITER = 30_000            # كلمات المرور هنا عشوائية قوية (~69 بت)؛ يُرقّى الـ Hash تلقائياً إلى العدد الكامل عند أول دخول
_PW_ALPHA = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
_UN_ALPHA = "abcdefghjkmnpqrstuvwxyz23456789"
_PHONE = re.compile(r"^\+?[1-9]\d{7,14}$")


def cfg(db, k):
    v = setting(db, k, None)
    return DEF[k] if v in (None, "") else str(v)


def _csv(db, k):
    return [x.strip() for x in cfg(db, k).split(",") if x.strip()]


def _gate(db, me):
    if cfg(db, "bulk_enabled") != "1":
        raise HTTPException(403, "ميزة الإضافة الجماعية معطّلة من إدارة المنصة")
    if me.role not in _csv(db, "bulk_roles"):
        raise HTTPException(403, "هذه الميزة غير متاحة لدورك. تواصل مع إدارة المنصة")


# ───────────────────────── تشفير بيانات الدخول المؤقتة + روابط التنزيل الموقّعة
def _key() -> bytes:
    return hashlib.sha256(("bulk|" + C.APP_SECRET).encode()).digest()


def _seal(job_id: str, obj) -> str:
    n = os.urandom(12)
    return base64.b64encode(n + AESGCM(_key()).encrypt(n, json.dumps(obj, ensure_ascii=False).encode(), job_id.encode())).decode()


def _unseal(job_id: str, s: str):
    raw = base64.b64decode(s)
    return json.loads(AESGCM(_key()).decrypt(raw[:12], raw[12:], job_id.encode()))


def _sign(d: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).decode().rstrip("=")
    return body + "." + hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()[:40]


def _verify(tok: str):
    try:
        body, sig = tok.split(".", 1)
        if not hmac.compare_digest(sig, hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()[:40]):
            return None
        d = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return d if d.get("exp", 0) > now().timestamp() else None
    except Exception:
        return None


def _purge():
    """يمسح بيانات الدخول المنتهية صلاحيتها (على مستوى المنصة، بجلسة غير مقيّدة)."""
    a = SessionLocal()
    try:
        a.query(BulkJob).filter(BulkJob.expires_at < now()).delete(synchronize_session=False)
        a.commit()
    except Exception:
        a.rollback()
    finally:
        a.close()


# ───────────────────────── الأسماء وأسماء المستخدمين وكلمات المرور
_NUM = re.compile(r"^\s*[\d٠-٩]{1,4}\s*[.\-)\]:،]\s+")
_CTRL = re.compile(r"[\u0000-\u001f\u007f-\u009f​-‏‪-‮⁦-⁩﻿]")
MAXN = 120


def clean_name(s: str) -> str:
    s = U.normalize("NFKC", s or "")
    s = _CTRL.sub(" ", s)
    s = _NUM.sub("", s)
    s = re.sub(r"[<>]", "", s)
    return re.sub(r"\s+", " ", s).strip()[:MAXN]


_TR = {"ا": "a", "أ": "a", "إ": "i", "آ": "a", "ء": "", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "dh",
       "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ك": "k",
       "ک": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "ة": "a", "و": "w", "ي": "y", "ى": "a", "ئ": "e", "ؤ": "w", "پ": "p", "چ": "ch",
       "ژ": "zh", "گ": "g", "ٹ": "t", "ڈ": "d", "ڑ": "r", "ں": "n", "ے": "y", "ھ": "h", "ہ": "h", "ی": "y",
       "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l",
       "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh",
       "щ": "sch", "ы": "y", "э": "e", "ю": "yu", "я": "ya"}


def _latin(w: str) -> str:
    out = []
    for ch in w.lower():
        if ch in _TR:
            out.append(_TR[ch])
        else:
            d = U.normalize("NFKD", ch).encode("ascii", "ignore").decode()
            out.append(d if d.isalnum() else "")
    return re.sub(r"[^a-z0-9]", "", "".join(out))


def _from_name(name: str) -> str:
    toks = [t for t in (_latin(w) for w in name.split()) if t]
    toks = [t for t in toks if t not in ("al", "el", "bin", "ibn", "abu")] or toks
    if not toks:
        return ""
    base = toks[0] if len(toks) == 1 else f"{toks[0]}.{toks[-1]}"
    return base[:24]


def _auto() -> str:
    return "s" + "".join(secrets.choice(_UN_ALPHA) for _ in range(7))


def _prefix_ok(p: str) -> str:
    return re.sub(r"[^a-z0-9._]", "", (p or "").lower())[:14]


UN_RE = re.compile(r"^[a-z0-9._]{3,40}$")


def gen_pw(n: int) -> str:
    n = max(8, min(20, n))
    while True:
        p = "".join(secrets.choice(_PW_ALPHA) for _ in range(n))
        if any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p):
            return p


def _taken(cands) -> set:
    cands = list(cands)
    out: set = set()
    a = SessionLocal()
    try:
        for i in range(0, len(cands), 400):
            out |= {r[0] for r in a.query(User.username).filter(User.username.in_(cands[i:i + 400]))}
    finally:
        a.close()
    return out | {C.ADMIN_USER, C.SUPER_USER}


class Row(BaseModel):
    name: str
    username: str = ""


class Opts(BaseModel):
    names: list[Row]
    mode: str = "auto"                  # auto | name | prefix | manual
    prefix: str = ""
    sort: str = "input"                 # input | alpha | alpha_desc | username
    batch_id: int | None = None
    unit_ids: list[int] = []            # لمستخدمي المؤسسات: الوحدات/الفصول التي يُضاف إليها الطلاب
    force_change: bool | None = None
    idem: str = ""


def _inst_scope(db, me, unit_ids, need_unit=True):
    """مستخدم مؤسسة: نفس فحوص بوابة المؤسسات (صلاحية users.manage، النطاق، أدنى رتبة). يرجع (inst, units)."""
    from . import org as O
    O._need(db, me, "users.manage")
    O._below(me, "student")
    paths = O._scope_paths(db, me)
    units_ = O._check_units(db, me, unit_ids, paths)
    if need_unit and paths is not None and not units_:
        raise HTTPException(422, "حدّد وحدة واحدة على الأقل ضمن نطاقك")
    return O, O._inst(db, me), units_, paths


def _plan(db, o: Opts):
    """يطبّع الأسماء ويقترح أسماء مستخدمين فريدة. لا يكتب شيئاً. يرجع (rows, issues)."""
    if o.mode not in ("auto", "name", "prefix", "manual") or o.mode not in _csv(db, "bulk_modes"):
        raise HTTPException(422, "نمط أسماء المستخدمين غير متاح")
    if o.sort not in ("input", "alpha", "alpha_desc", "username"):
        raise HTTPException(422, "ترتيب غير صالح")
    mx = int(cfg(db, "bulk_max"))
    if len(o.names) > mx * 2 + 50:
        raise HTTPException(413, f"الحد الأقصى {mx} طالباً في العملية الواحدة. قسّم القائمة")
    rows, blanks = [], 0
    for i, r in enumerate(o.names, 1):
        nm = clean_name(r.name)
        if not nm:
            blanks += 1
            continue
        rows.append({"n": len(rows) + 1, "input_no": len(rows) + 1, "name": nm, "username": (r.username or "").strip().lower()})
    if not rows:
        raise HTTPException(422, "لم تُدخل أي اسم")
    if len(rows) > mx:
        raise HTTPException(413, f"الحد الأقصى {mx} طالباً في العملية الواحدة (حدّده مدير المنصة). قسّم القائمة")
    seen, dups = {}, []
    for r in rows:
        k = U.normalize("NFKC", r["name"]).casefold()
        if k in seen:
            dups.append({"n": r["n"], "name": r["name"], "same_as": seen[k]})
        else:
            seen[k] = r["n"]
    prefix = _prefix_ok(o.prefix)
    if o.mode == "prefix" and len(prefix) < 2:
        raise HTTPException(422, "اكتب بادئة من حرفين لاتينيين/أرقام على الأقل (مثال: cs101)")
    errors, used = [], set()
    cand_pool = []
    if o.mode == "manual":
        for r in rows:
            u = r["username"]
            if not UN_RE.match(u):
                errors.append({"n": r["n"], "name": r["name"], "error": "اسم المستخدم 3–40 حرفاً: a-z و0-9 و . و _ فقط"})
            elif u in used:
                errors.append({"n": r["n"], "name": r["name"], "error": "اسم المستخدم مكرر في القائمة"})
            used.add(u)
        taken = _taken(used)
        for r in rows:
            if r["username"] in taken and not any(e["n"] == r["n"] for e in errors):
                errors.append({"n": r["n"], "name": r["name"], "error": "اسم المستخدم مستخدم لدى حساب آخر"})
    else:
        for r in rows:
            if o.mode == "name":
                cand_pool.append(_from_name(r["name"]) or _auto())
            elif o.mode == "prefix":
                cand_pool.append("")
            else:
                cand_pool.append(_auto())
        base_set = {c for c in cand_pool if c}
        taken = _taken(base_set | {f"{c}{k}" for c in base_set for k in range(2, 8)})
        k = 0
        pw = max(2, len(str(len(rows))))
        for r, c in zip(rows, cand_pool):
            if o.mode == "prefix":
                while True:
                    k += 1
                    u = f"{prefix}{str(k).zfill(pw)}"
                    if u not in used and u not in _taken([u]):
                        break
            else:
                u, j = c, 1
                while len(u) < 3 or u in used or u in taken:
                    j += 1
                    u = f"{c}{j}" if len(c) >= 3 else _auto()
                    if j > 6:
                        u = _auto()
                        while u in used or u in taken:
                            u = _auto()
                        break
            r["username"] = u
            used.add(u)
    return F.renumber(rows, o.sort), {"errors": errors, "dups": dups, "blanks": blanks}


def _issuer_key(uid) -> str:
    """مفتاح توقيع خاص بكل مُصدِر (مشتق من APP_SECRET + رقمه)؛ لا يُخزَّن ولا يُرسل."""
    return hmac.new(_key(), f"sign|{uid}".encode(), hashlib.sha256).hexdigest()


def _meta(db, me, request, group: str, must: bool, date=None):
    base = (C.SITE_URL or str(request.base_url)).rstrip("/")
    uid = getattr(me, "id", None)
    return {"group": group, "date": date or lt(now(), "%Y-%m-%d"), "teacher": me.name or me.username, "url": base + "/login", "must": must,
            "issuer": uid, "sk": _issuer_key(uid) if uid else ""}


def _group_name(db, batch_id):
    if not batch_id:
        return ""
    b = db.get(Batch, batch_id)
    return b.name if b else ""


# ───────────────────────── المسارات: الإعدادات والمعاينة
@router.get("/api/bulk/config")
def bulk_config(db: Session = Depends(get_db), me=S):
    _gate(db, me)
    tg_linked = bool(setting(db, f"tgchat:{me.id}", None))
    return {"max": int(cfg(db, "bulk_max")), "formats": [f for f in _csv(db, "bulk_formats") if f in F.FORMATS],
            "modes": _csv(db, "bulk_modes"), "ttl_min": int(cfg(db, "bulk_ttl_min")), "link_min": int(cfg(db, "bulk_link_min")),
            "force_change": cfg(db, "bulk_force_change") == "1", "pw_len": int(cfg(db, "bulk_pw_len")),
            "batches": [[b.id, b.name] for b in db.query(Batch).order_by(Batch.id)],
            "wa": {"official": cfg(db, "wa_enabled") == "1" and bool(C.WA_TOKEN and C.WA_PHONE_ID), "tpl_ready": bool(cfg(db, "wa_tpl_link") or cfg(db, "wa_tpl_cred"))},
            "tg": {"official": cfg(db, "tg_enabled") == "1" and bool(C.TG_BOT_TOKEN), "linked": tg_linked, "bot": C.TG_BOT_USERNAME},
            "phone": me.phone or "", "inst": bool(me.institution_id)}


@router.post("/api/bulk/preview")
def bulk_preview(o: Opts, db: Session = Depends(get_db), me=S):
    _gate(db, me)
    rate(f"bulkp:{me.id}", 120, 3600, "طلبات معاينة كثيرة، انتظر قليلاً")
    rows, iss = _plan(db, o)
    return {"rows": [{"n": r["n"], "seq": r["seq"], "name": r["name"], "username": r["username"]} for r in rows], **iss}


# ───────────────────────── الإنشاء (ذرّي + بلا تكرار)
def _view(j: BulkJob, data: dict, replay=False, request=None):
    return {"job": j.id, "count": j.count, "group": j.group, "expires_at": lt(j.expires_at, "%Y-%m-%d %H:%M") if j.expires_at else "",
            "expires_ts": int(j.expires_at.timestamp()) if j.expires_at else 0, "replay": replay,
            "must_change": bool(data.get("must")), "rows": data["rows"]}


@router.post("/api/bulk/create")
def bulk_create(o: Opts, request: Request, db: Session = Depends(get_db), me=S):
    _gate(db, me)
    rate(f"bulkc:{me.id}", 20, 3600, "عمليات إضافة كثيرة خلال ساعة. انتظر قليلاً")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", o.idem or ""):
        raise HTTPException(422, "مفتاح منع التكرار مفقود")
    _purge()
    old = db.query(BulkJob).filter(BulkJob.user_id == me.id, BulkJob.idem == o.idem).first()
    if old:                                              # إعادة الطلب (انقطاع شبكة مثلاً): نُرجع النتيجة نفسها ولا نُنشئ شيئاً
        return _view(old, _unseal(old.id, old.payload), True)
    if o.batch_id and not db.get(Batch, o.batch_id):
        raise HTTPException(404, "الدفعة غير موجودة")
    from .billing import check_limit
    must = cfg(db, "bulk_force_change") == "1" if o.force_change is None else bool(o.force_change)
    group = _group_name(db, o.batch_id)
    O = inst = None
    units_: list = []
    if me.institution_id:
        O, inst, units_, _p = _inst_scope(db, me, o.unit_ids)
        group = "، ".join(x.name for x in units_)[:120] or inst.display_name
    ttl = int(cfg(db, "bulk_ttl_min"))
    for attempt in range(4):
        rows, iss = _plan(db, o)
        if iss["errors"]:
            raise HTTPException(422, "؛ ".join(f'{e["name"]}: {e["error"]}' for e in iss["errors"][:5]))
        check_limit(db, me, "students", len(rows))
        cap = int(setting(db, "max_students", None) or 500)
        have = db.query(User).filter_by(role="student").count()
        if have + len(rows) > cap:
            raise HTTPException(422, f"تتجاوز الحد الأقصى لعدد الطلاب ({cap}). احذف طلاباً غير فعّالين أو اطلب رفع الحد")
        pws = [gen_pw(int(cfg(db, "bulk_pw_len"))) for _ in rows]
        with ThreadPoolExecutor(max_workers=min(8, (os.cpu_count() or 2) * 2)) as ex:
            hashes = list(ex.map(lambda p: hash_pw(p, None, BULK_ITER), pws))
        jid = secrets.token_urlsafe(14)[:20]
        try:
            made = []
            for r, pw, h in zip(rows, pws, hashes):
                r["password"] = pw
                u = User(username=r["username"], email="", name=r["name"], role="student", pw_hash=h, temp_pw="", batch_id=o.batch_id or None,
                         must_change=1 if must else 0, institution_id=me.institution_id or None, inst_role="student" if me.institution_id else "",
                         institution=inst.display_name if inst else "", kind=O.ROLE_AR.get("student", "") if O else "")
                if inst:
                    u.owner_id = O.inst_tenant(db, inst)
                db.add(u)
                made.append(u)
            db.flush()
            if inst:
                from .database import UserUnit
                for u in made:
                    for uid_ in dict.fromkeys(x.id for x in units_):
                        db.add(UserUnit(institution_id=inst.id, user_id=u.id, unit_id=uid_, role="member"))
            j = BulkJob(id=jid, user_id=me.id, idem=o.idem, batch_id=o.batch_id or None, group=group, count=len(rows),
                        payload=_seal(jid, {"rows": rows, "must": must}), expires_at=now() + timedelta(minutes=ttl))
            db.add(j)
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            again = db.query(BulkJob).filter(BulkJob.user_id == me.id, BulkJob.idem == o.idem).first()
            if again:
                return _view(again, _unseal(again.id, again.payload), True)
            if o.mode == "manual" or attempt == 3:
                raise HTTPException(409, "تعارض في أسماء المستخدمين أثناء الإنشاء. لم يُنشأ شيء، أعد المحاولة")
    log(db, "bulk_students_create", "info", me, detail=f"{len(rows)} حساب · نمط {o.mode} · دفعة {group or '-'}", request=request)
    return _view(j, {"rows": rows, "must": must})


@router.post("/api/bulk/reissue")
def bulk_reissue(b: dict, request: Request, db: Session = Depends(get_db), me=S):
    """إعادة إصدار كلمات مرور لطلاب موجودين (القديمة تتوقف فوراً) مع إنشاء ملفات تنزيل جديدة."""
    _gate(db, me)
    rate(f"bulkr:{me.id}", 20, 3600, "عمليات كثيرة، انتظر قليلاً")
    ids = [int(x) for x in (b.get("ids") or []) if str(x).isdigit()][:int(cfg(db, "bulk_max"))]
    idem = str(b.get("idem") or "")
    if not ids or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", idem):
        raise HTTPException(422, "اختر طلاباً")
    _purge()
    old = db.query(BulkJob).filter(BulkJob.user_id == me.id, BulkJob.idem == idem).first()
    if old:
        return _view(old, _unseal(old.id, old.payload), True)
    if me.institution_id:
        _o, _i, _u, paths = _inst_scope(db, me, [], need_unit=False)
        if paths is not None:
            raise HTTPException(403, "إعادة إصدار كلمات المرور لمالك المؤسسة ومديرها فقط")
    us = [u for u in db.query(User).filter(User.id.in_(ids), User.role == "student").order_by(User.id)]
    if not us:
        raise HTTPException(404, "لا طلاب مطابقون")
    must = cfg(db, "bulk_force_change") == "1"
    pws = [gen_pw(int(cfg(db, "bulk_pw_len"))) for _ in us]
    with ThreadPoolExecutor(max_workers=min(8, (os.cpu_count() or 2) * 2)) as ex:
        hashes = list(ex.map(lambda p: hash_pw(p, None, BULK_ITER), pws))
    rows = []
    for i, (u, pw, h) in enumerate(zip(us, pws, hashes), 1):
        u.pw_hash, u.token, u.temp_pw, u.must_change = h, "", "", 1 if must else 0
        rows.append({"n": i, "input_no": i, "name": u.name or u.username, "username": u.username, "password": pw})
    rows = F.renumber(rows, "input")
    jid = secrets.token_urlsafe(14)[:20]
    j = BulkJob(id=jid, user_id=me.id, idem=idem, group=_group_name(db, us[0].batch_id) if len({u.batch_id for u in us}) == 1 else "", count=len(rows),
                payload=_seal(jid, {"rows": rows, "must": must}), expires_at=now() + timedelta(minutes=int(cfg(db, "bulk_ttl_min"))))
    db.add(j)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "تعارض أثناء الحفظ، أعد المحاولة")
    log(db, "bulk_students_reissue", "warn", me, detail=f"{len(rows)} كلمة مرور أُعيد إصدارها", request=request)
    return _view(j, {"rows": rows, "must": must})


def _load(db, me, jid: str):
    _purge()
    j = db.get(BulkJob, jid)
    if not j or j.user_id != me.id:
        raise HTTPException(404, "العملية غير موجودة أو انتهت صلاحية ملفاتها. أعد إصدار كلمات المرور من جدول الطلاب لإنشاء ملفات جديدة")
    return j, _unseal(j.id, j.payload)


@router.get("/api/bulk/jobs")
def bulk_jobs(db: Session = Depends(get_db), me=S):
    _gate(db, me)
    _purge()
    return [{"job": j.id, "count": j.count, "group": j.group, "created": lt(j.created_at, "%Y-%m-%d %H:%M"), "expires": lt(j.expires_at, "%H:%M")}
            for j in db.query(BulkJob).filter(BulkJob.user_id == me.id).order_by(BulkJob.created_at.desc()).limit(10)]


@router.get("/api/bulk/{job}")
def bulk_get(job: str, db: Session = Depends(get_db), me=S):
    _gate(db, me)
    j, d = _load(db, me, job)
    return _view(j, d, True)


# ───────────────────────── التنزيل
def _pick(data, ids: str, sort: str):
    rows = data["rows"]
    if ids:
        want = {int(x) for x in ids.split(",") if x.strip().isdigit()}
        rows = [r for r in rows if r["n"] in want]
    if not rows:
        raise HTTPException(404, "لم يُحدَّد أي طالب")
    return F.renumber(rows, sort if sort in ("input", "alpha", "alpha_desc", "username") else "input")


def _resp(data: bytes, name: str, kind: str) -> Response:
    ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "file"
    return Response(data, media_type=F.MIME[kind], headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{urllib.parse.quote(name)}",
        "Cache-Control": "private, no-store", "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff"})


def _fmt_ok(db, fmt):
    if fmt not in F.FORMATS or fmt not in _csv(db, "bulk_formats"):
        raise HTTPException(422, "هذه الصيغة غير متاحة")


def _render(db, me, request, jid, kind, fmt, ids, sort, seq, lang):
    j, d = _load(db, me, jid)
    _fmt_ok(db, fmt)
    rows = _pick(d, ids, sort)
    meta = _meta(db, me, request, j.group, bool(d.get("must")), lt(j.created_at, "%Y-%m-%d"))
    if lang not in ("ar", "en"):
        lang = "ar"
    stem = F.doc_stem(meta)
    if kind == "file":
        return F.build(fmt, meta, rows, lang), f"{stem}.{fmt}", fmt
    if kind == "zip":
        return F.build_zip(fmt, meta, rows, lang), f"{stem}.zip", "zip"
    r = next((x for x in rows if x["seq"] == seq), None)
    if not r:
        raise HTTPException(404, "الطالب غير موجود في التحديد")
    return F.build_one(fmt, meta, r, lang), F.one_name(meta, r, fmt), fmt


@router.get("/api/bulk/{job}/file")
def bulk_file(job: str, request: Request, fmt: str = "pdf", ids: str = "", sort: str = "input", lang: str = "ar", db: Session = Depends(get_db), me=S):
    _gate(db, me)
    rate(f"bulkd:{me.id}", 200, 3600, "تنزيلات كثيرة، انتظر قليلاً")
    data, name, kind = _render(db, me, request, job, "file", fmt, ids, sort, 0, lang)
    log(db, "bulk_students_export", "info", me, detail=f"{fmt} · ملف واحد", request=request)
    return _resp(data, name, kind)


@router.get("/api/bulk/{job}/one/{seq}")
def bulk_one(job: str, seq: int, request: Request, fmt: str = "pdf", ids: str = "", sort: str = "input", lang: str = "ar", db: Session = Depends(get_db), me=S):
    _gate(db, me)
    rate(f"bulkd:{me.id}", 200, 3600, "تنزيلات كثيرة، انتظر قليلاً")
    data, name, kind = _render(db, me, request, job, "one", fmt, ids, sort, seq, lang)
    return _resp(data, name, kind)


@router.get("/api/bulk/{job}/zip")
def bulk_zip(job: str, request: Request, fmt: str = "pdf", ids: str = "", sort: str = "input", lang: str = "ar", db: Session = Depends(get_db), me=S):
    _gate(db, me)
    rate(f"bulkd:{me.id}", 200, 3600, "تنزيلات كثيرة، انتظر قليلاً")
    data, name, kind = _render(db, me, request, job, "zip", fmt, ids, sort, 0, lang)
    log(db, "bulk_students_export", "info", me, detail=f"{fmt} · ZIP", request=request)
    return _resp(data, name, kind)


@router.get("/api/bulk/{job}/estimate")
def bulk_estimate(job: str, fmt: str = "pdf", ids: str = "", db: Session = Depends(get_db), me=S):
    """عدد الملفات والحجم التقريبي قبل التنزيل (تقدير من متوسط قياسات فعلية، لا من التوليد)."""
    _gate(db, me)
    j, d = _load(db, me, job)
    n = len(_pick(d, ids, "input"))
    one = {"pdf": 3500, "xlsx": 6000, "csv": 300, "txt": 250, "docx": 37000}.get(fmt, 4000)
    whole = {"pdf": 1500 + 450 * n, "xlsx": 5500 + 90 * n, "csv": 120 + 70 * n, "txt": 160 + 110 * n, "docx": 36500 + 160 * n}.get(fmt, 5000)
    return {"count": n, "single_bytes": whole, "zip_files": n, "zip_bytes": int(one * n * 0.9)}


# ───────────────────────── روابط تنزيل مؤقتة موقّعة (للمشاركة عبر الرسائل)
class LinkIn(BaseModel):
    kind: str = "file"                  # file | zip | one
    fmt: str = "pdf"
    ids: str = ""
    sort: str = "input"
    seq: int = 0
    lang: str = "ar"


def _make_link(db, me, request, jid, b: LinkIn):
    _load(db, me, jid)
    _fmt_ok(db, b.fmt)
    if b.kind not in ("file", "zip", "one"):
        raise HTTPException(422, "نوع غير صالح")
    mins = int(cfg(db, "bulk_link_min"))
    exp = int((now() + timedelta(minutes=mins)).timestamp())
    tok = _sign({"j": jid, "u": me.id, "k": b.kind, "f": b.fmt, "i": b.ids[:2000], "s": b.sort, "q": b.seq, "l": b.lang, "exp": exp})
    return (C.SITE_URL or str(request.base_url)).rstrip("/") + "/api/bulk/dl/" + tok, mins


@router.post("/api/bulk/{job}/link")
def bulk_link(job: str, b: LinkIn, request: Request, db: Session = Depends(get_db), me=S):
    _gate(db, me)
    rate(f"bulkl:{me.id}", 60, 3600, "روابط كثيرة، انتظر قليلاً")
    url, mins = _make_link(db, me, request, job, b)
    log(db, "bulk_students_link", "info", me, detail=f"{b.kind}/{b.fmt} صلاحية {mins} د", request=request)
    return {"url": url, "minutes": mins}


@router.get("/api/bulk/dl/{tok}")
def bulk_dl(tok: str, request: Request):
    """تنزيل عبر الرابط الموقّع (بلا تسجيل دخول): صالح لمدة قصيرة، ويتوقف عند انتهاء بيانات العملية."""
    rate(f"bulkdl:{request.client.host if request.client else '-'}", 30, 600, "محاولات كثيرة")
    d = _verify(tok)
    if not d:
        raise HTTPException(410, "الرابط منتهي أو غير صالح")
    a = SessionLocal()
    try:
        _purge()
        j = a.get(BulkJob, d["j"])
        if not j:
            raise HTTPException(410, "انتهت صلاحية الملفات")
        data = _unseal(j.id, j.payload)
        rows = _pick(data, d.get("i", ""), d.get("s", "input"))
        u = a.get(User, d["u"])
        meta = _meta(a, u or type("X", (), {"name": "", "username": "", "id": d.get("u")})(), request, j.group, bool(data.get("must")), lt(j.created_at, "%Y-%m-%d"))
        fmt, lang = d["f"], d.get("l", "ar")
        stem = F.doc_stem(meta)
        if d["k"] == "file":
            return _resp(F.build(fmt, meta, rows, lang), f"{stem}.{fmt}", fmt)
        if d["k"] == "zip":
            return _resp(F.build_zip(fmt, meta, rows, lang), f"{stem}.zip", "zip")
        r = next((x for x in rows if x["seq"] == d.get("q")), None)
        if not r:
            raise HTTPException(404, "غير موجود")
        return _resp(F.build_one(fmt, meta, r, lang), F.one_name(meta, r, fmt), fmt)
    finally:
        a.close()


# ───────────────────────── استيراد الأسماء من ملف (Excel / CSV / TXT)
_NAME_HEAD = re.compile(r"^(اسم|الاسم|اسم الطالب|الطالب|name|full ?name|student( name)?)$", re.I)


def _parse_names(fname: str, raw: bytes, cap: int) -> list[str]:
    ext = (fname.rsplit(".", 1)[-1] if "." in fname else "").lower()
    rows: list[list] = []
    if ext in ("xlsx", "xlsm"):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True, max_row=cap * 3)]
        except Exception:
            raise HTTPException(422, "تعذّر قراءة ملف Excel. تأكد أنه xlsx سليم وغير محمي بكلمة مرور")
    elif ext in ("csv", "txt"):
        for enc in ("utf-8-sig", "cp1256", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        lines = text.splitlines()[: cap * 3]
        sep = next((d for d in (",", ";", "\t") if any(d in x for x in lines[:20])), None)
        rows = list(csv.reader(lines, delimiter=sep)) if sep else [[x] for x in lines]
    else:
        raise HTTPException(422, "صيغة غير مدعومة. استخدم xlsx أو csv أو txt")
    rows = [r for r in rows if r and any(str(c or "").strip() for c in r)]
    if not rows:
        return []
    col = 0
    head = [str(c or "").strip() for c in rows[0]]
    hi = next((i for i, h in enumerate(head) if _NAME_HEAD.match(h)), None)
    if hi is not None:
        col, rows = hi, rows[1:]
    elif len(rows[0]) > 1 and all(re.fullmatch(r"[\d\u0660-\u0669]+", str(r[0] or "").strip() or "x") for r in rows[:5]):
        col = 1                                             # عمود أول للأرقام التسلسلية
    out = []
    for r in rows:
        v = clean_name(str(r[col] if col < len(r) and r[col] is not None else ""))
        if v:
            out.append(v)
    return out[:cap]


class ParseIn(BaseModel):
    name: str = ""
    data: str = ""


@router.post("/api/bulk/parse")
def bulk_parse(b: ParseIn, db: Session = Depends(get_db), me=S):
    _gate(db, me)
    rate(f"bulkp:{me.id}", 30, 600, "محاولات رفع كثيرة، انتظر قليلاً")
    if len(b.data) > 3_000_000:
        raise HTTPException(422, "الملف كبير. الحد 2 م.ب")
    try:
        raw = base64.b64decode(b.data, validate=False)
    except Exception:
        raise HTTPException(422, "ملف غير صالح")
    names = _parse_names(b.name[:120], raw, int(cfg(db, "bulk_max")))
    return {"names": names, "count": len(names)}


# ───────────────────────── التحقق العلني من توقيع البطاقة
def _check_sig(code: str, username: str):
    """يتحقق من (رمز، اسم مستخدم) دون الاعتماد على ملف الدخول: يُرجع (صالح؟، اسم الطالب، اسم المُصدِر، الحالة)."""
    try:
        iss = int(code.split("-", 1)[0])
    except Exception:
        return False, "", "", ""
    a = SessionLocal()
    try:
        exp = F.sign_code({"issuer": iss, "sk": _issuer_key(iss)}, username)
        if not hmac.compare_digest(exp.upper(), code.strip().upper()):
            return False, "", "", ""
        u = a.query(User).filter(User.username == username, User.role == "student").first()
        i = a.get(User, iss)
        if not u or not i or u.owner_id != i.owner_id:
            return False, "", "", ""
        return True, u.name or "", i.name or i.username, u.status
    finally:
        a.close()


@router.get("/api/doc-verify")
def doc_verify(request: Request, u: str = "", c: str = ""):
    rate(f"dv:{request.client.host if request.client else '-'}", 30, 600, "محاولات تحقق كثيرة، انتظر قليلاً")
    ok, name, issuer, st = _check_sig(c[:60], u[:64])
    return {"valid": ok, "student": name if ok else "", "issuer": issuer if ok else "", "active": st == "active" if ok else False}


@router.get("/doc-verify")
def doc_verify_page(request: Request, u: str = "", c: str = ""):
    import html as H
    r = doc_verify(request, u, c) if (u and c) else None
    if r is None:
        body = "<p>أدخل اسم المستخدم ورمز التوقيع المطبوع على البطاقة.</p>"
    elif r["valid"]:
        body = (f'<div class="ok">✔ توقيع صحيح</div><p>الحساب: <b dir="ltr">{H.escape(u)}</b></p><p>الطالب: <b>{H.escape(r["student"])}</b></p>'
                f'<p>أصدرها: <b>{H.escape(r["issuer"])}</b></p><p>حالة الحساب: <b>{"نشط" if r["active"] else "موقوف"}</b></p>'
                '<p class="n">قارن الاسم أعلاه باسم صاحب البطاقة. التوقيع يثبت أن المنصة أصدرت هذا الحساب لهذا المُصدِر، لا أن كلمة المرور المطبوعة ما زالت سارية.</p>')
    else:
        body = '<div class="bad">✘ التوقيع غير صحيح أو غير معروف. لا تقبل هذه البطاقة وأبلغ المعيد.</div>'
    page = ('<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>التحقق من البطاقة</title><style>body{font-family:system-ui,Arial;background:#f3f0fc;margin:0;display:grid;place-items:center;min-height:100vh}'
            '.c{background:#fff;border-radius:14px;padding:26px;max-width:440px;width:92%;box-shadow:0 8px 30px #3b1d8a22}h1{color:#3b1d8a;font-size:20px;margin-top:0}'
            '.ok{background:#e7f8ee;color:#0a6b35;padding:12px;border-radius:8px;font-weight:700}.bad{background:#fde8ec;color:#b00020;padding:12px;border-radius:8px;font-weight:700}'
            '.n{color:#555;font-size:13px}input{width:100%;box-sizing:border-box;padding:10px;margin:4px 0 10px;border:1px solid #ccc;border-radius:8px;font:inherit}'
            'button{background:#5b2fc9;color:#fff;border:0;padding:11px 18px;border-radius:8px;font:inherit;cursor:pointer;width:100%}</style>'
            f'<div class="c"><h1>التحقق من توقيع البطاقة</h1>{body}<form method="get"><label>اسم المستخدم</label><input name="u" dir="ltr" value="{H.escape(u)}">'
            f'<label>رمز التوقيع</label><input name="c" dir="ltr" value="{H.escape(c)}"><button>تحقق</button></form></div></html>')
    return Response(page, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


# ───────────────────────── الإرسال: واتساب (Cloud API) وتيليجرام (Bot API) — حالة حقيقية لكل محاولة
def _mask(p: str) -> str:
    return (p[:3] + "•••" + p[-3:]) if len(p) > 7 else "•••"


def _post_json(url: str, body: dict, headers: dict, timeout=15):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "TransparentTA", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


def _text_for(meta: dict, r: dict) -> str:
    return (f'مرحباً {r["name"]}\nبيانات دخولك{(" إلى " + meta["group"]) if meta.get("group") else ""}:\n'
            f'اسم المستخدم: {r["username"]}\nكلمة المرور: {r["password"]}\nرابط الدخول: {meta["url"]}'
            + ("\nسيُطلب منك تغيير كلمة المرور عند أول دخول." if meta.get("must") else ""))


def _wa_send(db, to: str, kind: str, name: str, link: str, r: dict | None):
    """يُرجع (status, error, provider_id). لا نعلن النجاح إلا بقبول واتساب للرسالة."""
    if not (C.WA_TOKEN and C.WA_PHONE_ID) or cfg(db, "wa_enabled") != "1":
        return "action", "تكامل واتساب الرسمي غير مُفعَّل بعد (يحتاج رقماً معتمداً وقوالب موافَقاً عليها من Meta). استخدم الإرسال اليدوي", ""
    tpl = cfg(db, "wa_tpl_link" if kind == "file" else "wa_tpl_cred")
    if not tpl:
        return "action", "قالب الرسالة غير مضبوط في إعدادات المنصة", ""
    params = [name, link] if kind == "file" else [name, r["username"], r["password"]]
    body = {"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
            "template": {"name": tpl, "language": {"code": cfg(db, "wa_lang")}, "components": [{"type": "body", "parameters": [{"type": "text", "text": str(p)[:300]} for p in params]}]}}
    try:
        st, j = _post_json(f"https://graph.facebook.com/v20.0/{C.WA_PHONE_ID}/messages", body, {"Authorization": "Bearer " + C.WA_TOKEN})
    except Exception:
        return "failed", "تعذّر الاتصال بخدمة واتساب", ""
    if 200 <= st < 300:
        return "sent", "", ((j.get("messages") or [{}])[0].get("id") or "")
    code = ((j.get("error") or {}).get("code"))
    msg = ((j.get("error") or {}).get("message") or "")[:160]
    if code in (131030, 131026):
        return "action", "الرقم غير مسجَّل في واتساب أو لا يقبل الرسائل", ""
    if code in (132000, 132001, 132005, 132012):
        return "action", "قالب الرسالة غير موافَق عليه أو متغيراته غير مطابقة", ""
    return "failed", f"رفضت واتساب الرسالة ({st}{'/' + str(code) if code else ''}) {msg}", ""


def _tg_call(method: str, body: dict):
    return _post_json(f"https://api.telegram.org/bot{C.TG_BOT_TOKEN}/{method}", body, {})


def _tg_doc(chat_id: str, data: bytes, name: str, caption: str):
    b = "----tta" + secrets.token_hex(8)
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'.encode(),
             f'--{b}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'.encode(),
             f'--{b}\r\nContent-Disposition: form-data; name="document"; filename="{re.sub(chr(34), "", name)}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode(), data,
             f"\r\n--{b}--\r\n".encode()]
    req = urllib.request.Request(f"https://api.telegram.org/bot{C.TG_BOT_TOKEN}/sendDocument", b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


class SendIn(BaseModel):
    channel: str                        # whatsapp | telegram
    to: str = "teacher"                 # teacher | student
    seq: int = 0                        # رقم الطالب (عند to=student)
    phone: str = ""
    fmt: str = "pdf"
    sort: str = "input"
    ids: str = ""
    confirm: bool = False
    lang: str = "ar"
    kind: str = "file"                  # file (ملف واحد) | zip (ملف لكل طالب)


def _record(db, me, jid, channel, kind, tkey, mask):
    s = db.query(BulkSend).filter_by(job_id=jid, channel=channel, target_key=tkey).first()
    if s and s.status == "sent":
        return s, True
    if not s:
        s = BulkSend(job_id=jid, user_id=me.id, channel=channel, kind=kind, target_key=tkey, target_mask=mask, status="pending")
        db.add(s)
    s.status, s.error, s.updated_at = "pending", "", now()
    db.commit()
    return s, False


@router.post("/api/bulk/{job}/send")
def bulk_send(job: str, b: SendIn, request: Request, db: Session = Depends(get_db), me=S):
    _gate(db, me)
    if b.kind not in ("file", "zip"):
        raise HTTPException(422, "نوع الإرسال غير صالح")
    if b.channel not in ("whatsapp", "telegram") or b.to not in ("teacher", "student"):
        raise HTTPException(422, "قناة أو مستلم غير صالح")
    if not b.confirm:
        raise HTTPException(422, "يجب تأكيد الإرسال أولاً")
    rate(f"bulks:{me.id}", int(cfg(db, "bulk_daily_send")), 86400, "بلغتَ الحد اليومي للإرسال")
    j, d = _load(db, me, job)
    meta = _meta(db, me, request, j.group, bool(d.get("must")), lt(j.created_at, "%Y-%m-%d"))
    rows = _pick(d, b.ids, b.sort)
    name_t = me.name or me.username
    if b.to == "student":
        r = next((x for x in rows if x["seq"] == b.seq), None)
        if not r:
            raise HTTPException(404, "الطالب غير موجود")
        kind, tkey, name = "text", f"s{r['n']}", r["name"]
    else:
        r, kind, tkey, name = None, "file", "teacher", name_t
    if b.channel == "whatsapp":
        phone = re.sub(r"[\s\-()]", "", b.phone or (me.phone if b.to == "teacher" else ""))
        if not _PHONE.match(phone):
            raise HTTPException(422, "رقم الهاتف غير صالح. اكتبه بالصيغة الدولية مثل +9677XXXXXXXX")
        s, dup = _record(db, me, job, "whatsapp", kind, tkey, _mask(phone))
        if dup:
            return {"status": "sent", "error": "", "dup": True, "mask": s.target_mask}
        link = ""
        if kind == "file":
            link, _ = _make_link(db, me, request, job, LinkIn(kind="file", fmt=b.fmt, ids=b.ids, sort=b.sort, lang=b.lang))
        st, err, pid = _wa_send(db, phone, kind, name, link, r)
        s.status, s.error, s.provider_id, s.updated_at = st, err, pid, now()
        db.commit()
        log(db, "bulk_students_send", "warn" if st != "sent" else "info", me, detail=f"whatsapp/{kind} → {_mask(phone)} : {st}", request=request)
        return {"status": st, "error": err, "mask": s.target_mask}
    # تيليجرام: المستلم يجب أن يكون قد بدأ المحادثة مع البوت (ربط الحساب)
    if cfg(db, "tg_enabled") != "1" or not C.TG_BOT_TOKEN:
        return {"status": "action", "error": "بوت تيليجرام غير مُفعَّل بعد من إدارة المنصة", "mask": ""}
    if b.to != "teacher":
        return {"status": "action", "error": "الإرسال للطالب عبر تيليجرام يتطلب أن يربط الطالب حسابه بالبوت؛ غير مدعوم حالياً. أرسل للمعيد أو استخدم واتساب", "mask": ""}
    chat = setting(db, f"tgchat:{me.id}", None)
    if not chat:
        return {"status": "action", "error": "اربط حسابك ببوت تيليجرام أولاً (زر «ربط تيليجرام»)", "mask": ""}
    zipk = b.kind == "zip"
    # مفتاح التكرار يشمل النوع والصيغة كي لا يمنع إرسالُ PDF إرسالَ Excel أو ZIP لاحقاً
    s, dup = _record(db, me, job, "telegram", b.kind, f"teacher-{b.kind}-{b.fmt}"[:40], "•••")
    if dup:
        return {"status": "sent", "error": "", "dup": True, "mask": "•••"}
    try:
        _fmt_ok(db, b.fmt)
        lang_ = b.lang if b.lang in ("ar", "en") else "ar"
        picked = _pick(d, b.ids, b.sort)
        data = F.build_zip(b.fmt, meta, picked, lang_) if zipk else F.build(b.fmt, meta, picked, lang_)
        stem = F.doc_stem(meta)
        cap = f"بيانات دخول {len(picked)} طالباً" + (" — ملف مستقل وموقّع لكل طالب" if zipk else "") + " — سرّي"
        st_, jj = _tg_doc(str(chat), data, f"{stem}.zip" if zipk else f"{stem}.{b.fmt}", cap)
        ok = 200 <= st_ < 300 and jj.get("ok")
        s.status = "sent" if ok else ("action" if st_ in (400, 403) else "failed")
        s.error = "" if ok else ("أوقفتَ البوت أو حذفتَ المحادثة. أعد ربط الحساب" if st_ in (400, 403) else f"رفض تيليجرام الإرسال ({st_})")
        s.provider_id = str(((jj.get("result") or {}).get("message_id")) or "")
    except HTTPException:
        raise
    except Exception:
        s.status, s.error = "failed", "تعذّر الاتصال بتيليجرام"
    s.updated_at = now()
    db.commit()
    log(db, "bulk_students_send", "info" if s.status == "sent" else "warn", me, detail=f"telegram/{b.kind}/{b.fmt} : {s.status}", request=request)
    return {"status": s.status, "error": s.error, "mask": "•••"}


@router.get("/api/bulk/{job}/sends")
def bulk_sends(job: str, db: Session = Depends(get_db), me=S):
    _gate(db, me)
    return [{"channel": s.channel, "kind": s.kind, "target": s.target_key, "mask": s.target_mask, "status": s.status, "error": s.error,
             "at": lt(s.updated_at, "%H:%M")} for s in db.query(BulkSend).filter(BulkSend.job_id == job, BulkSend.user_id == me.id).order_by(BulkSend.id.desc()).limit(100)]


# ───────────────────────── ربط تيليجرام (البوت يستقبل /start <رمز> ويحفظ chat_id)
def _tg_secret() -> str:
    return os.getenv("TG_WEBHOOK_SECRET", "").strip() or hashlib.sha256(("tg|" + C.APP_SECRET).encode()).hexdigest()[:32]


@router.post("/api/bulk-tg/link")
def tg_link(db: Session = Depends(get_db), me=S):
    _gate(db, me)
    if cfg(db, "tg_enabled") != "1" or not (C.TG_BOT_TOKEN and C.TG_BOT_USERNAME):
        raise HTTPException(409, "بوت تيليجرام غير مُفعَّل بعد من إدارة المنصة")
    tok = secrets.token_urlsafe(9)
    set_setting(db, f"tglink:{tok}", f"{me.id}|{int(now().timestamp()) + 900}", None)
    return {"url": f"https://t.me/{C.TG_BOT_USERNAME}?start={tok}", "minutes": 15}


@router.get("/api/bulk-tg/status")
def tg_status(db: Session = Depends(get_db), me=S):
    return {"linked": bool(setting(db, f"tgchat:{me.id}", None))}


@router.post("/api/tg/webhook/{secret}")
async def tg_webhook(secret: str, request: Request):
    if not hmac.compare_digest(secret, _tg_secret()):
        raise HTTPException(404, "غير موجود")
    try:
        upd = await request.json()
        m = upd.get("message") or {}
        txt = (m.get("text") or "").strip()
        chat = (m.get("chat") or {}).get("id")
        legacy = txt.startswith("/start ") and len(txt.split(" ", 1)[1].strip()) < 20       # رمز ربط إرسال الملفات القديم (قصير)؛ الرموز الأطول للبوت الذكي
        if not legacy:
            from starlette.concurrency import run_in_threadpool
            from .routers import telegram as _tgbot
            await run_in_threadpool(_tgbot.handle_update, request, upd)
            return {"ok": True}
        if chat and txt.startswith("/start "):
            tok = txt.split(" ", 1)[1].strip()[:40]
            a = SessionLocal()
            try:
                from .database import Setting
                row = a.get(Setting, f"tglink:{tok}")
                if row and "|" in row.value:
                    uid, exp = row.value.split("|", 1)
                    if int(exp) > now().timestamp():
                        k = f"tgchat:{int(uid)}"
                        old = a.get(Setting, k)
                        if old:
                            old.value = str(chat)
                        else:
                            a.add(Setting(key=k, value=str(chat)))
                        a.delete(row)
                        a.commit()
                        await _tg_reply(chat, "تم ربط حسابك بنجاح ✓ يمكنك الآن استلام ملفات بيانات الدخول هنا.")
                        return {"ok": True}
            finally:
                a.close()
            await _tg_reply(chat, "رابط الربط منتهي أو غير صالح. ارجع إلى المنصة واطلب رابطاً جديداً.")
    except Exception:
        pass
    return {"ok": True}


async def _tg_reply(chat, text):
    from starlette.concurrency import run_in_threadpool
    if C.TG_BOT_TOKEN:
        try:
            await run_in_threadpool(_tg_call, "sendMessage", {"chat_id": chat, "text": text})
        except Exception:
            pass


# ───────────────────────── لوحة مدير المنصة
@router.get("/api/super/bulk/status")
def sup_status(request: Request, db: Session = Depends(get_db), _=SUP):
    return {"wa_env": bool(C.WA_TOKEN and C.WA_PHONE_ID), "tg_env": bool(C.TG_BOT_TOKEN and C.TG_BOT_USERNAME),
            "tg_webhook": (C.SITE_URL or str(request.base_url)).rstrip("/") + "/api/tg/webhook/" + "•" * 8}


@router.post("/api/super/bulk/tg-webhook")
def sup_tg_webhook(request: Request, db: Session = Depends(get_db), me=SUP):
    if not C.TG_BOT_TOKEN:
        raise HTTPException(409, "اضبط TG_BOT_TOKEN في متغيرات البيئة أولاً")
    base = (C.SITE_URL or str(request.base_url)).rstrip("/")
    if not base.startswith("https://"):
        raise HTTPException(409, "تيليجرام يتطلب رابطاً https عاماً. اضبط SITE_URL")
    st, j = _tg_call("setWebhook", {"url": f"{base}/api/tg/webhook/{_tg_secret()}", "allowed_updates": ["message"]})
    log(db, "tg_webhook", "warn", me, detail=f"{st}", request=request, owner=None)
    if not (200 <= st < 300 and j.get("ok")):
        raise HTTPException(502, "رفض تيليجرام تسجيل Webhook: " + str(j.get("description", st))[:160])
    return {"ok": True}
