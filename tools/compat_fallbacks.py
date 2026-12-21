"""طبقة بدائل للمتصفحات/WebView القديمة (أندرويد قبل Chrome ~108): يضيف *قبل* كل تصريح حديث تصريحاً بديلاً تفهمه المتصفحات القديمة،
فتتجاهل القديمة الحديث وتعتمده الجديدة (قاعدة CSS: آخر تصريح صالح يفوز).
  • وحدات dvh/svh/lvh  → vh        (بدونها كان ارتفاع نافذة التواصل يسقط فتظهر كقائمة منبثقة لا ملء شاشة)
  • inset: ...          → top/right/bottom/left
آمن للتكرار. التشغيل:  python3 tools/compat_fallbacks.py [--check]"""
import re
import sys
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "static" / "css"
DYN = re.compile(r"\b(\d*\.?\d+)(dvh|svh|lvh)\b")
DECL = re.compile(r"(?<=[{;])(?P<pre>\s*)(?P<prop>[a-z-]+)\s*:\s*(?P<val>[^;{}]+?)\s*(?P<end>;|(?=\}))", re.S)


def inset_expand(val: str):
    v = val.strip().split()
    if not v or len(v) > 4 or any(x in ("auto",) and False for x in v):
        return None
    if len(v) == 1: t = r = b = l = v[0]
    elif len(v) == 2: t = b = v[0]; r = l = v[1]
    elif len(v) == 3: t, r, b = v; l = r
    else: t, r, b, l = v
    return f"top:{t};right:{r};bottom:{b};left:{l}"


def transform(src: str):
    n = [0]
    def rep(m):
        prop, val, pre = m.group("prop"), m.group("val"), m.group("pre")
        extra = ""
        if prop != "inset" and DYN.search(val) and not val.startswith("var("):
            fb = DYN.sub(lambda x: x.group(1) + "vh", val)
            if f"{prop}:{fb}".replace(" ", "") not in src[max(0, m.start() - 400):m.start() + 1].replace(" ", "").replace("\n", ""):
                extra = f"{prop}:{fb};"
        elif prop == "inset":
            ex = inset_expand(val)
            if ex and ex.split(";")[0].replace(" ", "") not in src[max(0, m.start() - 200):m.start() + 1].replace(" ", ""):
                extra = ex + ";"
        if not extra:
            return m.group(0)
        n[0] += 1
        return f"{pre}{extra}{prop}:{val}{m.group('end')}"
    return DECL.sub(rep, src), n[0]


def main():
    check = "--check" in sys.argv; tot = 0
    for f in sorted(CSS.glob("*.css")):
        s = f.read_text(encoding="utf8")
        # الكتلة المولَّدة للتوافق (color-mix) تُترك كما هي
        a = s.find("/* COMPAT:BEGIN"); head, tail = (s[:a], s[a:]) if a >= 0 else (s, "")
        out, n = transform(head)
        if n:
            tot += n; print(f"{f.name}: {n}")
            if not check:
                f.write_text(out + tail, encoding="utf8")
    print("المجموع", tot)
    return 1 if (check and tot) else 0


if __name__ == "__main__":
    sys.exit(main())
