"""يستخرج كل نصوص واجهة التطبيق العربية (HTML/JS/Python) إلى قائمة مفاتيح لترجمتها. placeholders: ${..} و{..} تصبح {}.
التطبيع: تجميع المسافات وقص الأطراف — ويجب أن يطابقه i18n.js وقت التشغيل."""
import ast, glob, json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AR = re.compile(r"[؀-ۿ]")
SKIP_JS = {"super.js", "i18n.js", "site.js"}
SKIP_HTML = {"super.html"}
found: dict = {}


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def add(piece):
    p = norm(piece)
    p = re.sub(r"^[\s{}:،,.\-–—|·•()\[\]!?؟؛…✓✗×]+|[\s{}:،,.\-–—|·•()\[\]!?؟؛…✓✗×]+$", lambda m: "", p) if False else p
    if not AR.search(p):
        return
    if re.fullmatch(r"[{}\s]*", p):
        return
    found.setdefault(p, len(found))


def split_html(s):
    """نص قد يحوي وسوماً ← قطع نصية"""
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    for attr in re.finditer(r'\b(?:placeholder|aria-label|title|alt|content|label)\s*=\s*"([^"]*)"', s):
        add(attr.group(1))
    for t in re.split(r"<[^>]*>", s):
        add(t)


def js_strings(src):
    """مفكك بسيط: يرجع محتوى كل literal (مع ${} ← \x01) بعد تجاهل التعليقات."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == "/" and src[i:i + 2] == "//":
            i = src.find("\n", i); i = n if i < 0 else i
        elif c == "/" and src[i:i + 2] == "/*":
            j = src.find("*/", i + 2); i = n if j < 0 else j + 2
        elif c in "'\"":
            j, buf = i + 1, []
            while j < n and src[j] != c and src[j] != "\n":
                if src[j] == "\\" and j + 1 < n:
                    buf.append(src[j + 1] if src[j + 1] not in "nt" else " "); j += 2
                else:
                    buf.append(src[j]); j += 1
            out.append("".join(buf)); i = j + 1
        elif c == "`":
            j, buf, depth = i + 1, [], 0
            while j < n:
                if src[j] == "\\" and j + 1 < n:
                    buf.append(src[j + 1] if src[j + 1] not in "nt" else " "); j += 2; continue
                if depth == 0 and src[j] == "`":
                    break
                if depth == 0 and src[j:j + 2] == "${":
                    depth, j = 1, j + 2; buf.append("\x01")
                    inner = []
                    while j < n and depth:
                        ch = src[j]
                        if ch == "{": depth += 1
                        elif ch == "}": depth -= 1
                        elif ch in "'\"`":                 # نص داخل التعبير: قد يحوي نصاً عربياً مستقلاً
                            q, k = ch, j + 1
                            while k < n and src[k] != q:
                                k += 2 if src[k] == "\\" else 1
                            inner.append(src[j:k + 1]); j = k
                        j += 1
                    out.extend(js_strings("\n".join(inner)))
                    continue
                buf.append(src[j]); j += 1
            out.append("".join(buf)); i = j + 1
        else:
            i += 1
    return out


def do_js(path):
    for lit in js_strings(open(path, encoding="utf-8").read()):
        lit = lit.replace("\x01", "{}")
        if "<" in lit and ">" in lit:
            split_html(lit)
        else:
            add(lit)


def do_html(path):
    s = open(path, encoding="utf-8").read()
    for m in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", s, flags=re.S):
        for lit in js_strings(m.group(1)):
            add(lit.replace("\x01", "{}"))
    s = re.sub(r"<script.*?</script>|<style.*?</style>", "", s, flags=re.S)
    split_html(s)


def do_py(path):
    t = ast.parse(open(path, encoding="utf-8").read())
    doc = set()
    for n in ast.walk(t):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant):
            doc.add(id(n.body[0].value))
    for n in ast.walk(t):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc:
            if "<" in n.value and ">" in n.value: split_html(n.value)
            else: add(n.value)
        elif isinstance(n, ast.JoinedStr):
            parts = []
            for v in n.values:
                parts.append(v.value if isinstance(v, ast.Constant) else "{}")
            add("".join(parts))


for f in sorted(glob.glob(os.path.join(ROOT, "static", "*.html"))):
    if os.path.basename(f) not in SKIP_HTML: do_html(f)
for f in sorted(glob.glob(os.path.join(ROOT, "static", "js", "*.js"))):
    if os.path.basename(f) not in SKIP_JS: do_js(f)
for f in ["core.py", "ads.py", "quizparse.py"] + ["routers/" + x for x in ("auth", "students", "attendance", "quizzes", "student", "lms", "audit", "reports")]:
    p = os.path.join(ROOT, "app", f if f.endswith(".py") else f + ".py")
    do_py(p)
keys = sorted(found, key=found.get)
# حذف الأجزاء التي هي مجرد أسماء تقنية أو نصوص مخصصة للمدير الأعلى
os.makedirs(os.path.join(ROOT, "static", "i18n"), exist_ok=True)
json.dump(keys, open(os.path.join(ROOT, "static", "i18n", "keys.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print(len(keys), sum(len(k) for k in keys))
