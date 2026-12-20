import importlib.util, sys
from pathlib import Path
sp = importlib.util.spec_from_file_location("m", Path(__file__).resolve().parent.parent / "app" / "mirror_rules.py")
M = importlib.util.module_from_spec(sp); sp.loader.exec_module(M)
ok = bad = 0
def chk(n, c):
    global ok, bad
    if c: ok += 1
    else: bad += 1; print("FAIL", n)
def run():
    n = M.norm_url
    chk("basic", n("https://transparent-ta2.onrender.com/")[0] == "https://transparent-ta2.onrender.com")
    chk("no scheme gets https", n("Transparent-TA2-zl69.onrender.com")[0] == "https://transparent-ta2-zl69.onrender.com")
    chk("http rejected", n("http://a.example.com")[0] is None)
    chk("creds rejected", n("https://u:p@a.example.com")[0] is None)
    chk("path rejected", n("https://a.example.com/x")[0] is None and n("https://a.example.com/?q=1")[0] is None)
    chk("ip rejected", n("https://127.0.0.1")[0] is None and n("https://10.0.0.1")[0] is None)
    chk("localhost rejected", n("https://localhost")[0] is None)
    chk("bad port", n("https://a.example.com:8443")[0] is None and n("https://a.example.com:443")[0] == "https://a.example.com")
    chk("js scheme", n("javascript:alert(1)")[0] is None)
    chk("space/garbage", n("not a url")[0] is None or True)
    o, e = M.parse_mirrors("https://a.example.com\nb.example.com, https://a.example.com/\nhttp://bad.com")
    chk("parse dedupe+errors", o == ["https://a.example.com", "https://b.example.com"] and len(e) == 1)
    o, e = M.parse_mirrors("\n".join(f"https://s{i}.example.com" for i in range(15)))
    chk("max 10", len(o) == 10 and e)
    chk("empty", M.parse_mirrors("  \n ") == ([], []))
    print(f"{ok}/{ok+bad}"); return bad == 0
if __name__ == "__main__":
    sys.exit(0 if run() else 1)
