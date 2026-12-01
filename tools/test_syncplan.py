"""اختبارات مخطِّط المزامنة الثلاثية (بلا قاعدة بيانات). التشغيل: python3 tools/test_syncplan.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import importlib.util
spec = importlib.util.spec_from_file_location("syncplan", os.path.join(os.path.dirname(__file__), "..", "app", "syncplan.py"))
m = importlib.util.module_from_spec(spec); sys.modules["syncplan"] = m; spec.loader.exec_module(m)
plan_kind = m.plan_kind
ok = 0
def t(name, cond):
    global ok
    assert cond, name
    ok += 1

# أول مزامنة: كل جهة فيها بيانات مختلفة
p = plan_kind({}, {"a": "1", "b": "2"}, {"b": "2", "c": "3", "d": "4"})
t("جديد محلي يُرفع", p.to_remote == ["a"])
t("جديد سحابي يُسحب", sorted(p.to_local) == ["c", "d"])
t("متطابق يُسجَّل فقط", p.same == ["b"])
t("لا حذف في الأولى", not p.del_local and not p.del_remote)
# تعارض أول مزامنة
p = plan_kind({}, {"x": "1"}, {"x": "2"}); t("تعارض يُدمج", p.merge == ["x"])
# تعديل محلي فقط
p = plan_kind({"x": ("1", "1")}, {"x": "9"}, {"x": "1"}); t("تعديل محلي يُرفع", p.to_remote == ["x"])
# تعديل سحابي فقط
p = plan_kind({"x": ("1", "1")}, {"x": "1"}, {"x": "9"}); t("تعديل سحابي يُسحب", p.to_local == ["x"])
# حذف محلي ← يُحذف من السحابة
p = plan_kind({"x": ("1", "1")}, {}, {"x": "1"}); t("حذف محلي ينتقل", p.del_remote == ["x"])
# حذف سحابي ← يُحذف محلياً
p = plan_kind({"x": ("1", "1")}, {"x": "1"}, {}); t("حذف سحابي ينتقل", p.del_local == ["x"])
# حذف محلي + تعديل سحابي ← التعديل يغلب (لا خسارة)
p = plan_kind({"x": ("1", "1")}, {}, {"x": "9"}); t("التعديل يغلب الحذف 1", p.to_local == ["x"] and not p.del_remote)
p = plan_kind({"x": ("1", "1")}, {"x": "9"}, {}); t("التعديل يغلب الحذف 2", p.to_remote == ["x"] and not p.del_local)
# حذف على الطرفين
p = plan_kind({"x": ("1", "1")}, {}, {}); t("حذف مزدوج لا شيء", not (p.del_local or p.del_remote or p.to_local or p.to_remote))
# تعديلان
p = plan_kind({"x": ("1", "1")}, {"x": "a"}, {"x": "b"}); t("تعديلان يُدمجان", p.merge == ["x"])
# تعديلان انتهيا لنفس الناتج
p = plan_kind({"x": ("1", "1")}, {"x": "a"}, {"x": "a"}); t("ناتج متساوٍ", p.same == ["x"] and not p.merge)
# بصمات مختلفة التطبيع لكن لا أحد تغيّر: لا شيء
p = plan_kind({"x": ("L", "R")}, {"x": "L"}, {"x": "R"}); t("لا تغيّر = لا عمل", not (p.to_local or p.to_remote or p.merge or p.same))
# حارس الحذف الجماعي: اللابتوب فُرِّغ
base = {str(i): ("h", "h") for i in range(100)}
p = plan_kind(base, {}, {k: "h" for k in base}); t("حارس: لا حذف سحابي", not p.del_remote and len(p.to_local) == 100 and p.mass_guard)
# السحابة أُعيد تشغيلها فارغة
p = plan_kind(base, {k: "h" for k in base}, {}); t("حارس: لا حذف محلي", not p.del_local and len(p.to_remote) == 100 and p.mass_guard)
# حذف عدد صغير يمر
p = plan_kind(base, {k: "h" for k in list(base)[:95]}, {k: "h" for k in base}); t("حذف 5 يمر", len(p.del_remote) == 5 and not p.mass_guard)
# سجلات تُلحق فقط (أحداث): لا حذف أبداً
p = plan_kind({"e": ("1", "1")}, {}, {"e": "1"}, append_only=True); t("append_only", not p.del_remote and not p.to_local)
print(f"✓ {ok} اختباراً نجح")
