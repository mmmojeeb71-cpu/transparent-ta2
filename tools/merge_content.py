"""يدمج أجزاء المحتوى app/content/src/{lang}/*.json في ملف واحد app/content/{lang}.json."""
import json, sys, pathlib
root = pathlib.Path(__file__).resolve().parent.parent / "app" / "content"
langs = sys.argv[1:] or [p.name for p in (root / "src").iterdir() if p.is_dir()]
for lg in langs:
    d = root / "src" / lg
    out = {"ui": json.loads((d / "ui.json").read_text(encoding="utf-8")), "groups": json.loads((d / "groups.json").read_text(encoding="utf-8")), "pages": {}}
    for n in ("pages_a1", "pages_a2", "pages_a3", "pages_a4", "pages_b1", "pages_b2", "pages_c1"):
        f = d / f"{n}.json"
        if f.exists():
            out["pages"].update(json.loads(f.read_text(encoding="utf-8")))
    for k in ("faq", "blog", "legal"):
        f = d / f"{k}.json"
        if f.exists():
            out[k] = json.loads(f.read_text(encoding="utf-8"))
    (root / f"{lg}.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(lg, len(out["pages"]), "pages", len(out.get("faq", [])), "faq", len(out.get("blog", {})), "blog", (root / f"{lg}.json").stat().st_size, "bytes")
