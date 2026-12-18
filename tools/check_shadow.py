"""يكشف مسارات ثابتة يسبقها مسار ببارامتر في نفس الملف (فتُلتقط خطأً فتعطي 422)."""
import re, glob, sys
bad = 0
for f in sorted(glob.glob("app/routers/*.py")):
    seen = []
    for m in re.finditer(r'@router\.(get|post|put|delete)\("([^"]+)"', open(f, encoding="utf-8").read()):
        meth, path = m.groups()
        for pm, pp in seen:
            if pm == meth and "{" in pp and "{" not in path and re.match("^" + re.sub(r"\{[^/]+\}", "[^/]+", pp) + "$", path):
                print("ظل:", f, meth, pp, "يحجب", path); bad += 1
        seen.append((meth, path))
print("لا مسارات محجوبة" if not bad else f"{bad} مسار محجوب"); sys.exit(1 if bad else 0)
