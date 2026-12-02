"""يطابق مسارات /api التي تستدعيها واجهات JS مع المسارات المعرّفة في الخادم، ويكشف تكرار (طريقة+مسار) بين الموجّهات.  python tools/check_routes.py"""
import ast, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
routes = {}                                   # (METHOD, regex) -> مصدر
dups = []
for p in sorted((ROOT / "app").rglob("*.py")):
    tree = ast.parse(p.read_text(encoding="utf-8"))
    prefix = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", "") == "APIRouter":
            pf = next((k.value.value for k in n.value.keywords if k.arg == "prefix" and isinstance(k.value, ast.Constant)), "")
            for t in n.targets:
                if isinstance(t, ast.Name):
                    prefix[t.id] = pf
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in n.decorator_list:
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in ("get", "post", "put", "delete", "patch") and d.args and isinstance(d.args[0], ast.Constant):
                    base = d.func.value.id if isinstance(d.func.value, ast.Name) else ""
                    path = prefix.get(base, "") + d.args[0].value
                    rx = "^" + re.sub(r"\{[^}]+:path\}", ".+", re.sub(r"\{[^}]+\}", "[^/]+", path)) + "$"
                    key = (d.func.attr.upper(), rx)
                    if key in routes:
                        dups.append(f"تكرار {key[0]} {path}: {routes[key]} و {p.name}:{n.name}")
                    routes[key] = f"{p.name}:{n.name}"
paths = [re.compile(rx) for (_m, rx) in routes]
bad = []
for j in sorted((ROOT / "static").rglob("*.js")) + sorted((ROOT / "static").glob("*.html")):
    src = j.read_text(encoding="utf-8")
    for m in re.finditer(r"""(?:api|fetch|post|download|every)\(\s*(['"`])(/api/[^'"`]*?)\1""", src):
        u = re.sub(r"\$\{[^}]*\}", "X", m.group(2)).split("?")[0]
        u = (u + "X") if u.endswith("/") else u            # 'prefix/' + id  ← بادئة تتبعها قيمة
        if "/api/super/billing/webhook" in u:
            continue
        if not any(rx.match(u) for rx in paths):
            bad.append(f"{j.name}: {m.group(2)}")
            continue
        if m.group(0).startswith("api(") and re.match(r"\s*[,)]", src[m.end(): m.end() + 5]):      # الاستدعاءات المركّبة بـ + تُتخطّى
            tail = src[m.end(): m.end() + 220]
            mm = re.match(r"\s*,\s*\{[^}]*?method:\s*['\"](\w+)['\"]", tail)
            meth = (mm.group(1).upper() if mm else "GET")
            if not any(re.match(rx, u) and mt == meth for (mt, rx) in routes):
                bad.append(f"{j.name}: {meth} {m.group(2)} — الطريقة غير معرّفة لهذا المسار")
# كل APIRouter معرَّف يجب أن يُسجَّل في main.py (وإلا تصير مساره 404 بصمت كما حدث لـ admissions.pub)
_main = (pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "app" / "main.py").read_text(encoding="utf-8")
_loop = re.search(r"for r in \(([^)]*)\):\s*\n\s*app\.include_router\(r\.router\)", _main)
_in_loop = {x.strip() for x in _loop.group(1).replace("\n", " ").split(",")} if _loop else set()
for f in sorted((pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "app").rglob("*.py")):
    for var in re.findall(r"^(\w+)\s*=\s*APIRouter\(", f.read_text(encoding="utf-8"), re.M):
        ok = (var == "router" and f.stem in _in_loop) or re.search(rf"include_router\(\s*{f.stem}\.{var}\b", _main)
        if not ok:
            bad.append(f"{f.name}: الموجّه {var} غير مسجَّل في main.py")
for d in dups:
    print(d)
for b in sorted(set(bad)):
    print("مسار بلا خادم:", b)
if dups or bad:
    sys.exit(1)
print(f"✓ {len(routes)} مسار خادم؛ كل استدعاءات الواجهة لها مسارات، ولا تكرار")
