"""يولّد طبقة توافق للمتصفحات القديمة (أندرويد/WebView قبل Chrome 111) التي لا تدعم color-mix():
كل قاعدة تستخدم color-mix تُنسخ في آخر الملف داخل  @supports not (color: color-mix(...))  بألوان بسيطة (var(--brand) …)،
فلا يظهر الزر الأساسي شفافاً ولا تختفي الألوان. آمن للتكرار: يستبدل الكتلة السابقة. التشغيل:  python3 tools/compat_css.py"""
import re
import sys
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "static" / "css"
BEGIN, END = "/* COMPAT:BEGIN — مُولَّد بـ tools/compat_css.py، لا تعدّله يدوياً */", "/* COMPAT:END */"


def split_top(s: str):
    """يقسّم النص إلى (prelude, body) على المستوى الأعلى، متجاهلاً التعليقات."""
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    out, depth, start, pre = [], 0, 0, 0
    for i, ch in enumerate(s):
        if ch == "{":
            if depth == 0:
                pre_text, start = s[pre:i].strip(), i + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append((pre_text, s[start:i]))
                pre = i + 1
    return out


def args(inner: str):
    parts, d, cur = [], 0, ""
    for ch in inner:
        if ch == "(":
            d += 1
        elif ch == ")":
            d -= 1
        if ch == "," and d == 0:
            parts.append(cur.strip()); cur = ""
        else:
            cur += ch
    parts.append(cur.strip())
    return parts


def simplify(v: str) -> str:
    while True:
        i = v.find("color-mix(")
        if i < 0:
            return v
        j, d = i + 10, 1
        while d:
            d += {"(": 1, ")": -1}.get(v[j], 0); j += 1
        p = args(v[i + 10:j - 1])           # ['in srgb', 'A 62%', 'B']
        m = re.match(r"^(.*?)\s+(\d+(?:\.\d+)?)%$", p[1]) if len(p) > 1 else None
        a, pct = (m.group(1), float(m.group(2))) if m else (p[1], 50.0)
        b = re.sub(r"\s+\d+(?:\.\d+)?%$", "", p[2]) if len(p) > 2 else "transparent"
        r = a if pct >= (30 if b.strip() == "transparent" else 50) else b
        v = v[:i] + r + v[j:]


def fallback_rules(items, wrap=None):
    out = []
    for pre, body in items:
        if pre.startswith("@media"):
            out += fallback_rules(split_top(body), pre)
        elif pre.startswith("@"):
            continue
        elif "color-mix(" in body:
            out.append((wrap, f"{pre} {{{simplify(body)}}}"))
    return out


def process(p: Path):
    s = p.read_text(encoding="utf-8")
    s = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", "", s, flags=re.S).rstrip() + "\n"
    rules = fallback_rules(split_top(s))
    if not rules:
        p.write_text(s, encoding="utf-8"); return 0
    lines, cur = [], None
    for wrap, r in rules:
        if wrap != cur:
            if cur:
                lines.append("  }")
            if wrap:
                lines.append(f"  {wrap} {{")
            cur = wrap
        lines.append(("    " if wrap else "  ") + r)
    if cur:
        lines.append("  }")
    block = f"\n{BEGIN}\n@supports not (color: color-mix(in srgb, red 50%, blue)) {{\n" + "\n".join(lines) + f"\n}}\n{END}\n"
    p.write_text(s + block, encoding="utf-8")
    return len(rules)


if __name__ == "__main__":
    for f in sorted(CSS.glob("*.css")):
        n = process(f)
        if n:
            print(f.name, n, "قاعدة توافق")
