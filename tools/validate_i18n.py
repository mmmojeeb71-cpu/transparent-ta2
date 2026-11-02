"""يتحقق من اكتمال ترجمة لغة: python3 tools/validate_i18n.py en [fr ...]"""
import json, re, sys, pathlib
R = pathlib.Path(__file__).resolve().parent.parent
AR = re.compile(r"[؀-ۿ]")
def shape(a, b, path, errs):
    if type(a) != type(b): errs.append(f"{path}: نوع مختلف"); return
    if isinstance(a, dict):
        if set(a) != set(b): errs.append(f"{path}: مفاتيح مختلفة {sorted(set(a)^set(b))[:5]}"); return
        for k in a: shape(a[k], b[k], f"{path}/{k}", errs)
    elif isinstance(a, list):
        if len(a) != len(b): errs.append(f"{path}: طول {len(a)}≠{len(b)}"); return
        for i, (x, y) in enumerate(zip(a, b)): shape(x, y, f"{path}[{i}]", errs)
    elif isinstance(a, str) and a.strip() and not b.strip(): errs.append(f"{path}: فارغ")
def leaves(x):
    if isinstance(x, str): yield x
    elif isinstance(x, dict):
        for v in x.values(): yield from leaves(v)
    elif isinstance(x, list):
        for v in x: yield from leaves(v)
for lg in sys.argv[1:]:
    errs = []
    ar = json.loads((R/"app/content/ar.json").read_text("utf-8"))
    d = R/"app/content/src"/lg
    try:
        parts = {}
        for f in d.glob("*.json"): parts[f.stem] = json.loads(f.read_text("utf-8"))
        src = {f.stem: json.loads(f.read_text("utf-8")) for f in (R/"app/content/src/ar").glob("*.json")}
        for n, a in src.items():
            if n not in parts: errs.append(f"ملف ناقص {n}"); continue
            shape(a, parts[n], n, errs)
        if lg not in ("ur",):
            bad = sum(1 for s in leaves(parts) if AR.search(s));
            if bad: errs.append(f"{bad} نصاً يحوي حروفاً عربية متبقية")
    except Exception as e: errs.append(f"محتوى: {e}")
    uf = R/"static/i18n"/f"{lg}.json"
    try:
        keys = json.loads((R/"static/i18n/keys.json").read_text("utf-8")); u = json.loads(uf.read_text("utf-8"))
        miss = [k for k in keys if k not in u or not str(u[k]).strip()]
        if miss: errs.append(f"قاموس الواجهة: {len(miss)} مفتاح ناقص، مثل {miss[:2]}")
        for k, v in u.items():
            if k.count("{}") != str(v).count("{}"): errs.append(f"placeholder: {k[:40]}")
            if lg not in ("ur", "ar") and AR.search(str(v)): errs.append(f"عربي متبقٍ في: {k[:40]}")
    except Exception as e: errs.append(f"قاموس: {e}")
    print(lg, "OK" if not errs else f"{len(errs)} مشكلة"); [print("  ", e) for e in errs[:15]]
