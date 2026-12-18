"""مساعد الجنس المشترك بين الملف الشخصي والتواصل: قراءة جنس الطالب وفصل الرؤية (إعداد المعيد social_gender_mode)."""
from .core import setting
from .database import GenderRec


def sep_on(db) -> bool:
    return setting(db, "social_gender_mode") == "separate"


def gmap(db, ids) -> dict:
    ids = list({int(i) for i in ids if i})
    if not ids:
        return {}
    return {u: g for u, g in db.query(GenderRec.user_id, GenderRec.gender).filter(GenderRec.user_id.in_(ids)).all() if g in ("m", "f")}


def gender_of(db, uid) -> str:
    return gmap(db, [uid]).get(int(uid), "")
