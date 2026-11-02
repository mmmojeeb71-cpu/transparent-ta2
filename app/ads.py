"""الإعلانات: كتالوج الأماكن + الإعدادات (يديرها مدير النظام من /super) + الواجهة العامة للإعدادات.

لا يوجد أي كود إعلان داخل الملفات. تضع كود شبكتك في لوحة /super ← الإعلانات فقط.
صفحات التحضير والكويز لا تعرض إعلانات إطلاقاً (الإعلان يسرق التركيز فيُسجَّل كمخالفة ويُفسد معيار منع الغش).
"""
import json
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session
from .core import get_db
from .database import Setting, User, now

router = APIRouter()

# مفتاح المكان ← (الوصف العربي، الصفحة). تظهر كلها في لوحة /super مع مفتاح تشغيل وحقل كود لكل مكان.
SLOTS = {
    "landing_top": ("أعلى الصفحة الترحيبية", "landing"),
    "landing_mid": ("وسط الصفحة الترحيبية", "landing"),
    "landing_bottom": ("أسفل الصفحة الترحيبية", "landing"),
    "login_side": ("بجانب نموذج الدخول", "login"),
    "login_bottom": ("أسفل نموذج الدخول", "login"),
    "admin_top": ("أعلى لوحة المعيد", "admin"),
    "admin_side": ("الشريط الجانبي للمعيد", "admin"),
    "admin_bottom": ("أسفل لوحة المعيد", "admin"),
    "student_top": ("أعلى بوابة الطالب", "student"),
    "student_side": ("الشريط الجانبي للطالب", "student"),
    "student_bottom": ("أسفل بوابة الطالب", "student"),
    "materials_inline": ("بين عناصر المواد (كل 3 عناصر)", "materials"),
    "comments_inline": ("داخل التعليقات", "materials"),
    "report_footer": ("أسفل التقارير المطبوعة", "report"),
    "content_top": ("أعلى صفحات المركز التعليمي والمدونة", "content"),
    "content_inline": ("وسط المقالات (بعد القسم 2 و5 و8)", "content"),
    "content_side": ("الشريط الجانبي للمقالات (سطح المكتب)", "content"),
    "content_bottom": ("أسفل صفحات المحتوى", "content"),
    "footer_banner": ("تذييل صفحات المحتوى", "content"),
}
# لحظات الإعلان البينية (نافذة بعدّاد). المفتاح ← الوصف
MOMENTS = {
    "login": "بعد تسجيل الدخول",
    "upload": "عند رفع مادة",
    "download": "عند تنزيل مادة",
    "comment_add": "عند كتابة تعليق",
    "comment_delete": "عند حذف تعليق",
}
DEFAULT = {
    "enabled": False,                       # مفتاح عام: إيقاف كل الإعلانات
    "head_code": "",                        # سكربت الشبكة العام (مثل AdSense) يُحقن مرة في رأس كل صفحة
    "ads_txt": "",                          # محتوى ملف /ads.txt (يعطيك مزوّد الإعلان سطراً جاهزاً)
    "slots": {k: {"on": True, "code": ""} for k in SLOTS},
    "moments": {k: {"on": True, "code": "", "every": 1, "seconds": 5} for k in MOMENTS},
    "roles": {"student": True, "admin": True, "teacher": True, "guest": True},   # من يرى الإعلانات
    "sub_on": True,                         # إظهار زر «اشترك بلا إعلانات»
    "sub_label": "اشترك لإزالة الإعلانات",
    "sub_code": "",                         # كود محفظتك / زر الدفع (HTML) — يظهر في نافذة الاشتراك
    "sub_note": "بعد الدفع تواصل مع مدير النظام لتفعيل حسابك بلا إعلانات.",
    "sub_url": "",                          # أو رابط دفع مباشر
}


def load(db: Session) -> dict:
    r = db.get(Setting, "ads_cfg")
    cfg = json.loads(json.dumps(DEFAULT))
    if r and r.value:
        try:
            saved = json.loads(r.value)
        except ValueError:
            saved = {}
        for k, v in saved.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                for kk, vv in v.items():
                    if isinstance(vv, dict) and isinstance(cfg[k].get(kk), dict):
                        cfg[k][kk].update(vv)
                    else:
                        cfg[k][kk] = vv
            else:
                cfg[k] = v
    return cfg


def save(db: Session, cfg: dict):
    clean = json.loads(json.dumps(DEFAULT))
    clean["enabled"] = bool(cfg.get("enabled"))
    for k in ("head_code", "ads_txt", "sub_label", "sub_code", "sub_note", "sub_url"):
        clean[k] = str(cfg.get(k, ""))[:20000]
    clean["sub_on"] = bool(cfg.get("sub_on", True))
    for k in SLOTS:
        v = (cfg.get("slots") or {}).get(k) or {}
        clean["slots"][k] = {"on": bool(v.get("on", True)), "code": str(v.get("code", ""))[:20000]}
    for k in MOMENTS:
        v = (cfg.get("moments") or {}).get(k) or {}
        try:
            every, secs = max(1, min(50, int(v.get("every", 1)))), max(3, min(30, int(v.get("seconds", 5))))
        except (TypeError, ValueError):
            every, secs = 1, 5
        clean["moments"][k] = {"on": bool(v.get("on", True)), "code": str(v.get("code", ""))[:20000], "every": every, "seconds": secs}
    for k in clean["roles"]:
        clean["roles"][k] = bool((cfg.get("roles") or {}).get(k, True))
    r = db.get(Setting, "ads_cfg")
    if r:
        r.value = json.dumps(clean, ensure_ascii=False)
    else:
        db.add(Setting(key="ads_cfg", value=json.dumps(clean, ensure_ascii=False)))
    db.commit()
    return clean


def public(db: Session, role: str, free: bool) -> dict:
    """ما يراه المتصفح: لا شيء إن كانت الإعلانات متوقفة أو المستخدم مشترك بلا إعلانات أو دوره مستثنى."""
    cfg = load(db)
    if not cfg["enabled"] or free or not cfg["roles"].get(role if role in cfg["roles"] else "guest", True):
        return {"on": False, "sub": _sub(cfg, free)}
    return {"on": True, "head": cfg["head_code"],
            "slots": {k: v["code"] for k, v in cfg["slots"].items() if v["on"] and v["code"].strip()},
            "moments": {k: {"code": v["code"], "every": v["every"], "seconds": v["seconds"]}
                        for k, v in cfg["moments"].items() if v["on"] and v["code"].strip()},
            "sub": _sub(cfg, free)}


def _sub(cfg, free):
    if free or not cfg["sub_on"]:
        return None
    return {"label": cfg["sub_label"], "code": cfg["sub_code"], "note": cfg["sub_note"], "url": cfg["sub_url"]}


@router.get("/api/ads/config")
def ads_config(authorization: str = Header(default=""), db: Session = Depends(get_db)):
    t = authorization.replace("Bearer ", "").strip()
    u = db.query(User).filter(User.token == t).first() if len(t) > 16 else None
    if u is None:
        return public(db, "guest", False)
    free = bool(u.ad_free_until and u.ad_free_until > now()) or u.role == "super"
    return public(db, u.role, free)


def ads_txt(db: Session) -> str:
    return load(db).get("ads_txt", "")
