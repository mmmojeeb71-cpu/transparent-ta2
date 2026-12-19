"""اختبار المنطق النقي للاستعادة القسرية (بلا قاعدة بيانات)."""
import gzip, json, sys, tarfile, tempfile, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import importlib.util
spec = importlib.util.spec_from_file_location("rr", Path(__file__).resolve().parent.parent / "app" / "restore_rules.py")
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

ok = bad = 0
def chk(n, c):
    global ok, bad
    if c: ok += 1
    else: bad += 1; print("FAIL", n)

def run():
    t = Path(tempfile.mkdtemp())
    rows = [{"id": 1, "name": "أ", "at": {"$dt": "2026-12-18T19:31:00"}}, {"id": 2, "name": "ب", "at": None}]
    def jl(p):
        with gzip.open(p, "wt", encoding="utf-8") as g:
            for r in rows: g.write(json.dumps(r, ensure_ascii=False) + "\n")
    # tar.gz باسم غريب
    src = t / "src"; (src / "tables").mkdir(parents=True); jl(src / "tables" / "users.jsonl.gz")
    (src / "manifest.json").write_text('{"tables":{"users":2}}')
    tg = t / "my weird name (1).bin"
    with tarfile.open(tg, "w:gz") as tf: tf.add(src, arcname=".")
    chk("sniff gzip", R.sniff(tg) == "gzip")
    r = R.extract_any(tg, t / "o1", None, [])
    chk("tar tables", list(r["tables"]) == ["users"])
    got = [x for x in R.read_rows(r["tables"]["users"])]
    chk("rows 2", len(got) == 2)
    # zip
    zp = t / "backup.dat"
    with zipfile.ZipFile(zp, "w") as z: z.write(src / "tables" / "users.jsonl.gz", "tables/users.jsonl.gz")
    chk("sniff zip", R.sniff(zp) == "zip")
    chk("zip tables", "users" in R.extract_any(zp, t / "o2", None, [])["tables"])
    # zip slip
    ev = t / "evil.zip"
    with zipfile.ZipFile(ev, "w") as z: z.writestr("../../evil.txt", "x"); z.write(src / "tables" / "users.jsonl.gz", "tables/users.jsonl.gz")
    R.extract_any(ev, t / "o3", None, [])
    chk("no zip slip", not (t / "evil.txt").exists() and not (t.parent / "evil.txt").exists())
    # ملف جدول وحيد
    one = t / "whatever"; jl(one)
    one2 = t / "students.jsonl.gz"; jl(one2)
    chk("single table", "students" in R.extract_any(one2, t / "o4", None, [])["tables"])
    # json array
    ja = t / "orders.json"; ja.write_text(json.dumps(rows))
    r5 = R.extract_any(ja, t / "o5", None, [])
    chk("json array", len(list(R.read_rows(r5["tables"]["orders"]))) == 2)
    # سطر تالف
    bd = t / "x.jsonl"; bd.write_text('{"a":1}\n{bad\n{"a":2}\n')
    rr = list(R.read_rows(bd))
    chk("bad line flagged", len(rr) == 3 and isinstance(rr[1], ValueError))
    # unknown
    un = t / "junk"; un.write_bytes(b"hello world" * 10)
    try: R.extract_any(un, t / "o6", None, []); chk("unknown raises", False)
    except ValueError: chk("unknown raises", True)
    # ttabak: فك التشفير بعدة عبارات
    mg = t / "e.ttabak"; mg.write_bytes(R.MAGIC + b"x" * 40)
    calls = []
    def dec(s, d, p):
        calls.append(p)
        if p != "right": raise ValueError("bad")
        Path(d).write_bytes(Path(tg).read_bytes())
    r7 = R.extract_any(mg, t / "o7", dec, ["a", "b", "right"])
    chk("passphrase loop", calls == ["a", "b", "right"] and "users" in r7["tables"])
    try: R.extract_any(mg, t / "o8", dec, ["a"]); chk("all fail raises", False)
    except ValueError as e: chk("all fail raises", "عبارة السر" in str(e))
    chk("passphrases dedupe", R.passphrases("x", "x", "s") == ["x", "derived:s", "s"])
    chk("passphrases none", R.passphrases(None, None, None) == [])
    # fix_row
    cols = {"id": ("int", False, False, True), "n": ("str", False, False, False), "c": ("dt", False, False, False),
            "f": ("bool", False, True, False), "x": ("float", True, False, False)}
    fx, ch = R.fix_row({"id": "7", "n": None, "zzz": 1, "x": "2.5"}, cols)
    chk("coerce+fill", fx["id"] == 7 and fx["n"] == "" and fx["x"] == 2.5 and "zzz" not in fx and "c" in fx and "f" not in fx)
    fx2, _ = R.fix_row({"n": "a", "c": {"$dt": "2026-01-02T03:04:05"}}, cols)
    chk("pk not invented", "id" not in fx2 or fx2.get("id") is None)
    chk("dt decode", fx2["c"].year == 2026)
    chk("bad int -> default", R.fix_row({"id": 1, "n": "q", "c": "2026-01-01", "x": "abc"}, cols)[0]["x"] is None)
    chk("table_name", R.table_name_of("a/b/users.jsonl.gz") == "users" and R.table_name_of("m.txt") is None)
    print(f"{ok}/{ok+bad}")
    return bad == 0

if __name__ == "__main__":
    sys.exit(0 if run() else 1)
