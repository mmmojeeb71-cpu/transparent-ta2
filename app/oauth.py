"""الدخول/التسجيل الاجتماعي (Google · Apple · Microsoft · GitHub) للمعيدين والدكاترة على النسخة السحابية.

التدفق: /auth/{p}/start ← مزوّد الهوية ← /auth/{p}/callback ← رمز استبدال لمرة واحدة ← /api/oauth/exchange يُصدر جلسة المنصة نفسها.
الأمان: state + PKCE + nonce، ربط المتصفح بكوكي، رمز الاستبدال قصير العمر وأحادي الاستعمال، التحقق من iss/aud/exp/nonce،
لا ربط تلقائي بحساب موجود إلا ببريد موثَّق من المزوّد (ولا يُربط أبداً حساب مدير/مشرف/طالب)، وجداول الهويات المرتبطة (provider+sub).
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
import urllib.parse
import urllib.request

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import cache
from . import config as C
from .core import client, get_db, log, public_base, rate, setting, token_hash, ua_short
from .database import OAuthIdentity, User, now
from .routers.auth import home_of
from .security import gen_password, hash_pw

router = APIRouter()

MS_CONSUMER_TENANT = "9188040d-6c67-4c5b-b112-36a304b66dad"      # حسابات Microsoft الشخصية (بريدها موثَّق من Microsoft)

LABELS = {"google": "Google", "apple": "Apple", "microsoft": "Microsoft", "github": "GitHub"}


def _cfg():
    return {
        "google": (C.OAUTH_GOOGLE_ID, C.OAUTH_GOOGLE_SECRET),
        "github": (C.OAUTH_GITHUB_ID, C.OAUTH_GITHUB_SECRET),
        "microsoft": (C.OAUTH_MICROSOFT_ID, C.OAUTH_MICROSOFT_SECRET),
        "apple": (C.OAUTH_APPLE_ID, C.OAUTH_APPLE_KEY),         # Apple: الهوية = Services ID، والسرّ يُولَّد من المفتاح الخاص
    }


def enabled() -> list[str]:
    if C.MODE != "cloud":
        return []
    out = []
    for p, (i, s) in _cfg().items():
        if i and s and (p != "apple" or (C.OAUTH_APPLE_TEAM and C.OAUTH_APPLE_KEYID)):
            out.append(p)
    return out


def order_for(ua: str, ps: list[str]) -> list[str]:
    """ترتيب الخيارات حسب جهاز الزائر: الأنسب أولاً، وتبقى كل الخيارات المتاحة ظاهرة."""
    u = (ua or "").lower()
    if "iphone" in u or "ipad" in u or "ipod" in u or "macintosh" in u or "mac os" in u:
        pref = ["apple", "google", "microsoft", "github"]
    elif "windows" in u or "xbox" in u:
        pref = ["microsoft", "google", "github", "apple"]
    elif "android" in u or "cros" in u:
        pref = ["google", "microsoft", "github", "apple"]
    else:
        pref = ["google", "github", "microsoft", "apple"]
    return [p for p in pref if p in ps]


@router.get("/api/oauth/providers")
def providers(request: Request):
    """كل الخيارات تظهر دائماً مرتّبة حسب الجهاز؛ غير المضبوط منها يُعلَّم on=false مع سبب يُعرض عند الضغط."""
    _, ua = client(request)
    on = enabled()
    ps = order_for(request.headers.get("user-agent", ua), list(LABELS))
    why = "الدخول الاجتماعي متاح في النسخة السحابية فقط" if C.MODE != "cloud" else "لم يُفعَّل هذا الخيار بعد: يضيف مدير المنصة مفاتيحه في إعدادات الاستضافة (docs/SOCIAL_LOGIN.md)"
    return {"providers": [{"id": p, "label": LABELS[p], "primary": i == 0, "on": p in on, "why": "" if p in on else why} for i, p in enumerate(ps)]}


# ─────────────────────────── مساعدات
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _post(url, data, headers=None):
    req = urllib.request.Request(url, urllib.parse.urlencode(data).encode(), {"Accept": "application/json", "User-Agent": "TransparentTA", **(headers or {})})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def _get(url, headers):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "TransparentTA", **headers})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def _claims(jwt: str) -> dict:
    """حمولة id_token. وصلت مباشرةً من نقطة الرموز عبر TLS وبسرّ التطبيق، فلا حاجة لتحقق التوقيع (OIDC §3.1.3.7)؛ نتحقق من المطالبات."""
    try:
        return json.loads(_unb64(jwt.split(".")[1]))
    except Exception as e:                                       # noqa: BLE001
        raise ValueError("رمز هوية غير صالح") from e


def _apple_secret() -> str:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    key = serialization.load_pem_private_key(C.OAUTH_APPLE_KEY.replace("\\n", "\n").encode(), None)
    t = int(time.time())
    head = _b64(json.dumps({"alg": "ES256", "kid": C.OAUTH_APPLE_KEYID}).encode())
    body = _b64(json.dumps({"iss": C.OAUTH_APPLE_TEAM, "iat": t, "exp": t + 300, "aud": "https://appleid.apple.com", "sub": C.OAUTH_APPLE_ID}).encode())
    r, s = decode_dss_signature(key.sign(f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256())))
    return f"{head}.{body}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def _redirect(request, p):
    return public_base(request) + f"/auth/{p}/callback"


def _err(code):
    return RedirectResponse("/login?sso_err=" + code, status_code=303)


# ─────────────────────────── البدء
@router.get("/auth/{p}/start")
def start(p: str, request: Request):
    if p not in enabled():
        return _err("off")
    ip, _ = client(request)
    rate(f"oas:{ip}", 30, 600, "محاولات كثيرة، انتظر قليلاً")
    state, verifier, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(48), secrets.token_urlsafe(16)
    cache.put("oas:" + state, {"p": p, "v": verifier, "n": nonce}, ttl=600)
    cid = _cfg()[p][0]
    ru = _redirect(request, p)
    ch = _b64(hashlib.sha256(verifier.encode()).digest())
    if p == "google":
        url, q = "https://accounts.google.com/o/oauth2/v2/auth", {"scope": "openid email profile", "prompt": "select_account"}
    elif p == "microsoft":
        url, q = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize", {"scope": "openid email profile", "prompt": "select_account", "response_mode": "query"}
    elif p == "apple":
        url, q = "https://appleid.apple.com/auth/authorize", {"scope": "name email", "response_mode": "form_post"}
    else:
        url, q = "https://github.com/login/oauth/authorize", {"scope": "read:user user:email", "allow_signup": "true"}
    q.update({"client_id": cid, "redirect_uri": ru, "response_type": "code", "state": state})
    if p != "github":
        q["nonce"] = nonce
    if p in ("google", "microsoft", "github"):
        q.update({"code_challenge": ch, "code_challenge_method": "S256"})
    r = RedirectResponse(url + "?" + urllib.parse.urlencode(q), status_code=303)
    secure = public_base(request).startswith("https")
    # Apple يعيد بـ POST عابراً للمواقع فيلزم SameSite=None;Secure؛ والبقية تكفيها Lax
    r.set_cookie("tta_oas", hashlib.sha256(state.encode()).hexdigest()[:32], max_age=600, httponly=True, path="/auth",
                 secure=secure, samesite="none" if (p == "apple" and secure) else "lax")
    return r


# ─────────────────────────── العودة
def _identity(p, request, code, st) -> dict:
    """يرجع {sub, email, verified, name} من المزوّد بعد استبدال الرمز."""
    cid, sec = _cfg()[p]
    ru = _redirect(request, p)
    if p == "github":
        tk = _post("https://github.com/login/oauth/access_token", {"client_id": cid, "client_secret": sec, "code": code, "redirect_uri": ru, "code_verifier": st["v"]})
        at = tk.get("access_token")
        if not at:
            raise ValueError("رفض GitHub الطلب")
        h = {"Authorization": "Bearer " + at, "X-GitHub-Api-Version": "2022-11-28"}
        u = _get("https://api.github.com/user", h)
        em = _get("https://api.github.com/user/emails", h)
        prim = next((e for e in em if e.get("primary") and e.get("verified")), None) or next((e for e in em if e.get("verified")), None)
        return {"sub": str(u["id"]), "email": (prim or {}).get("email", "").lower(), "verified": bool(prim), "name": u.get("name") or u.get("login") or ""}
    data = {"client_id": cid, "code": code, "redirect_uri": ru, "grant_type": "authorization_code"}
    if p == "apple":
        data["client_secret"] = _apple_secret()
    else:
        data["client_secret"], data["code_verifier"] = sec, st["v"]
    tk = _post({"google": "https://oauth2.googleapis.com/token", "microsoft": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
                "apple": "https://appleid.apple.com/auth/token"}[p], data)
    c = _claims(tk.get("id_token", ""))
    iss, aud = c.get("iss", ""), c.get("aud")
    ok_iss = {"google": iss in ("https://accounts.google.com", "accounts.google.com"), "apple": iss == "https://appleid.apple.com",
              "microsoft": bool(re.match(r"^https://login\.microsoftonline\.com/[0-9a-f-]{36}/v2\.0$", iss))}[p]
    if not ok_iss or (aud != cid and cid not in (aud if isinstance(aud, list) else [])) or c.get("exp", 0) < time.time() or c.get("nonce") != st["n"]:
        raise ValueError("فشل التحقق من هوية المزوّد")
    email = (c.get("email") or "").lower()
    if p == "microsoft":
        verified = c.get("tid") == MS_CONSUMER_TENANT and bool(email)     # بريد حسابات العمل قابل للتزوير (nOAuth)؛ لا يُعتمد للربط
        sub = c.get("oid") or c.get("sub")
        name = c.get("name") or ""
    else:
        v = c.get("email_verified")
        verified = bool(email) and (v is True or str(v).lower() == "true")
        sub, name = c["sub"], c.get("name") or ""
    return {"sub": str(sub), "email": email, "verified": verified, "name": name}


def _username(db, seed: str) -> str:
    base = re.sub(r"[^a-z0-9_.]", "", seed.lower().split("@")[0])[:24].strip("._") or "user"
    if len(base) < 3:
        base += "user"
    for i in range(30):
        cand = base if i == 0 else f"{base}{secrets.randbelow(9000) + 1000}"
        if cand not in (C.ADMIN_USER, C.SUPER_USER, "admin", "root", "owner", "super", "system") and not db.query(User).filter(User.username == cand).first():
            return cand
    return "u" + secrets.token_hex(6)


def _finish(db, request, p, ident, form_user=None):
    ip, ua = client(request)
    link = db.query(OAuthIdentity).filter_by(provider=p, sub=ident["sub"]).first()
    u = db.get(User, link.user_id) if link else None
    created = False
    if not u and ident["email"]:
        from .database import StudentEmail
        se = db.query(StudentEmail).filter(StudentEmail.vemail == ident["email"]).first()
        if se:                                                   # بريد موثّق لحساب طالب: لا إنشاء حساب جديد ولا حساب معيد أبداً
            su = db.get(User, se.user_id)
            if p != "google" or not ident["verified"] or not su or su.role != "student":
                return _err("unverified" if p == "google" else "role")
            u = su
            db.add(OAuthIdentity(provider=p, sub=ident["sub"], user_id=u.id, email=ident["email"]))
            db.commit()
    if not u:
        if not ident["email"]:
            return _err("noemail")
        existing = db.query(User).filter(User.email == ident["email"], User.role != "student").first()
        if existing:
            if not ident["verified"]:
                return _err("unverified")                        # بريد غير موثَّق من المزوّد: لا ربط بحساب قائم
            if existing.role != "teacher" or existing.status == "invited":
                return _err("role")                              # حسابات الإدارة/الطلاب/المدعوّين لا تُربط بالدخول الاجتماعي
            u = existing
            if u.status == "pending":                            # أثبت المزوّد ملكية البريد: يُفعَّل الحساب المعلّق
                u.status, u.verify_hash, u.verify_exp = "active", "", None
        else:
            if setting(db, "reg_open", None) == "0":
                return _err("closed")
            nm = (ident["name"] or (form_user or {}).get("name") or ident["email"].split("@")[0])[:120]
            # بريد غير موثَّق (حساب عمل Microsoft) لا يُسجَّل في الحساب كي لا يُحجز بريد غيره
            gen = gen_password(10)                               # تُعرض له في الإعدادات ليغيّرها (وتُمسح عند تغييرها)
            u = User(username=_username(db, ident["email"]), email=ident["email"] if ident["verified"] else "", name=nm, kind="معيد",
                     role="teacher", status="active", pw_hash=hash_pw(gen), temp_pw=gen, created_ip=ip)
            db.add(u)
            db.flush()
            u.owner_id = u.id
            created = True
        db.add(OAuthIdentity(provider=p, sub=ident["sub"], user_id=u.id, email=ident["email"]))
        db.commit()
    if u.role not in ("teacher", "student") or (u.role == "student" and p != "google"):
        return _err("role")
    if u.status != "active":
        return _err("suspended")
    from .core import inst_id_for, inst_suspended
    iid = inst_id_for(db, u)
    if iid and inst_suspended(db, iid):
        return _err("suspended")
    log(db, "oauth_register" if created else "oauth_login", "info", u, target=u.username, detail=f"{LABELS[p]} — {ua_short(ua)}", request=request)
    code = secrets.token_urlsafe(32)
    cache.put("oasx:" + code, {"uid": u.id}, ttl=90)
    r = RedirectResponse("/login?sso=" + code, status_code=303)
    r.delete_cookie("tta_oas", path="/auth")
    return r


def _callback(p, request, code, state, error, db, form_user=None):
    if p not in enabled():
        return _err("off")
    ip, _ = client(request)
    rate(f"oac:{ip}", 40, 600, "محاولات كثيرة، انتظر قليلاً")
    if error or not code or not state:
        return _err("denied")
    st = cache.get("oas:" + state)
    cache.drop("oas:" + state)                                   # أحادي الاستعمال
    ck = request.cookies.get("tta_oas", "")
    if not st or st.get("p") != p or not ck or ck != hashlib.sha256(state.encode()).hexdigest()[:32]:
        return _err("state")                                      # لا تدفّق بدأه هذا المتصفح (حماية من تسجيل الدخول المزوَّر)
    try:
        ident = _identity(p, request, code, st)
    except Exception:                                            # noqa: BLE001
        return _err("provider")
    return _finish(db, request, p, ident, form_user)


@router.get("/auth/{p}/callback")
def cb_get(p: str, request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    if p == "apple":
        return _err("state")                                      # Apple لا تستعمل GET
    return _callback(p, request, code, state, error, db)


@router.post("/auth/apple/callback")
def cb_apple(request: Request, code: str = Form(""), state: str = Form(""), error: str = Form(""), user: str = Form(""), db: Session = Depends(get_db)):
    fu = {}
    try:
        n = (json.loads(user) if user else {}).get("name") or {}
        fu["name"] = (str(n.get("firstName", "")) + " " + str(n.get("lastName", ""))).strip()
    except Exception:                                            # noqa: BLE001
        pass
    return _callback("apple", request, code, state, error, db, fu)


# ─────────────────────────── استبدال الرمز بجلسة المنصة
class ExIn(BaseModel):
    code: str = Field(max_length=100)
    device_id: str = Field(default="", max_length=128)
    fp: str = Field(default="", max_length=128)


@router.post("/api/oauth/exchange")
def exchange(b: ExIn, request: Request, db: Session = Depends(get_db)):
    ip, ua = client(request)
    rate(f"oax:{ip}", 30, 600)
    d = cache.get("oasx:" + b.code)
    cache.drop("oasx:" + b.code)
    if not d:
        raise HTTPException(400, "انتهت صلاحية الدخول، أعد المحاولة")
    u = db.get(User, d["uid"])
    if not u or u.role not in ("teacher", "student") or u.status != "active":
        raise HTTPException(403, "الحساب غير متاح")
    if u.role == "student":                                      # نفس سياسة أجهزة الطالب في الدخول العادي (لا التفاف عليها بـ Google)
        from .core import setting as _st, tenant_of as _to
        db.tenant = _to(u)
        if not b.device_id:
            raise HTTPException(400, "تعذّر تعريف الجهاز")
        other = db.query(User).filter(User.device_id == b.device_id, User.id != u.id, User.role == "student").first()
        if other and _st(db, "block_shared_device") == "1":
            raise HTTPException(403, "هذا المتصفح/الجهاز رُبط سابقاً بحساب طالب آخر")
        if u.device_id and u.device_id != b.device_id and _st(db, "multi_device") != "1":
            raise HTTPException(403, "هذا الحساب مقيّد بجهاز آخر. اطلب من المعيد إعادة ضبط الجهاز.")
        u.device_id = u.device_id or b.device_id
    raw = secrets.token_urlsafe(32)
    u.token = token_hash(raw)
    u.fail_count, u.locked_until, u.last_login, u.last_ip, u.last_ua = 0, None, now(), ip, ua_short(ua)
    db.commit()
    return {"token": raw, "role": u.role, "name": u.name or u.username, "home": home_of(u)}
