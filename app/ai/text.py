"""معالجة النص العربي/الإنجليزي للاسترجاع: توحيد الحروف، إزالة التشكيل، جذع خفيف، ومفاهيم مرادفة (فصحى/لهجات/إنجليزي).
وحدة نقية (بلا FastAPI) كي تُختبر بمعزل."""
import re

_TASH = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_AR_DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ئ": "ي", "ؤ": "و", "ة": "ه", "گ": "ك", "پ": "ب", "ڤ": "ف"})
_TOK = re.compile(r"[a-z0-9ء-ي]+")
STOP = set("""في من الى على عن مع هذا هذه ذلك تلك هو هي انا انت نحن هل ما ماذا لماذا كيف متى اي كان كانت يكون
لا لم لن قد ثم او و ان اذا لكن بعد قبل عند كل بس يا ايه الي اللي دي ده فيه فيها منه عليه ليه لي لك لنا له معي معاي
the a an is are was were be to of in on for and or with how do does can i my me it this that what where why when not""".split())
_PRE = ("وال", "بال", "كال", "فال", "لل", "ال")
_PRE1 = ("و", "ب")
_SUF = ("ات", "ون", "ين", "ان", "ها", "هم", "هن", "نا", "كم", "ه", "ي", "ك", "ا")


def norm(s: str) -> str:
    s = (s or "").translate(_AR_DIG).lower()
    s = _TASH.sub("", s)
    return s.translate(_MAP)


def _stem(t: str) -> str:
    if not t or not ("ء" <= t[0] <= "ي"):
        for suf in ("ing", "ed", "es", "s"):
            if len(t) > len(suf) + 3 and t.endswith(suf):
                return t[: -len(suf)]
        return t
    for p in _PRE:
        if t.startswith(p) and len(t) - len(p) >= 2:
            t = t[len(p):]
            break
    else:
        for p in _PRE1:
            if t.startswith(p) and len(t) >= 5:
                t = t[1:]
                break
    for s in _SUF:
        if t.endswith(s) and len(t) - len(s) >= 3:
            t = t[: -len(s)]
            break
    return t


# مفاهيم موحّدة: كل مجموعة تُضيف رمز المفهوم لكل كلمة منها (بعد التوحيد والجذع)
_GROUPS = {
    "c_pw": "كلم سر مرور باسورد password pass passcode نسي نسيت",
    "c_quiz": "كويز اختبار امتحان quiz exam test اسئل",
    "c_att": "تحضير حضور غياب attendance present absent حاضر",
    "c_stu": "طالب طلاب student students دفع دفعه batch",
    "c_tch": "معيد دكتور مدرس معلم teacher instructor دكاتر",
    "c_login": "دخول login signin تسجيل سجل ادخل دخل",
    "c_where": "اين وين فين مكان اجد القي الق where find locate",
    "c_report": "تقرير تقارير report reports نتيج نتايج result results درج",
    "c_open": "يفتح فتح افتح open ما يفتح مفتوح تفتح",
    "c_btn": "زر ازرار button",
    "c_code": "رمز كود code",
    "c_lang": "لغه لغات language english عربي انجليزي",
    "c_theme": "وضع ليلي نهاري dark light theme مظهر",
    "c_ticket": "تذكره دعم support ticket مساعد مشكله بلاغ",
    "c_mat": "ماده مواد ملف ملفات material file رفع ارفع upload",
    "c_export": "تصدير export بطاق بطاقه pdf excel اكسل",
    "c_slow": "بطء بطيء slow تعليق يعلق",
    "c_phone": "جوال هاتف موبايل phone mobile",
}
_CONCEPT: dict = {}
for _k, _v in _GROUPS.items():
    for _w in _v.split():
        _CONCEPT.setdefault(_stem(norm(_w)), []).append(_k)


def tokens(s: str, expand: bool = True) -> list:
    out = []
    for t in _TOK.findall(norm(s)):
        if t in STOP or len(t) < 2:
            continue
        st = _stem(t)
        out.append(st)
        if expand:
            out.extend(_CONCEPT.get(st, ()))
            if st != t:
                out.extend(_CONCEPT.get(t, ()))
    return out


def lang_of(s: str) -> str:
    ar = len(re.findall("[؀-ۿ]", s or ""))
    en = len(re.findall("[A-Za-z]", s or ""))
    return "ar" if ar >= en else "en"
