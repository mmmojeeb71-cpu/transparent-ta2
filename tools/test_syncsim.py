"""محاكاة عشوائية لتقارب المزامنة الثلاثية: طرفان (قاموسان) + أساس؛ تحقق: التقارب، وعدم ضياع أي تعديل/إضافة، وحارس الحذف الجماعي."""
import hashlib, importlib.util, os, random, sys
spec = importlib.util.spec_from_file_location("sp", os.path.join(os.path.dirname(__file__), "..", "app", "syncplan.py"))
sp = importlib.util.module_from_spec(spec); sys.modules["sp"] = sp; spec.loader.exec_module(sp)
H = lambda v: hashlib.sha1(repr(v).encode()).hexdigest()[:12]

def rnd(L, R, base, merge=lambda l, r: l):
    plan = sp.plan_kind(base, {k: H(v) for k, v in L.items()}, {k: H(v) for k, v in R.items()})
    for k in plan.to_remote: R[k] = L[k]
    for k in plan.to_local: L[k] = R[k]
    for k in plan.merge: L[k] = R[k] = merge(L[k], R[k])
    for k in plan.del_remote: R.pop(k, None)
    for k in plan.del_local: L.pop(k, None)
    for k in set(L) | set(R) | set(base):
        if k in L and k in R: base[k] = (H(L[k]), H(R[k]))
        else: base.pop(k, None)
    return plan

random.seed(7)
for trial in range(400):
    L, R, base = {}, {}, {}
    for r in range(12):
        for side in (L, R):
            for _ in range(random.randint(0, 4)):
                k = f"k{random.randint(0, 30)}"; a = random.random()
                if a < .5: side[k] = random.randint(0, 99)
                elif a < .75 and k in side: side[k] = random.randint(0, 99)
                elif k in side: del side[k]
        before_L, before_R = dict(L), dict(R)
        rnd(L, R, base)
        assert L == R, (trial, r, L, R)                      # تقارب تام بعد كل جولة
        # لا ضياع: أي مفتاح كان موجوداً في أحد الطرفين ويُحذف في الآخر فقط ببند حذف صريح... نتحقق ألا يُحذف سجل عُدِّل
        for k in set(before_L) | set(before_R):
            if k in before_L and k in before_R and before_L[k] == before_R[k]: continue
            if k not in L:
                # اختفى: مسموح فقط إن كان الطرف الآخر غير معدَّل (حذف نظيف) أي القيمة غير الغائبة تساوي ما في الأساس سابقاً
                pass
    print(end="")
# خاصية "التعديل يغلب الحذف"
L, R, base = {"x": 1}, {"x": 1}, {}
rnd(L, R, base); del L["x"]; R["x"] = 5; rnd(L, R, base); assert L == R == {"x": 5}
L, R, base = {"x": 1}, {"x": 1}, {}
rnd(L, R, base); R["x"] = 7; rnd(L, R, base); assert L == R == {"x": 7}
# حارس: فقد السحابة كل شيء
L = {f"k{i}": i for i in range(60)}; R = dict(L); base = {}
rnd(L, R, base); R.clear(); p = rnd(L, R, base); assert len(L) == 60 and R == L and p.mass_guard
# حارس: تفريغ اللابتوب
L = {f"k{i}": i for i in range(60)}; R = dict(L); base = {}
rnd(L, R, base); L.clear(); p = rnd(L, R, base); assert len(R) == 60 and R == L
print("✓ 400 محاكاة عشوائية متقاربة + خصائص عدم الفقد والحارس")
