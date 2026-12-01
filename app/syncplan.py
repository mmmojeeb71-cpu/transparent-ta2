"""مخطِّط المزامنة الثلاثية (نقي بلا قاعدة بيانات؛ قابل للاختبار منفرداً).

لكل سجل نحتفظ بآخر بصمة متفق عليها لكل طرف: (bl للابتوب، br للسحابة).
- تغيّر اللابتوب = بصمته الحالية ≠ bl ؛ تغيّرت السحابة = بصمتها الحالية ≠ br (None = محذوف/غير موجود).
- تغيّر طرف واحد فقط ينتقل إلى الآخر (إضافة/تعديل/حذف).
- تغيّر الطرفان: التعديل يغلب الحذف دائماً (لا يضيع شيء)، وتعديلان مختلفان يُدمجان عبر دالة الدمج الخاصة بنوع السجل.
- حارس الحذف الجماعي: إن بدا أن طرفاً حذف جزءاً كبيراً من السجلات دفعة واحدة (قاعدة مُصفَّرة/استضافة أُعيد تشغيلها)
  فلا يُنفَّذ الحذف على الطرف الآخر بل تُستعاد السجلات إلى الطرف الذي فقدها.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MASS_MIN = 20          # لا يُفعَّل الحارس إلا إن بلغ عدد الحذف هذا الحد
MASS_RATIO = 0.30      # ...وتجاوز هذه النسبة من سجلات هذا النوع المتفق عليها


@dataclass
class Plan:
    to_remote: list = field(default_factory=list)      # مفاتيح تُرسل (إضافة/تعديل) إلى السحابة
    to_local: list = field(default_factory=list)       # مفاتيح تُسحب (إضافة/تعديل) إلى اللابتوب
    del_remote: list = field(default_factory=list)
    del_local: list = field(default_factory=list)
    merge: list = field(default_factory=list)          # تعديلان متعارضان: يُدمجان ثم يُكتبان على الطرفين
    same: list = field(default_factory=list)           # بصمتان متساويتان: يُحدَّث الأساس فقط
    mass_guard: str = ""                               # نص تحذير إن فُعّل حارس الحذف الجماعي


def plan_kind(base: dict, local: dict, remote: dict, append_only: bool = False) -> Plan:
    """base: key -> (bl, br) ؛ local/remote: key -> hash. يرجع خطة لنوع واحد من السجلات."""
    p = Plan()
    dl, dr = [], []                                    # حذف مرشَّح على الطرفين
    for k in set(base) | set(local) | set(remote):
        bl, br = base.get(k, (None, None))
        l, r = local.get(k), remote.get(k)
        lchg, rchg = l != bl, r != br
        if not lchg and not rchg:
            continue
        if l == r:
            if l is not None:
                p.same.append(k)
            continue
        if lchg and not rchg:
            if l is None:
                if not append_only:
                    dr.append(k)
            else:
                p.to_remote.append(k)
        elif rchg and not lchg:
            if r is None:
                if not append_only:
                    dl.append(k)
            else:
                p.to_local.append(k)
        else:                                          # تغيّر الاثنان وهما مختلفان
            if l is None:
                p.to_local.append(k)                   # حُذف محلياً وعُدِّل سحابياً: يبقى المعدَّل
            elif r is None:
                p.to_remote.append(k)
            else:
                p.merge.append(k)
    n_base = max(1, len(base))
    # حارس الحذف الجماعي
    if len(dr) >= MASS_MIN and len(dr) > MASS_RATIO * n_base:
        p.to_local.extend(dr)                          # اللابتوب فقد السجلات: نستعيدها من السحابة
        p.mass_guard = f"اللابتوب بدا وكأنه فقد {len(dr)} سجلاً دفعة واحدة؛ استُعيدت من السحابة بدل حذفها"
    else:
        p.del_remote = dr
    if len(dl) >= MASS_MIN and len(dl) > MASS_RATIO * n_base:
        p.to_remote.extend(dl)                         # السحابة فقدت السجلات: نعيد رفعها
        p.mass_guard = (p.mass_guard + " | " if p.mass_guard else "") + f"السحابة بدت وكأنها فقدت {len(dl)} سجلاً دفعة واحدة؛ أُعيد رفعها بدل حذفها محلياً"
    else:
        p.del_local = dl
    return p
