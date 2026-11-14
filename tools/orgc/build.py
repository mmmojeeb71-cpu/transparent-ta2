"""يُولِّد أدلة المؤسسات في المركز التعليمي بثماني لغات ويدمجها: python3 tools/orgc/build.py (من جذر المشروع)."""
import importlib.util, json, pathlib, subprocess, sys
here = pathlib.Path(__file__).resolve().parent
root = here.parent.parent
sys.path.insert(0, str(here))
from shape import SHAPE
for lg in "ar en fr es tr ru zh ur".split():
    s = importlib.util.spec_from_file_location("l_" + lg, here / f"l_{lg}.py"); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); D = m.D
    src = root / "app" / "content" / "src" / lg
    pages = {}
    for slug, sh in SHAPE.items():
        t = D["pages"][slug]; secs = []
        assert len(t["s"]) == len(sh["ids"]), (lg, slug)
        for sid, x in zip(sh["ids"], t["s"]):
            sec = {"h": x["h"], "id": sid}
            if x.get("p"): sec["p"] = [x["p"]]
            if x.get("st"): sec["steps"] = [{"t": a, "d": b} for a, b in x["st"]]
            if x.get("l"): sec["list"] = x["l"]
            if x.get("tip"): sec["tip"] = x["tip"]
            secs.append(sec)
        doc = {"group": "institution", "icon": sh["icon"], "title": t["t"], "desc": t["d"], "read": t["r"], "related": sh["related"], "sections": secs}
        if sh["art"]: doc["art"] = sh["art"]
        pages[slug] = doc
    (src / "pages_c1.json").write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
    g = json.loads((src / "groups.json").read_text(encoding="utf-8"))
    ng = {}
    for k, v in g.items():
        if k == "more": ng["institution"] = D["group"]
        if k != "institution": ng[k] = v
    (src / "groups.json").write_text(json.dumps(ng, ensure_ascii=False, indent=2), encoding="utf-8")
    u = json.loads((src / "ui.json").read_text(encoding="utf-8")); u["art_org"] = D["art"]
    (src / "ui.json").write_text(json.dumps(u, ensure_ascii=False, indent=2), encoding="utf-8")
    f = json.loads((src / "faq.json").read_text(encoding="utf-8"))
    f = [x for x in f if x.get("g") != D["faqg"]] + [{"g": D["faqg"], "q": q, "a": a} for q, a in D["faq"]]
    (src / "faq.json").write_text(json.dumps(f, ensure_ascii=False, indent=2), encoding="utf-8")
mc = root / "tools" / "merge_content.py"; t = mc.read_text(encoding="utf-8")
if "pages_c1" not in t:
    mc.write_text(t.replace('"pages_b2")', '"pages_b2", "pages_c1")'), encoding="utf-8")
subprocess.run([sys.executable, str(mc)], check=True)
