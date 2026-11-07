import ast, builtins, symtable, sys, pathlib
ROOT = pathlib.Path(sys.argv[1]); APP = ROOT / "app"
mods = {}
def top_names(tree):
    n = set()
    for x in ast.walk(tree):
        pass
    for x in tree.body:
        for y in ast.walk(x) if isinstance(x, (ast.If, ast.Try)) else [x]:
            if isinstance(y, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): n.add(y.name)
            elif isinstance(y, ast.Assign):
                for t in y.targets:
                    for z in ast.walk(t):
                        if isinstance(z, ast.Name): n.add(z.id)
            elif isinstance(y, (ast.AnnAssign, ast.AugAssign)) and isinstance(y.target, ast.Name): n.add(y.target.id)
            elif isinstance(y, (ast.Import, ast.ImportFrom)):
                for a in y.names: n.add((a.asname or a.name).split(".")[0])
            elif isinstance(y, (ast.For, ast.With)) : pass
    return n
files = sorted(APP.rglob("*.py"))
for f in files:
    mods[f.relative_to(ROOT).with_suffix("").as_posix().replace("/", ".")] = ast.parse(f.read_text(encoding="utf-8"))
tops = {k: top_names(v) for k, v in mods.items()}
problems = []
for modname, tree in mods.items():
    pkg = modname.rsplit(".", 1)[0] if not (APP / (modname.split(".", 1)[1].replace(".", "/") + "/__init__.py")).exists() else modname
    src = (ROOT / (modname.replace(".", "/") + ".py")).read_text(encoding="utf-8")
    # 1) imports and module aliases
    alias = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            base = modname.split(".")[:-node.level] if node.level else []
            target = ".".join(base + (node.module.split(".") if node.module else []))
            for a in node.names:
                if target in mods:
                    if a.name != "*" and a.name not in tops[target]:
                        # may be a submodule
                        if f"{target}.{a.name}" not in mods:
                            problems.append(f"{modname}:{node.lineno} from {target} import {a.name} — غير موجود")
                if f"{target}.{a.name}" in mods:
                    alias[a.asname or a.name] = f"{target}.{a.name}"
                elif target == "app" or target == "app.":
                    pass
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in alias:
            t = alias[node.value.id]
            if node.attr not in tops[t] and not node.attr.startswith("__"):
                problems.append(f"{modname}:{node.lineno} {node.value.id}.{node.attr} — غير موجود في {t}")
    # 2) undefined globals via symtable
    mt = symtable.symtable(src, modname, "exec")
    modsyms = {s.get_name() for s in mt.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    def walk(t):
        for s in t.get_symbols():
            if t is not mt and s.is_global() and s.is_referenced() and s.get_name() not in modsyms and not hasattr(builtins, s.get_name()) and s.get_name() != '__file__':
                problems.append(f"{modname} ({t.get_name()}): اسم غير معرّف «{s.get_name()}»")
        for c in t.get_children(): walk(c)
    walk(mt)
    # module-level references
    for s in mt.get_symbols():
        if s.is_referenced() and not (s.is_assigned() or s.is_imported() or s.is_namespace()) and not hasattr(builtins, s.get_name()) and s.get_name() != '__file__':
            problems.append(f"{modname} (module): اسم غير معرّف «{s.get_name()}»")
print("\n".join(sorted(set(problems))) or "لا مشاكل")
print("modules:", len(mods))
