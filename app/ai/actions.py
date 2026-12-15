"""إجراءات الإصلاح الذاتي التي يقترحها المساعد. قائمة بيضاء ثابتة: لا ينفّذ المساعد شيئاً خارجها، وكلها
  • على حساب صاحب الطلب نفسه فقط، • تتطلب نقرة موافقة صريحة منه (رمز لمرة واحدة صالح 15 دقيقة)، • مسجّلة في سجل التدقيق.
لا تمسّ التحضير ولا درجات الكويز ولا صلاحيات أحد. ما يعجز عنه المساعد يتحوّل إلى تذكرة دعم حقيقية."""
import re

from .text import norm, tokens

# key: (label_ar, label_en, desc_ar, roles, runs_on)  runs_on: server | client
ACTIONS = {
    "diag": ("افحص حالة حسابي", "Check my account status", "قراءة فقط: يفحص حالة حسابك وما هو متاح لك الآن (تحضير/كويز) ويعرض النتيجة.", "all_login", "server"),
    "client_reset": ("تنظيف ذاكرة الموقع وإعادة التحميل", "Clear site cache & reload",
                     "يمسح الملفات المخزّنة مؤقتاً لهذا الموقع في متصفحك ويعيد تحميل الصفحة. لا يحذف بياناتك ولا يُخرجك من حسابك.", "all", "client"),
    "relogin": ("تسجيل الخروج وإعادة الدخول", "Sign out and sign in again", "ينهي جلستك الحالية وينقلك لصفحة الدخول (يحلّ أعطال الجلسة العالقة).", "all_login", "server"),
    "reset_link": ("أرسل لي رابط تغيير كلمة السر", "Email me a password reset link", "يرسل رابط الاستعادة إلى بريدك المسجّل في حسابك (صالح ساعة).", "staff_email", "server"),
}


def allowed(key: str, role: str, has_email: bool, logged_in: bool) -> bool:
    a = ACTIONS.get(key)
    if not a:
        return False
    scope = a[3]
    if scope == "all":
        return True
    if not logged_in:
        return False
    if scope == "all_login":
        return True
    if scope == "staff_email":
        return role == "teacher" and has_email
    return False


_TROUBLE = ("لا يفتح", "ما يفتح", "ما فتح", "لا يعمل", "ما يشتغل", "ما اشتغل", "عالق", "معلق", "تعليق", "بطي", "بطء", "تعلق", "يعلق", "قديم", "ما يتحدث", "لا يتحدث",
            "مزاح", "ما ظهر", "لا يظهر", "غير ظاهر", "خطأ", "خطا", "مشكل", "error", "not working", "doesn't work", "cant", "can't", "stuck", "slow", "blank",
            "freeze", "doesnt", "won't", "wont", "missing", "expired", "انتهت الجلسة")


def suggest(question: str, role: str, logged_in: bool, has_email: bool) -> list:
    """اقتراح محدّد (قواعد صريحة، لا تخمين): أي إجراءات تناسب شكوى المستخدم الحالية."""
    q = norm(question)
    toks = set(tokens(question))
    trouble = any(norm(t) in q for t in _TROUBLE) or "انتهت الجلسه" in q
    out = []
    if "c_pw" in toks and ("c_login" in toks or "نسي" in toks or "forgot" in q or "نسيت" in q or "reset" in q or "تغيير" in q):
        out.append("reset_link")
    if re.search(norm(r"انتهت الجلسة|session expired|logged out|تسجيل الخروج|جلسة عالقة|401"), q):
        out.append("relogin")
    if trouble and (toks & {"c_slow", "c_phone", "c_open", "c_btn"} or re.search(norm(r"قديم|ما يتحدث|لا يتحدث|مزاح|blank|stuck|عالق|معلق|تعليق|تعلق|بطي"), q)):
        out.append("client_reset")
    if trouble and (toks & {"c_att", "c_quiz"}) and role in ("student", "teacher", "admin"):
        out.append("diag")
    return [k for k in dict.fromkeys(out) if allowed(k, role, has_email, logged_in)][:3]


def interpret_state(st: dict) -> list:
    """يحوّل حالة الطالب (_state) إلى نتائج تشخيص مقروءة. حقائق من قاعدة البيانات فقط."""
    out = []
    a, q = st.get("attendance"), st.get("quiz")
    if not a:
        out.append("لا توجد محاضرة مرتبطة بدفعتك الآن، لذلك لا يظهر تحضير. إن كنت تتوقع محاضرة فتأكد من دفعتك مع المعيد.")
    elif a.get("done"):
        out.append(f"حضورك مسجّل في «{a['title']}» ({a.get('status') or 'حاضر'}).")
    elif a.get("open"):
        out.append(f"التحضير مفتوح الآن في «{a['title']}» ومتبقٍ {a['remaining']} ثانية" + (" ويتطلب رمز المعيد (4 أرقام)." if a.get("req_code") else "."))
    else:
        out.append(f"بوابة التحضير في «{a['title']}» مغلقة حالياً (لم تُفتح أو انتهى وقتها). اطلب من المعيد فتحها أو تمديدها.")
    if q:
        if q.get("submitted"):
            out.append(f"سلّمت كويز «{q['title']}» بالفعل.")
        elif q.get("needs_attendance"):
            out.append(f"كويز «{q['title']}» يتطلب تسجيل حضورك أولاً، وحضورك غير مسجّل بعد.")
        elif q.get("in_progress"):
            out.append(f"لديك محاولة جارية في كويز «{q['title']}»؛ افتح «التحضير أونلاين» وتابعها.")
        elif q.get("join_remaining", 0) <= 0:
            out.append(f"انتهى وقت الدخول إلى كويز «{q['title']}».")
        else:
            out.append(f"كويز «{q['title']}» متاح لك، ومتبقٍ {q['join_remaining']} ثانية للدخول.")
    else:
        out.append("لا يوجد كويز مفعّل لدفعتك الآن.")
    return out
