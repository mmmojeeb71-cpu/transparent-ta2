"""طبقة بيانات المزامنة الثنائية الدقيقة (v2) للمعيد الأصل: تصدير/استيراد السجلات بمفاتيح طبيعية ثابتة بين القاعدتين.

المبدأ: الأرقام الداخلية (id) تختلف بين اللابتوب والسحابة، لذلك كل سجل يُعرَّف بمفتاح طبيعي (اسم الطالب، معرّف المحاضرة uid …)
والعلاقات تُكتب بالمفاتيح لا بالأرقام. نفس الدوال تعمل على الطرفين (اللابتوب يستدعيها مباشرة، والسحابة عبر نقاط /api/sync/v2).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from . import storage
from .core import primary_id, username_taken
from .database import (Attempt, Attendance, Batch, Comment, Event, Grant, LabSession, Link, Material, Quiz, Subject, User)

KINDS = ["batch", "student", "subject", "session", "quiz", "material", "link", "grant", "comment", "attendance", "attempt", "event"]
APPEND_ONLY = {"event"}
SEP = "\x1f"
PRIMARY = "@primary"                                  # المعيد الأصل (اسم حسابه قد يختلف بين الجهازين)
MAX_FILE = 60 * 1024 * 1024


def _d(x):
    return x.replace(microsecond=0).isoformat() if x else None


def _pd(s):
    return datetime.fromisoformat(s) if s else None


def rhash(rec: dict) -> str:
    return hashlib.sha1(json.dumps(rec, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()).hexdigest()[:24]


def khash(kind: str, key: str) -> str:
    return hashlib.sha1((kind + SEP + key).encode()).hexdigest()


class Ctx:
    """خرائط البحث لمرة واحدة (بدل استعلام لكل سجل): الأرقام ↔ المفاتيح الطبيعية."""

    def __init__(self, db):
        self.pid = primary_id(db)
        self.batch = {b.id: b.name for b in db.query(Batch)}
        self.batch_id = {v: k for k, v in self.batch.items()}
        self.user = {}
        for u in db.query(User):
            self.user[u.id] = PRIMARY if u.id == self.pid else u.username
        self.user_id = {v: k for k, v in self.user.items()}
        self.session = {s.id: s.uid for s in db.query(LabSession)}
        self.session_id = {v: k for k, v in self.session.items()}
        self.quiz = {q.id: q.uid for q in db.query(Quiz)}
        self.quiz_id = {v: k for k, v in self.quiz.items()}
        self.subject = {}
        for s in db.query(Subject).order_by(Subject.id):
            k = subject_key(s, self.batch)
            while k in self.subject.values():
                k += "#"
            self.subject[s.id] = k
        self.subject_id = {v: k for k, v in self.subject.items()}
        self.material = {m.id: material_key(m) for m in db.query(Material)}
        self.material_id = {v: k for k, v in self.material.items()}


def subject_key(s, batch) -> str:
    return SEP.join([s.name or "", batch.get(s.batch_id, ""), s.code or ""])


def material_key(m) -> str:
    return ("f" + SEP + (m.url or "")) if m.kind == "file" else SEP.join(["l", m.kind or "", m.url or "", m.title or ""])


# ─────────────────────────── التصدير: مفتاح → سجل
def export(db, kind: str, cx: Ctx | None = None, keys=None) -> dict:
    cx = cx or Ctx(db)
    out: dict = {}
    want = set(keys) if keys is not None else None

    def put(k, rec):
        if want is None or k in want:
            out[k] = rec

    if kind == "batch":
        for b in db.query(Batch):
            put(b.name or "", {"name": b.name or ""})
    elif kind == "student":
        for u in db.query(User).filter(User.role == "student"):
            put(u.username, {"username": u.username, "email": u.email or "", "name": u.name or "", "pw_hash": u.pw_hash,
                             "temp_pw": u.temp_pw or "", "status": u.status or "active", "batch": cx.batch.get(u.batch_id, ""),
                             "phone": u.phone or "", "note": u.note or "", "gender": u.gender or "", "created_at": _d(u.created_at)})
    elif kind == "subject":
        for s in db.query(Subject).order_by(Subject.id):
            k = subject_key(s, cx.batch)
            while k in out:
                k += "#"
            put(k, {"name": s.name or "", "code": s.code or "", "batch": cx.batch.get(s.batch_id, ""), "description": s.description or ""})
    elif kind == "session":
        for s in db.query(LabSession):
            put(s.uid, {"uid": s.uid, "title": s.title or "", "created_at": _d(s.created_at), "att_mode": s.att_mode or "local",
                        "att_until": _d(s.att_until), "att_opened_at": _d(s.att_opened_at), "att_total": s.att_total or 0,
                        "late_after": s.late_after or 0, "req_code": s.req_code or 0, "batch": cx.batch.get(s.batch_id, ""),
                        "subject": cx.subject.get(s.subject_id, "")})
    elif kind == "quiz":
        for q in db.query(Quiz):
            put(q.uid, {"uid": q.uid, "session": cx.session.get(q.session_id, ""), "title": q.title or "", "duration": q.duration or 0,
                        "count": q.count or 0, "questions": q.questions or "[]", "opts": q.opts or "{}"})
    elif kind == "material":
        for m in db.query(Material):
            put(material_key(m), {"title": m.title or "", "kind": m.kind or "", "url": m.url or "", "filename": m.filename or "",
                                  "size": m.size or 0, "downloadable": m.downloadable if m.downloadable is not None else 1,
                                  "downloads": m.downloads or 0, "sort_order": m.sort_order or 0, "subject": cx.subject.get(m.subject_id, ""),
                                  "uploader": cx.user.get(m.uploader_id, ""), "created_at": _d(m.created_at)})
    elif kind == "link":
        for l in db.query(Link):
            k = SEP.join([l.platform or "", l.url or "", cx.batch.get(l.batch_id, ""), cx.subject.get(l.subject_id, "")])
            put(k, {"platform": l.platform or "other", "title": l.title or "", "url": l.url or "",
                    "batch": cx.batch.get(l.batch_id, ""), "subject": cx.subject.get(l.subject_id, "")})
    elif kind == "grant":
        for g in db.query(Grant):
            k = SEP.join([g.perm or "", cx.user.get(g.user_id, "") if g.user_id else "", cx.batch.get(g.batch_id, "") if g.batch_id else ""])
            put(k, {"perm": g.perm or "", "user": cx.user.get(g.user_id, "") if g.user_id else "",
                    "batch": cx.batch.get(g.batch_id, "") if g.batch_id else "", "expires_at": _d(g.expires_at),
                    "note": g.note or "", "created_at": _d(g.created_at)})
    elif kind == "comment":
        for c in db.query(Comment):
            mk = cx.material.get(c.material_id)
            if not mk:
                continue
            tx = c.text or ""
            k = SEP.join([mk, cx.user.get(c.user_id, ""), _d(c.created_at) or "", hashlib.sha1(tx.encode()).hexdigest()[:10]])
            put(k, {"material": mk, "user": cx.user.get(c.user_id, ""), "text": tx, "created_at": _d(c.created_at)})
    elif kind == "attendance":
        for a in db.query(Attendance):
            s, u = cx.session.get(a.session_id), cx.user.get(a.user_id)
            if s and u:
                put(s + SEP + u, {"session": s, "user": u, "status": a.status or "present", "method": a.method or "local",
                                  "source": a.source or "local", "at": _d(a.at), "ip": a.ip or "", "note": a.note or "",
                                  "fp": a.fp or "", "via_code": a.via_code or 0})
    elif kind == "attempt":
        for t in db.query(Attempt).filter(Attempt.submitted_at != None):          # noqa: E711  (المنتهية فقط؛ الجارية تبقى في مكانها)
            q, u = cx.quiz.get(t.quiz_id), cx.user.get(t.user_id)
            if q and u:
                put(q + SEP + u, {"quiz": q, "user": u, "started_at": _d(t.started_at), "submitted_at": _d(t.submitted_at),
                                  "score": t.score or 0, "total": t.total or 0, "tab_id": t.tab_id or "", "answers": t.answers or "{}",
                                  "violations": t.violations or 0, "auto": t.auto or 0, "ip": t.ip or "",
                                  "answers_log": t.answers_log or "[]", "gaps": t.gaps or 0, "blocked": t.blocked or 0,
                                  "tab_switches": t.tab_switches or 0, "ip_changes": t.ip_changes or 0, "fp": t.fp or "",
                                  "risk": t.risk or 0, "flags": t.flags or "[]", "invalid": t.invalid or 0})
    elif kind == "event":
        for e in db.query(Event).order_by(Event.id.desc()).limit(20000):
            put(e.uid, {"uid": e.uid, "at": _d(e.at), "severity": e.severity, "kind": e.kind, "actor_name": e.actor_name or "",
                        "target": e.target or "", "detail": e.detail or "", "ip": e.ip or "", "ua": e.ua or "", "node": e.node or "local"})
    return out


def digest(db, kind: str, cx: Ctx | None = None) -> dict:
    """مفتاح → بصمة (الأحداث ثابتة لا تتغير فبصمتها ثابتة دون قراءة تفاصيلها)."""
    if kind == "event":
        return {e[0]: "1" for e in db.query(Event.uid).order_by(Event.id.desc()).limit(20000)}
    return {k: rhash(r) for k, r in export(db, kind, cx).items()}


# ─────────────────────────── دمج تعديلين متعارضين
def merge(kind: str, l: dict, r: dict) -> dict:
    """يرجع سجلاً واحداً من نسختين مختلفتين. الافتراضي: الأحدث وفق ختم زمني إن وُجد، وإلا نسخة اللابتوب (المرجع)."""
    if kind == "material":
        out = dict(l)
        out["downloads"] = max(l.get("downloads", 0), r.get("downloads", 0))
        return out
    if kind == "attendance":
        if (l.get("method") == "manual") != (r.get("method") == "manual"):
            return l if l.get("method") == "manual" else r         # تعديل المعيد اليدوي يغلب
        return l if (l.get("at") or "") >= (r.get("at") or "") else r
    if kind == "attempt":
        return l if (l.get("submitted_at") or "") >= (r.get("submitted_at") or "") else r
    if kind == "student":
        out = dict(l)
        if (r.get("status") == "suspended") and l.get("status") != "suspended":
            out["status"] = "suspended"                           # الإيقاف أحوط: لا يُلغى تلقائياً
        return out
    return l


# ─────────────────────────── التطبيق
def _refs_ok(kind, rec, cx: Ctx) -> str:
    """يرجع سبب تعذّر التطبيق (مرجع غير موجود بعد) أو ''."""
    def miss(m, k):
        return bool(k) and k not in m
    if kind == "quiz" and rec.get("session") and miss(cx.session_id, rec["session"]):
        return "محاضرة الاختبار غير موجودة بعد"
    if kind == "attendance" and (miss(cx.session_id, rec["session"]) or miss(cx.user_id, rec["user"])):
        return "مرجع الحضور غير موجود بعد"
    if kind == "attempt" and (miss(cx.quiz_id, rec["quiz"]) or miss(cx.user_id, rec["user"])):
        return "مرجع النتيجة غير موجود بعد"
    if kind == "comment" and (miss(cx.material_id, rec["material"]) or miss(cx.user_id, rec["user"])):
        return "مرجع التعليق غير موجود بعد"
    return ""


def _batch_id(db, cx: Ctx, name):
    if not name:
        return None
    if name not in cx.batch_id:
        b = Batch(name=name)
        db.add(b)
        db.flush()
        cx.batch_id[name], cx.batch[b.id] = b.id, name
    return cx.batch_id[name]


def _find(db, kind, key, cx: Ctx):
    """يعثر على الصف الحالي بمفتاحه الطبيعي (أو None)."""
    if kind == "batch":
        i = cx.batch_id.get(key)
        return db.get(Batch, i) if i else None
    if kind == "student":
        return db.query(User).filter(User.username == key, User.role == "student").first()
    if kind == "subject":
        i = cx.subject_id.get(key)
        return db.get(Subject, i) if i else None
    if kind == "session":
        return db.query(LabSession).filter_by(uid=key).first()
    if kind == "quiz":
        return db.query(Quiz).filter_by(uid=key).first()
    if kind == "material":
        i = cx.material_id.get(key)
        return db.get(Material, i) if i else None
    if kind == "link":
        for l in db.query(Link):
            if SEP.join([l.platform or "", l.url or "", cx.batch.get(l.batch_id, ""), cx.subject.get(l.subject_id, "")]) == key:
                return l
        return None
    if kind == "grant":
        for g in db.query(Grant):
            if SEP.join([g.perm or "", cx.user.get(g.user_id, "") if g.user_id else "", cx.batch.get(g.batch_id, "") if g.batch_id else ""]) == key:
                return g
        return None
    if kind == "comment":
        for c in db.query(Comment).filter(Comment.material_id == cx.material_id.get(_comment_mat(key))):
            tx = c.text or ""
            if SEP.join([cx.material.get(c.material_id, ""), cx.user.get(c.user_id, ""), _d(c.created_at) or "", hashlib.sha1(tx.encode()).hexdigest()[:10]]) == key:
                return c
        return None
    if kind == "attendance":
        s, u = key.split(SEP, 1)
        if s in cx.session_id and u in cx.user_id:
            return db.query(Attendance).filter_by(session_id=cx.session_id[s], user_id=cx.user_id[u]).first()
        return None
    if kind == "attempt":
        q, u = key.split(SEP, 1)
        if q in cx.quiz_id and u in cx.user_id:
            return db.query(Attempt).filter_by(quiz_id=cx.quiz_id[q], user_id=cx.user_id[u]).first()
        return None
    if kind == "event":
        return db.query(Event).filter_by(uid=key).first()
    return None


def _comment_mat(key: str) -> str:
    """مفتاح التعليق = مفتاح المادة + المستخدم + الوقت + بصمة النص؛ مفتاح المادة نفسه يحوي فواصل، فنقتطع آخر ثلاثة أجزاء."""
    return SEP.join(key.split(SEP)[:-3])


def _put(db, kind, key, rec, cx: Ctx):
    row = _find(db, kind, key, cx)
    if kind == "batch":
        if not row:
            row = Batch(name=rec["name"])
            db.add(row)
            db.flush()
            cx.batch[row.id], cx.batch_id[rec["name"]] = rec["name"], row.id
        return
    if kind == "student":
        if not row:
            if username_taken(rec["username"]):
                raise ValueError("اسم المستخدم محجوز لحساب آخر على هذه النسخة")
            row = User(username=rec["username"], role="student", pw_hash=rec["pw_hash"])
            db.add(row)
        row.email, row.name, row.pw_hash, row.temp_pw = rec["email"], rec["name"], rec["pw_hash"], rec.get("temp_pw", "")
        row.status, row.phone, row.note, row.gender = rec.get("status", "active"), rec.get("phone", ""), rec.get("note", ""), rec.get("gender", "")
        row.batch_id = _batch_id(db, cx, rec.get("batch"))
        if rec.get("created_at"):
            row.created_at = _pd(rec["created_at"])
        db.flush()
        cx.user[row.id], cx.user_id[row.username] = row.username, row.id
        return
    if kind == "subject":
        if not row:
            row = Subject()
            db.add(row)
        row.name, row.code, row.description = rec["name"], rec.get("code", ""), rec.get("description", "")
        row.batch_id = _batch_id(db, cx, rec.get("batch"))
        db.flush()
        cx.subject[row.id], cx.subject_id[key] = key, row.id
        return
    if kind == "session":
        if not row:
            row = LabSession(uid=rec["uid"])
            db.add(row)
        row.title, row.att_mode, row.att_total, row.late_after = rec["title"], rec["att_mode"], rec["att_total"], rec["late_after"]
        row.req_code, row.created_at = rec.get("req_code", 0), _pd(rec["created_at"]) or row.created_at
        row.att_until, row.att_opened_at = _pd(rec.get("att_until")), _pd(rec.get("att_opened_at"))
        row.batch_id = _batch_id(db, cx, rec.get("batch"))
        row.subject_id = cx.subject_id.get(rec.get("subject")) if rec.get("subject") else None
        db.flush()
        cx.session[row.id], cx.session_id[row.uid] = row.uid, row.id
        return
    if kind == "quiz":
        if not row:
            row = Quiz(uid=rec["uid"], active=0)                 # الحالة الحيّة (يعمل الآن) لا تُنقل: تبقى حيث بدأ الاختبار
            db.add(row)
        row.session_id = cx.session_id.get(rec.get("session")) if rec.get("session") else None
        row.title, row.duration, row.count = rec["title"], rec["duration"], rec.get("count", 0)
        row.questions, row.opts = rec.get("questions", "[]"), rec.get("opts", "{}")
        db.flush()
        cx.quiz[row.id], cx.quiz_id[row.uid] = row.uid, row.id
        return
    if kind == "material":
        if not row:
            row = Material()
            db.add(row)
        row.title, row.kind, row.url, row.filename, row.size = rec["title"], rec["kind"], rec["url"], rec.get("filename", ""), rec.get("size", 0)
        row.downloadable, row.downloads = rec.get("downloadable", 1), rec.get("downloads", 0)
        row.sort_order = rec.get("sort_order", 0)
        row.subject_id = cx.subject_id.get(rec.get("subject")) if rec.get("subject") else None
        row.uploader_id = cx.user_id.get(rec.get("uploader")) if rec.get("uploader") else None
        if rec.get("created_at"):
            row.created_at = _pd(rec["created_at"])
        db.flush()
        cx.material[row.id], cx.material_id[key] = key, row.id
        return
    if kind == "link":
        if not row:
            row = Link()
            db.add(row)
        row.platform, row.title, row.url = rec["platform"], rec["title"], rec["url"]
        row.batch_id = _batch_id(db, cx, rec.get("batch")) if rec.get("batch") else None
        row.subject_id = cx.subject_id.get(rec.get("subject")) if rec.get("subject") else None
        return
    if kind == "grant":
        if not row:
            row = Grant()
            db.add(row)
        row.perm, row.note = rec["perm"], rec.get("note", "")
        row.user_id = cx.user_id.get(rec["user"]) if rec.get("user") else None
        row.batch_id = _batch_id(db, cx, rec.get("batch")) if rec.get("batch") else None
        row.expires_at, row.created_at = _pd(rec.get("expires_at")), _pd(rec.get("created_at")) or row.created_at
        return
    if kind == "comment":
        if not row:
            row = Comment()
            db.add(row)
        row.material_id, row.user_id = cx.material_id[rec["material"]], cx.user_id[rec["user"]]
        row.text, row.created_at = rec["text"], _pd(rec.get("created_at")) or row.created_at
        return
    if kind == "attendance":
        if not row:
            row = Attendance(session_id=cx.session_id[rec["session"]], user_id=cx.user_id[rec["user"]])
            db.add(row)
        row.status, row.method, row.source, row.at = rec["status"], rec["method"], rec.get("source", "local"), _pd(rec["at"])
        row.ip, row.note, row.fp, row.via_code = rec.get("ip", ""), rec.get("note", ""), rec.get("fp", ""), rec.get("via_code", 0)
        return
    if kind == "attempt":
        if not row:
            row = Attempt(quiz_id=cx.quiz_id[rec["quiz"]], user_id=cx.user_id[rec["user"]])
            db.add(row)
        for f in ("score", "total", "tab_id", "answers", "violations", "auto", "ip", "answers_log", "gaps", "blocked",
                  "tab_switches", "ip_changes", "fp", "risk", "flags", "invalid"):
            setattr(row, f, rec.get(f, getattr(row, f, None)))
        row.started_at, row.submitted_at = _pd(rec.get("started_at")), _pd(rec["submitted_at"])
        return
    if kind == "event":
        if not row:
            db.add(Event(uid=rec["uid"], at=_pd(rec["at"]), severity=rec["severity"], kind=rec["kind"], actor_name=rec["actor_name"],
                         target=rec["target"], detail=rec["detail"], ip=rec["ip"], ua=rec["ua"], node=rec.get("node", "cloud"), is_read=0 if rec.get("node") == "cloud" else 1))
        return


def _del(db, kind, key, cx: Ctx):
    """حذف مع الأبناء (لا مفاتيح أجنبية في المخطط، فالتسلسل يدوي). آمن لو كان السجل محذوفاً أصلاً."""
    row = _find(db, kind, key, cx)
    if not row:
        return
    if kind == "student":
        for M in (Attendance, Attempt, Comment):
            db.query(M).filter(M.user_id == row.id).delete()
        db.query(Grant).filter(Grant.user_id == row.id).delete()
    elif kind == "batch":
        for M in (User, LabSession, Subject, Link):
            db.query(M).filter(M.batch_id == row.id).update({"batch_id": None})
        db.query(Grant).filter(Grant.batch_id == row.id).delete()
    elif kind == "session":
        for q in db.query(Quiz).filter(Quiz.session_id == row.id):
            db.query(Attempt).filter(Attempt.quiz_id == q.id).delete()
            db.delete(q)
        db.query(Attendance).filter(Attendance.session_id == row.id).delete()
    elif kind == "quiz":
        db.query(Attempt).filter(Attempt.quiz_id == row.id).delete()
    elif kind == "material":
        db.query(Comment).filter(Comment.material_id == row.id).delete()
        if row.kind == "file" and row.url:
            storage.delete(row.url)
    elif kind == "subject":
        for M in (LabSession, Material, Link):
            db.query(M).filter(M.subject_id == row.id).update({"subject_id": None})
    if kind == "event":
        return                                                    # الأحداث لا تُحذف أبداً
    db.delete(row)


def apply_ops(db, ops: list[dict]) -> list[dict]:
    """ops: [{kind, key, op: put|del, rec, expect}] ← يرجع نتيجة لكل عملية: ok | stale | skip (مع السبب).
    expect = بصمة السجل كما رآها المنسِّق؛ إن تغيّر السجل هنا منذ ذلك الحين تُتخطى العملية (تُعاد المحاولة في الجولة التالية).
    ترتيب التنفيذ: الإضافة/التعديل بترتيب الآباء ثم الأبناء، ثم الحذف بالعكس. أي خطأ يتراجع عن الدفعة الجارية فقط ثم تُعاد."""
    cx = Ctx(db)
    order = {k: i for i, k in enumerate(KINDS)}
    res: list = [None] * len(ops)
    cur_dig = {}
    for k in {o["kind"] for o in ops if "expect" in o and o["kind"] in order}:
        cur_dig[k] = digest(db, k, cx)                           # لقطة واحدة قبل أي تعديل (لا O(n²))
    idx = sorted(range(len(ops)), key=lambda i: (ops[i]["op"] == "del", order.get(ops[i]["kind"], 99) * (-1 if ops[i]["op"] == "del" else 1)))
    pending = []
    for i in idx:
        o = ops[i]
        kind, key = o["kind"], o["key"]
        if kind not in order:
            res[i] = {"r": "skip", "why": "نوع غير معروف"}
            continue
        if "expect" in o and cur_dig[kind].get(key) != o["expect"]:
            res[i] = {"r": "stale"}
            continue
        try:
            if o["op"] == "del":
                if kind in APPEND_ONLY:
                    res[i] = {"r": "skip", "why": "سجلات لا تُحذف"}
                    continue
                _del(db, kind, key, cx)
                db.flush()
                _forget(cx, kind, key)
            else:
                why = _refs_ok(kind, o["rec"], cx)
                if why:
                    res[i] = {"r": "skip", "why": why}
                    continue
                _put(db, kind, key, o["rec"], cx)
                db.flush()
            res[i] = {"r": "ok"}
            pending.append(i)
            if len(pending) >= 100:
                db.commit()
                pending = []
        except Exception as e:                                    # noqa: BLE001
            db.rollback()
            for j in pending + [i]:
                res[j] = {"r": "skip", "why": "تراجعت الدفعة وستُعاد: " + str(e)[:140]}
            pending = []
            cx = Ctx(db)
    db.commit()
    return res


def digest_one(db, kind, key, cx: Ctx) -> str | None:
    r = export(db, kind, cx, keys=[key]).get(key)
    return "1" if (kind == "event" and r) else (rhash(r) if r else None)


def _forget(cx: Ctx, kind, key):
    m = {"batch": (cx.batch_id, cx.batch), "student": (cx.user_id, cx.user), "subject": (cx.subject_id, cx.subject),
         "session": (cx.session_id, cx.session), "quiz": (cx.quiz_id, cx.quiz), "material": (cx.material_id, cx.material)}.get(kind)
    if m:
        i = m[0].pop(key, None)
        if i is not None:
            m[1].pop(i, None)


# ─────────────────────────── الملفات المرفوعة (مواد)
def file_names(db) -> list[str]:
    return [m.url for m in db.query(Material).filter(Material.kind == "file") if m.url]


def read_file(name: str):
    return storage.read(name)


def save_file(name: str, data: bytes):
    if len(data) > MAX_FILE:
        raise ValueError("الملف أكبر من الحد")
    storage.save(name, data)
