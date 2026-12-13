"""اختبار منطق إعادة ترتيب المواد (دالة نقية، بلا قاعدة بيانات)."""
import ast, pathlib
src = (pathlib.Path(__file__).resolve().parent.parent / "app/routers/lms.py").read_text(encoding="utf-8")
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "reorder_seq")
ns = {}
exec(ast.unparse(fn), ns)
r = ns["reorder_seq"]
cases = [
    (([5, 4, 3, 2, 1], [1, 2, 3, 4, 5]), [1, 2, 3, 4, 5]),
    (([5, 4, 3, 2, 1], [3, 5]), [3, 4, 5, 2, 1]),
    (([9, 8, 7], [7]), [9, 8, 7]),
    (([1, 2, 3, 4], [4, 1]), [4, 2, 3, 1]),
    (([1, 2, 3], []), [1, 2, 3]),
]
bad = [(a, e, r(*a)) for a, e in cases if r(*a) != e]
print("✗" if bad else "✓", len(cases), "حالات ترتيب", bad or "")
raise SystemExit(1 if bad else 0)
