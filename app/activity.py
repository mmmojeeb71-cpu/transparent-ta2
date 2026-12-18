"""تصنيف نشاط الطالب (دالة نقية قابلة للاختبار)."""
from datetime import timedelta


def activity(status: str, last_seen, days: int, ref) -> str:
    """disabled موقوف • never لم يدخل قط • active ظهر خلال days يوماً • inactive خلاف ذلك."""
    if status != "active":
        return "disabled"
    if not last_seen:
        return "never"
    return "active" if (ref - last_seen) <= timedelta(days=days) else "inactive"
