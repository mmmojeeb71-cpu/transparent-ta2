"""فاحص ثابت بلا اعتماديات:  python tools/lint_py.py
يكشف: (1) أسماء غير معرّفة داخل الدوال (NameError محتمل)، (2) استيراد اسم غير موجود في وحدة المشروع،
(3) استدعاء alias.attr حيث attr غير موجود في الوحدة، (4) استدعاء دالة مشروع بعدد/أسماء وسائط لا تطابق تعريفها.
لا يشغّل الشيفرة ولا يحل محل الاختبارات؛ هو شبكة أمان سريعة."""
import ast, builtins, pathlib, symtable, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
files = sorted(p for p in (ROOT / "app").rglob("*.py"))
mods = {}                                   # اسم الوحدة (app.x) -> {names, funcs{name: ast}, tree}


def modname(p):
    return ".".join(p.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")


def toplevel(tree):
    names, funcs = set(), {}
    for n in ast.walk(tree):
        pass
    for n in tree.body:
        for sub in ast.walk(n) if isinstance(n, (ast.If, ast.Try, ast.With)) else [n]:
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub in tree.body or (isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub in (n.body if hasattr(n, "body") else [])):
                names.add(sub.name); funcs[sub.name] = sub
            elif isinstance(sub, ast.ClassDef):
                names.add(sub.name)
            elif isinstance(sub, (ast.Import, ast.ImportFrom)):
                for a in sub.names:
                    names.add((a.asname or a.name).split(".")[0])
            elif isinstance(sub, ast.Assign):
                for t in sub.targets:
                    for x in ast.walk(t):
                        if isinstance(x, ast.Name):
                            names.add(x.id)
            elif isinstance(sub, (ast.AnnAssign, ast.AugAssign)) and isinstance(sub.target, ast.Name):
                names.add(sub.target.id)
    return names, funcs


for p in files:
    src = p.read_text(encoding="utf-8")
    tree = ast.parse(src)
    names, funcs = toplevel(tree)
    mods[modname(p)] = {"names": names, "funcs": funcs, "tree": tree, "path": p, "src": src}

problems = []
B = set(dir(builtins)) | {"__file__", "__name__"}


def resolve(cur, level, module):
    base = cur.split(".")
    pkg = base[:-1] if not str(mods[cur]["path"]).endswith("__init__.py") else base
    if level:
        pkg = pkg[: len(pkg) - (level - 1)]
        return ".".join(pkg + ([module] if module else []))
    return module


def walk_scopes(tab, mname, globs):
    for sym in tab.get_symbols():
        if sym.is_referenced() and sym.is_global() and not sym.is_assigned() and sym.get_name() not in globs and sym.get_name() not in B:
            problems.append(f"{mname}: اسم غير معرّف '{sym.get_name()}' في {tab.get_name()}()")
    for ch in tab.get_children():
        walk_scopes(ch, mname, globs)


for mname, m in mods.items():
    try:
        top = symtable.symtable(m["src"], str(m["path"]), "exec")
    except SyntaxError as e:
        problems.append(f"{mname}: خطأ صياغة {e}")
        continue
    globs = set(m["names"]) | {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    for ch in top.get_children():
        walk_scopes(ch, mname, globs)
    # الاستيراد وأسماء alias
    alias = {}
    for n in ast.walk(m["tree"]):
        if isinstance(n, ast.ImportFrom) and n.level:
            target = resolve(mname, n.level, n.module)
            for a in n.names:
                sub = f"{target}.{a.name}" if target else a.name
                if sub in mods:                              # from . import backup as BK
                    alias[a.asname or a.name] = sub
                elif target in mods:
                    if a.name != "*" and a.name not in mods[target]["names"]:
                        problems.append(f"{mname}: from {target} import {a.name} — غير موجود")
                elif target.startswith("app"):
                    problems.append(f"{mname}: وحدة غير موجودة {target}")
    for n in ast.walk(m["tree"]):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in alias and isinstance(n.ctx, ast.Load):
            tgt = alias[n.value.id]
            if n.attr not in mods[tgt]["names"] and not n.attr.startswith("__"):
                problems.append(f"{mname}:{n.lineno}: {n.value.id}.{n.attr} غير موجود في {tgt}")
        if isinstance(n, ast.Call):
            f = n.func
            fn = None
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in alias:
                fn = mods[alias[f.value.id]]["funcs"].get(f.attr)
            elif isinstance(f, ast.Name):
                fn = m["funcs"].get(f.id)
            if fn is None or any(isinstance(a, ast.Starred) for a in n.args) or any(k.arg is None for k in n.keywords):
                continue
            a = fn.args
            pos = [x.arg for x in a.posonlyargs + a.args]
            req = len(pos) - len(a.defaults)
            if len(n.args) > len(pos) and not a.vararg:
                problems.append(f"{mname}:{n.lineno}: {fn.name}() وسائط موضعية أكثر من اللازم")
            kwn = {k.arg for k in n.keywords}
            names_ok = set(pos) | {x.arg for x in a.kwonlyargs}
            for k in kwn:
                if k not in names_ok and not a.kwarg:
                    problems.append(f"{mname}:{n.lineno}: {fn.name}() لا يقبل الوسيط {k}")
            given = set(pos[: len(n.args)]) | kwn
            miss = [x for x in pos[:req] if x not in given]
            kreq = [x.arg for x, d in zip(a.kwonlyargs, a.kw_defaults) if d is None and x.arg not in kwn]
            if (miss or kreq) and not any(d for d in n.decorator_list if False):
                # دوال FastAPI تُستدعى بالحقن لا مباشرة؛ نتجاهل التي لها ديكورات مسار
                if not fn.decorator_list:
                    problems.append(f"{mname}:{n.lineno}: {fn.name}() ينقصه الوسيط {miss + kreq}")
# ── (5) أعمدة النماذج: Model.attr و Model(kw=...) و filter_by(kw=...) على نماذج database.py
dbm = mods["app.database"]["tree"]
classes = {c.name: c for c in dbm.body if isinstance(c, ast.ClassDef)}


def cols(name, seen=()):
    c = classes.get(name)
    out = set()
    if not c:
        return out
    for b in c.bases:
        if isinstance(b, ast.Name) and b.id in classes and b.id not in seen:
            out |= cols(b.id, seen + (name,))
    for n in c.body:
        if isinstance(n, ast.Assign):
            out |= {t.id for t in n.targets if isinstance(t, ast.Name)}
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.add(n.name)
    return out


MODEL_COLS = {n: cols(n) for n, c in classes.items() if any(isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in x.targets) for x in c.body)}
OK_ATTR = {"metadata", "query", "__table__", "__tablename__", "__mapper__", "__name__", "c"}
for mname, m in mods.items():
    imported = {a.asname or a.name for n in ast.walk(m["tree"]) if isinstance(n, ast.ImportFrom) and n.level for a in n.names}
    local = set(MODEL_COLS) if mname == "app.database" else imported & set(MODEL_COLS)
    for n in ast.walk(m["tree"]):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in local and n.attr not in MODEL_COLS[n.value.id] and n.attr not in OK_ATTR:
            problems.append(f"{mname}:{n.lineno}: {n.value.id}.{n.attr} — عمود/خاصية غير موجودة في النموذج")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in local:
            for k in n.keywords:
                if k.arg and k.arg not in MODEL_COLS[n.func.id]:
                    problems.append(f"{mname}:{n.lineno}: {n.func.id}({k.arg}=…) — عمود غير موجود")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "filter_by":
            ch = n.func.value
            while isinstance(ch, ast.Call) and isinstance(ch.func, ast.Attribute) and ch.func.attr in ("filter", "filter_by", "order_by", "limit"):
                ch = ch.func.value
            if isinstance(ch, ast.Call) and isinstance(ch.func, ast.Attribute) and ch.func.attr == "query" and ch.args and isinstance(ch.args[0], ast.Name) and ch.args[0].id in local:
                for k in n.keywords:
                    if k.arg and k.arg not in MODEL_COLS[ch.args[0].id]:
                        problems.append(f"{mname}:{n.lineno}: filter_by({k.arg}=…) غير موجود في {ch.args[0].id}")
if problems:
    print("\n".join(sorted(set(problems))))
    print(f"\n{len(set(problems))} ملاحظة")
    sys.exit(1)
print(f"✓ فُحصت {len(mods)} وحدة: لا أسماء غير معرّفة ولا استيرادات/وسائط غير متطابقة")
