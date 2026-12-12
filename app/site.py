"""المركز التعليمي والصفحات العامة: صفحات HTML تُولَّد على الخادم (مناسبة لمحركات البحث وشبكات الإعلانات) بثمانٍ لغات.
المحتوى في app/content/{lang}.json؛ الرسومات في site_art.py."""
import html as H
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import config as C
from .core import client, enqueue, get_db, mail_html, rate
from .langs import DEFAULT, LANGS

SHOTS = {"lms": (1600, 1000), "att": (1600, 1000), "dash": (1600, 1000), "monitor": (1600, 1000), "quiz": (1600, 1000), "students": (1600, 1000),
         "m-exam": (780, 1688), "m-ins": (780, 1688), "m-lab": (780, 1688), "m-org": (780, 1688),
         "org-ad": (1400, 877), "org-att": (1400, 877), "org-bk": (1400, 877), "org-ch": (1400, 877), "org-college-un": (1400, 877), "org-ex": (1400, 877),
         "org-gr": (1400, 877), "org-inst-un": (1400, 877), "org-ov": (1400, 877), "org-quran-un": (1400, 877), "org-school-un": (1400, 877),
         "org-uni-un": (1400, 877), "org-us": (1400, 877)}
# مفتاح الرسم في المحتوى ← لقطة حقيقية من الواجهة (بيانات توضيحية). لا رسومات مجردة.
ART_SHOT = {"roles": "dash", "flow": "dash", "students": "students", "code": "att", "quiz": "quiz", "monitor": "monitor", "sync": "dash", "reports": "dash",
            "shield": "monitor", "materials": "dash", "phone": "m-lab", "globe": "dash", "lock": "monitor", "org": "org-uni-un"}
SLUG_SHOT = {"how-it-works": "dash", "quick-start": "students", "doctor-register": "dash", "doctor-courses": "lms", "doctor-students": "students", "doctor-attendance": "att",
             "doctor-quizzes": "quiz", "doctor-monitoring": "monitor", "doctor-materials": "lms", "doctor-reports": "dash", "ta-daily-workflow": "m-lab", "ta-batches-groups": "students",
             "anti-cheat": "monitor", "troubleshooting": "att", "glossary": "dash", "student-quiz": "m-exam", "institution-overview": "org-uni-un", "institution-setup": "org-school-un", "institution-teaching": "org-att", "institution-admissions-data": "org-ad",
             "student-first-login": "m-lab", "student-attendance": "m-lab", "student-quiz": "m-exam", "student-results": "m-ins", "student-materials": "m-lab",
             "doctor-permissions": "dash", "doctor-security": "monitor", "ta-lab-sync": "dash"}
HERO_TILES = ["dash", "org-uni-un", "att", "quiz", "org-ov", "monitor", "org-att", "students", "org-ex", "org-school-un", "org-ad", "org-ch", "org-us", "org-quran-un", "org-gr", "org-college-un"]


def shot_of(slug="", art=""):
    return SLUG_SHOT.get(slug) or ART_SHOT.get(art, "dash")


def draw(name, alt="", cap="", slug=""):
    """لقطة حقيقية من المنصة (بيانات توضيحية) داخل إطار نافذة أو هاتف."""
    n = shot_of(slug, name)
    w, h = SHOTS[n]
    img = f'<img src="/static/img/shots/{n}.webp" alt="{esc(alt)}" width="{w}" height="{h}" loading="lazy" decoding="async">'
    cp = f'<p class="sx-cap">{esc(cap)}</p>' if cap else ""
    if n.startswith("m-"):
        return f'<div class="sx-shot sx-phone"><figure class="hm-phone">{img}</figure>{cp}</div>'
    return f'<div class="sx-shot"><figure class="hm-dev"><div class="hm-dev-bar" aria-hidden="true"><i></i><i></i><i></i></div>{img}</figure>{cp}</div>'


def thumb(slug, art, alt=""):
    n = shot_of(slug, art)
    w, h = SHOTS[n]
    src = f"/static/img/shots/{n}.webp" if n.startswith("m-") else f"/static/img/shots/t/{n}.webp"
    return f'<span class="sx-thumb"><img src="{src}" alt="{esc(alt)}" width="{720 if not n.startswith("m-") else w}" height="{450 if not n.startswith("m-") else h}" loading="lazy" decoding="async"></span>'


def hero_field(first=4):
    return ('<div class="mx-field" aria-hidden="true"><div class="mx-plane">' + "".join(
        f'<div class="mx-tile shot"><img src="/static/img/shots/t/{n}.webp" alt="" width="720" height="450" decoding="async"{"" if i < first else chr(32) + "loading=" + chr(34) + "lazy" + chr(34)}></div>'
        for i, n in enumerate(HERO_TILES + HERO_TILES[:4])) + '</div></div><div class="mx-veil" aria-hidden="true"></div>')


def hero(lang, title, desc, kicker="", ctas="", chips=""):
    k = ('<p class="mx-pillk"><i><svg class="mx-i" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z"/></svg></i>' + esc(kicker) + '</p>') if kicker else ""
    return (f'<section class="mx-hero sm">{hero_field()}<div class="sx-wrap"><div class="mx-hero-copy">{k}<h1>{esc(title)}</h1>'
            f'<p class="hm-lead">{esc(desc)}</p>{("<div class=" + chr(34) + "hm-cta" + chr(34) + ">" + ctas + "</div>") if ctas else ""}{chips}</div></div></section>')

router = APIRouter()
DIR = Path(__file__).resolve().parent / "content"
_CACHE: dict = {}
BUILD = {"v": "0"}
PAGE_PATHS = ["/learn", "/faq", "/blog", "/about", "/contact", "/privacy", "/terms", "/disclaimer"]


def load(lang: str) -> dict:
    if lang not in _CACHE:
        try:
            _CACHE[lang] = json.loads((DIR / f"{lang}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _CACHE[lang] = {}
    return _CACHE[lang]


def pick(lang, *path, default=None):
    """قراءة مفتاح متداخل من لغة الصفحة، ثم من العربية كاحتياط."""
    for lg in (lang, DEFAULT):
        d = load(lg)
        try:
            for k in path:
                d = d[k]
            return d
        except (KeyError, TypeError, IndexError):
            continue
    return default


def url(lang: str, path: str) -> str:
    if lang == DEFAULT:
        return path
    return f"/{lang}" + ("" if path == "/" else path)


def esc(x) -> str:
    return H.escape("" if x is None else str(x), quote=True)


def md(s: str) -> str:
    """تنسيق مضمّن آمن: **غامق** و`شيفرة` و[نص](/مسار-داخلي). كل شيء يُهرَّب أولاً."""
    t = esc(s)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`(.+?)`", r'<code class="code ltr">\1</code>', t)
    t = re.sub(r"\[([^\]]+)\]\((/[^)\s]*)\)", r'<a href="\2">\1</a>', t)
    return t


def base(request: Request) -> str:
    from .core import public_base
    try:
        return public_base(request)
    except Exception:                                      # noqa: BLE001  مضيف غير صالح: لا نُدرجه في الصفحة
        return ""


LOGO = '<img class="brand-logo" src="/static/img/icon-192.png" width="40" height="40" alt="" decoding="async">'
ICONS = {
    "start": "M5 3l14 9-14 9z", "book": "M4 19.5A2.5 2.5 0 016.5 17H20V3H6.5A2.5 2.5 0 004 5.5v14zM20 17v4H6.5A2.5 2.5 0 014 18.5",
    "users": "M16 21v-2a4 4 0 00-4-4H6a4 4 0 00-4 4v2M9 11a4 4 0 100-8 4 4 0 000 8zM22 21v-2a4 4 0 00-3-3.9M16 3.1a4 4 0 010 7.8",
    "check": "M20 6L9 17l-5-5", "quiz": "M9 9a3 3 0 115 2c-1 1-2 1.5-2 3M12 18h.01M12 22a10 10 0 100-20 10 10 0 000 20z",
    "shield": "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z", "chart": "M3 3v18h18M7 15l4-4 3 3 5-6",
    "key": "M21 2l-2 2m-7.6 7.6a5 5 0 11-7 7 5 5 0 017-7zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4",
    "link": "M10 13a5 5 0 007 0l3-3a5 5 0 00-7-7l-1 1M14 11a5 5 0 00-7 0l-3 3a5 5 0 007 7l1-1",
    "user": "M20 21v-2a4 4 0 00-4-4H8a4 4 0 00-4 4v2M12 11a4 4 0 100-8 4 4 0 000 8z", "lock": "M5 11h14v10H5zM8 11V7a4 4 0 118 0v4",
    "help": "M12 22a10 10 0 100-20 10 10 0 000 20zM9.1 9a3 3 0 015.8 1c0 2-3 2-3 4M12 17h.01", "globe": "M12 22a10 10 0 100-20 10 10 0 000 20zM2 12h20M12 2a15 15 0 010 20M12 2a15 15 0 000 20",
}


def icon(name, cls="sx-ico"):
    return f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="{ICONS.get(name, ICONS["book"])}"/></svg>'


_SKIP = {"icon", "art", "cat", "date", "iso", "read", "related", "group", "id"}


def wc(x):
    """عدد كلمات المحتوى المقروء في وثيقة (مقال/دليل): يُستعمل لتجاهل الصفحات الهزيلة في محركات البحث."""
    if isinstance(x, str):
        return len(re.findall(r"\w+", x))
    if isinstance(x, list):
        return sum(wc(i) for i in x)
    if isinstance(x, dict):
        return sum(wc(v) for k, v in x.items() if k not in _SKIP)
    return 0


THIN_POST = 500            # مقال مدوّنة أقل من هذا = لا يُفهرَس ولا يدخل خريطة الموقع (محتوى هزيل)


# ───────────── هيكل الصفحة
def shell(request, lang, path, title, desc, body, *, kind="website", ld=None, sidebar="", noindex=False, extra_head="", hero=""):
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    meta = LANGS[lang]
    b = base(request)
    alts = "".join(f'<link rel="alternate" hreflang="{c}" href="{esc(b + url(c, path))}">' for c in LANGS)
    alts += f'<link rel="alternate" hreflang="x-default" href="{esc(b + url(DEFAULT, path))}">'
    canon = esc(b + url(lang, path))
    nav = [("/learn", "nav_learn"), ("/faq", "nav_faq"), ("/blog", "nav_blog"), ("/about", "nav_about")]
    CUR = ' aria-current="page"'
    CURT = ' aria-current="true"'
    navh = "".join(f'<a href="{url(lang, p)}"{CUR if path.startswith(p) else ""}>{ui(k)}</a>' for p, k in nav)
    langs = "".join(f'<a href="{esc(url(c, path))}" hreflang="{c}" lang="{c}" data-lang="{c}"{CURT if c == lang else ""}>{esc(m["name"])}</a>' for c, m in LANGS.items())
    home = "/welcome" if lang == DEFAULT else f"/{lang}"
    jsonld = ""
    if ld:
        jsonld = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    footer_cols = ""
    for h, items in (("f_platform", [(home, "nav_home"), ("/login", "login"), (home + "?reg=1", "register")]),
                     ("f_resources", [(url(lang, "/learn"), "nav_learn"), (url(lang, "/faq"), "nav_faq"), (url(lang, "/blog"), "nav_blog")]),
                     ("f_company", [(url(lang, "/about"), "nav_about"), (url(lang, "/contact"), "nav_contact")]),
                     ("f_legal", [(url(lang, "/privacy"), "nav_privacy"), (url(lang, "/terms"), "nav_terms"), (url(lang, "/disclaimer"), "nav_disclaimer")])):
        footer_cols += f'<div><h2>{ui(h)}</h2><ul>' + "".join(f'<li><a href="{esc(u)}">{ui(k)}</a></li>' for u, k in items) + "</ul></div>"
    return f"""<!doctype html>
<html lang="{lang}" dir="{meta['dir']}" data-ok="{ui('c_ok')}">
<head>
<meta charset="utf-8"><meta name="google-site-verification" content="yX1LyBJ7MZrctZ3oadpppJDm0MBTqAA5E3A2qfpMPG4" /><link rel="icon" href="/favicon.ico" sizes="any"><link rel="icon" type="image/png" sizes="48x48" href="/static/img/favicon-48.png"><link rel="icon" type="image/png" sizes="192x192" href="/static/img/icon-192.png"><link rel="apple-touch-icon" href="/static/img/apple-touch-icon.png"><meta name="theme-color" content="#6B21A8"><link rel="manifest" href="/manifest.webmanifest"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Transparent TA"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="dark light">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{'<meta name="robots" content="noindex">' if noindex else '<meta name="robots" content="index,follow,max-image-preview:large">'}
<link rel="canonical" href="{canon}">{alts}
<meta property="og:type" content="{kind}"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{canon}"><meta property="og:site_name" content="Transparent TA"><meta property="og:locale" content="{meta['locale']}">
<meta name="twitter:card" content="summary_large_image"><meta property="og:image" content="{b}/static/img/og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:image" content="{b}/static/img/og.png"><script type="application/ld+json">{{"@context":"https://schema.org","@type":"Organization","name":"Transparent TA","url":"{b}/","logo":"{b}/static/img/logo.png"}}</script>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&display=swap" media="print" onload="this.media='all'">
<script src="/static/js/theme.js?v={BUILD['v']}"></script>
<link rel="stylesheet" href="/static/css/mujeeb.css?v={BUILD['v']}"><link rel="stylesheet" href="/static/css/site.css?v={BUILD['v']}"><link rel="stylesheet" href="/static/css/app.css?v={BUILD['v']}"><link rel="stylesheet" href="/static/css/motion.css?v={BUILD['v']}"><link rel="stylesheet" href="/static/css/pro.css?v={BUILD['v']}"><link rel="stylesheet" href="/static/css/ui26.css?v={BUILD['v']}"><link rel="stylesheet" href="/static/css/night.css?v={BUILD['v']}"><link rel="stylesheet" href="/static/css/v10.css?v={BUILD['v']}">
{extra_head}{jsonld}
</head>
<body data-page="content">
<div class="sx-progress" aria-hidden="true"><i id="sxp"></i></div>
<a class="skip" href="#main">{ui('skip')}</a>
<header class="mx-head" id="sxhead"><div class="mx-bar">
  <a class="mx-brand" href="{home}">{LOGO}<span><b>Transparent TA</b><small>AL-MUJEEB</small></span></a>
  <nav class="mx-nav" id="sxnav" aria-label="{ui('nav_label')}">{navh}
    <span class="mx-extra"><a href="{url(lang, '/app')}" data-install>{ui('get_app')}</a><a href="/login">{ui('login')}</a><a href="/institutions">{ui('reg_inst')}</a><span class="mx-langs-m">{langs}</span></span></nav>
  <div class="mx-acts">
    <details class="sx-lang"><summary class="btn sm" aria-label="{ui('language')}"><span aria-hidden="true">🌐</span> {esc(meta['name'])}</summary><div class="sx-langs">{langs}</div></details>
    <button type="button" class="btn icon sm" id="sxTheme" aria-pressed="false" aria-label="{ui('theme')}"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true" focusable="false"><path d="M12 17a5 5 0 100-10 5 5 0 000 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4"/></svg></button>
    <a class="btn sm mx-login" href="/login">{ui('login')}</a><a class="btn sm dark reg-btn" href="{home}?reg=1">{ui('register')}</a>
    <button type="button" class="btn icon sm mx-burger" id="sxburger" aria-expanded="false" aria-controls="sxnav" aria-label="{ui('nav_label')}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true" focusable="false"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
  </div></div></header>
<main class="sx-main{' has-hero' if hero else ''}" id="main">{hero}<div class="sx-wrap">
{body}
</div></main>
<footer class="sx-foot"><div class="sx-wrap"><div class="sx-fgrid">{footer_cols}</div>
<p class="sx-copy">© {datetime.now(timezone.utc).year} Transparent TA · AL-MUJEEB. {ui('rights')}</p></div></footer>
<script src="/static/js/site.js?v={BUILD['v']}"></script><script src="/static/js/pro.js?v={BUILD['v']}" defer></script><script src="/static/js/icons.js?v={BUILD['v']}" defer></script><script src="/static/js/pwa.js?v={BUILD['v']}" defer></script>
</body></html>"""


def crumbs(lang, items):
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    home = "/welcome" if lang == DEFAULT else f"/{lang}"
    out = [f'<li><a href="{home}">{ui("nav_home")}</a></li>'] + [(f'<li><a href="{esc(u)}">{esc(t)}</a></li>' if u else f'<li aria-current="page">{esc(t)}</li>') for t, u in items]
    return '<nav aria-label="breadcrumb"><ol class="sx-crumbs">' + "".join(out) + "</ol></nav>"


def render_section(lang, s, idx, art_label):
    out = [f'<section class="sx-sec" id="{esc(s.get("id") or "s" + str(idx))}"><h2>{esc(s.get("h", ""))}</h2>']
    if s.get("art"):
        cap = pick(lang, "ui", "shot_cap", default="")
        out.append(draw(s["art"], f'{cap}: {s.get("h", "")}', cap))
    for p in s.get("p", []):
        out.append(f"<p>{md(p)}</p>")
    if s.get("steps"):
        out.append('<ol class="sx-steps">' + "".join(f'<li><div><b>{md(st.get("t", ""))}</b><span>{md(st.get("d", ""))}</span></div></li>' for st in s["steps"]) + "</ol>")
    if s.get("list"):
        out.append('<ul class="sx-list">' + "".join(f"<li>{md(i)}</li>" for i in s["list"]) + "</ul>")
    if s.get("table"):
        t = s["table"]
        out.append('<div class="sx-tw"><table class="sx-table"><thead><tr>' + "".join(f"<th scope='col'>{esc(h)}</th>" for h in t["head"]) + "</tr></thead><tbody>"
                   + "".join("<tr>" + "".join(f"<td>{md(c)}</td>" for c in r) + "</tr>" for r in t["rows"]) + "</tbody></table></div>")
    for key, cls in (("tip", "sx-note"), ("warn", "sx-note warn")):
        if s.get(key):
            out.append(f'<div class="{cls}" role="note"><b>{esc(pick(lang, "ui", key))}:</b>{md(s[key])}</div>')
    out.append("</section>")
    return "".join(out)


def article_body(request, lang, path, doc, group_label="", extra_after=""):
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    secs = doc.get("sections", [])
    toc = "".join(f'<li><a href="#{esc(s.get("id") or "s" + str(i))}">{esc(s.get("h", ""))}</a></li>' for i, s in enumerate(secs))
    parts = []
    for i, s in enumerate(secs):
        parts.append(render_section(lang, dict(s, art="") if s.get("art") == doc.get("art") else s, i, ""))
    meta = ""
    if doc.get("read"):
        meta += f'<span class="badge">{esc(doc["read"])}</span>'
    if group_label:
        meta += f'<span class="badge">{esc(group_label)}</span>'
    if doc.get("date"):
        meta += f'<span class="badge">{esc(doc["date"])}</span>'
    cap = pick(lang, "ui", "shot_cap", default="")
    slug = path.rstrip("/").rsplit("/", 1)[-1]
    hero_art = draw(doc.get("art", ""), f'{cap}: {doc.get("title", "")}', cap, slug) if (doc.get("art") or slug in SLUG_SHOT) else ""
    cta = (f'<div class="sx-cta"><h2>{ui("cta_h")}</h2><p>{ui("cta_p")}</p><div class="row center">'
           f'<a class="btn pri lg" href="{"/welcome" if lang == DEFAULT else "/" + lang}?reg=1">{ui("register")}</a><a class="btn lg" href="/login">{ui("login")}</a></div></div>')
    return (f'<header class="sx-hero"><div><h1>{esc(doc.get("title", ""))}</h1><p>{esc(doc.get("desc", ""))}</p><div class="sx-meta">{meta}</div></div>{hero_art}</header>'
            f'<div class="sx-layout"><aside class="sx-side"><nav class="sx-toc" aria-label="{ui("toc")}"><h2>{ui("toc")}</h2><ol>{toc}</ol></nav></aside>'
            f'<article class="sx-art"><details class="sx-toc sx-toc-m"><summary>{ui("toc")}</summary><ol>{toc}</ol></details>{"".join(parts)}{extra_after}</article></div>{cta}')


def related(lang, slug, doc):
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    pages = pick(lang, "pages", default={}) or {}
    rel = [r for r in doc.get("related", []) if r in pages]
    if not rel:
        return ""
    cards = "".join(f'<a class="sx-card" href="{esc(url(lang, "/learn/" + r))}">{icon(pages[r].get("icon"))}<h3>{esc(pages[r]["title"])}</h3><p>{esc(pages[r]["desc"])}</p></a>' for r in rel[:3])
    return f'<h2 class="sx-group">{ui("related")}</h2><div class="sx-grid">{cards}</div>'


def prev_next(lang, slug):
    order = list((pick(lang, "pages", default={}) or {}).keys())
    pages = pick(lang, "pages", default={})
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    if slug not in order:
        return ""
    i = order.index(slug)
    out = ""
    if i > 0:
        out += f'<a class="sx-card" href="{esc(url(lang, "/learn/" + order[i - 1]))}"><small>{ui("prev")}</small><h3>{esc(pages[order[i - 1]]["title"])}</h3></a>'
    if i < len(order) - 1:
        out += f'<a class="sx-card" href="{esc(url(lang, "/learn/" + order[i + 1]))}"><small>{ui("next")}</small><h3>{esc(pages[order[i + 1]]["title"])}</h3></a>'
    return f'<div class="sx-pn">{out}</div>'


# ───────────── الصفحات
def p_learn_index(request, lang):
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    pages = pick(lang, "pages", default={}) or {}
    groups = pick(lang, "groups", default={}) or {}
    home = "/welcome" if lang == DEFAULT else f"/{lang}"
    shown = [(g, label) for g, label in groups.items() if any(d.get("group") == g for d in pages.values())]
    chips = '<nav class="sx-chips" aria-label="' + ui("nav_learn") + '">' + "".join(f'<a href="#g-{esc(g)}">{esc(label)}</a>' for g, label in shown) + "</nav>"
    ctas = f'<a class="btn pri lg" href="{home}?reg=1">{ui("register")}</a><a class="btn lg" href="/institutions">{ui("reg_inst")}</a>'
    hr = hero(lang, pick(lang, "ui", "learn_h"), pick(lang, "ui", "learn_p"), pick(lang, "ui", "nav_learn"), ctas, chips)
    body = [f'<div class="pr-search"><input id="prSearch" type="search" placeholder="{ui("search_ph")}" aria-label="{ui("search_ph")}"></div><p class="pr-empty" id="prEmpty" hidden>{ui("search_none")}</p>']
    n = 0
    for g, label in shown:
        items = [(s, d) for s, d in pages.items() if d.get("group") == g]
        body.append(f'<h2 class="sx-group" id="g-{esc(g)}">{esc(label)}</h2><div class="sx-grid">'
                    + "".join(f'<a class="sx-card" href="{esc(url(lang, "/learn/" + s))}">{thumb(s, d.get("art"))}{icon(d.get("icon"))}<h3>{esc(d["title"])}</h3><p>{esc(d["desc"])}</p><small class="muted">{esc(d.get("read", ""))}</small></a>' for s, d in items) + "</div>")
        n += 1
    body.append(f'<div class="sx-cta"><h2>{ui("cta_h")}</h2><p>{ui("cta_p")}</p><div class="row center"><a class="btn pri lg" href="{home}?reg=1">{ui("register")}</a><a class="btn lg" href="/institutions">{ui("reg_inst")}</a></div></div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": pick(lang, "ui", "learn_h"), "inLanguage": lang}
    return shell(request, lang, "/learn", f'{pick(lang, "ui", "learn_h")} | Transparent TA', pick(lang, "ui", "learn_p"), "".join(body), ld=ld, hero=hr)


def p_guide(request, lang, slug):
    pages = pick(lang, "pages", default={}) or {}
    doc = pages.get(slug)
    if not doc:
        raise HTTPException(404)
    groups = pick(lang, "groups", default={}) or {}
    body = (crumbs(lang, [(pick(lang, "ui", "nav_learn"), url(lang, "/learn")), (doc["title"], None)])
            + article_body(request, lang, f"/learn/{slug}", doc, groups.get(doc.get("group"), ""), related(lang, slug, doc) + prev_next(lang, slug)))
    b = base(request)
    ld = {"@context": "https://schema.org", "@type": "TechArticle", "headline": doc["title"], "description": doc["desc"], "inLanguage": lang,
          "mainEntityOfPage": b + url(lang, f"/learn/{slug}"), "publisher": {"@type": "Organization", "name": "Transparent TA"}}
    return shell(request, lang, f"/learn/{slug}", f'{doc["title"]} | Transparent TA', doc["desc"], body, kind="article", ld=ld)


def p_faq(request, lang):
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    faq = pick(lang, "faq", default=[]) or []
    groups, order = {}, []
    for f in faq:
        g = f.get("g", "")
        if g not in groups:
            groups[g] = []
            order.append(g)
        groups[g].append(f)
    hr = hero(lang, pick(lang, "ui", "faq_h"), pick(lang, "ui", "faq_p"), pick(lang, "ui", "nav_faq"))
    out = ['<div class="sx-art">']
    for g in order:
        out.append(f'<h2 class="sx-group">{esc(g)}</h2>' + "".join(f'<details class="sx-q"><summary>{esc(f["q"])}</summary><p>{md(f["a"])}</p></details>' for f in groups[g]))
    out.append("</div>")
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": lang,
          "mainEntity": [{"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"[*`]|\]\([^)]*\)|\[", "", f["a"])}} for f in faq]}
    return shell(request, lang, "/faq", f'{pick(lang, "ui", "faq_h")} | Transparent TA', pick(lang, "ui", "faq_p"), "".join(out), ld=ld, hero=hr)


def p_blog_index(request, lang):
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    blog = pick(lang, "blog", default={}) or {}
    cards = "".join(f'<a class="sx-card" href="{esc(url(lang, "/blog/" + s))}">{icon(d.get("icon", "book"))}<small class="sx-date">{esc(d.get("date", ""))} · {esc(d.get("cat", ""))}</small><h3>{esc(d["title"])}</h3><p>{esc(d["desc"])}</p></a>' for s, d in blog.items())
    hr = hero(lang, pick(lang, "ui", "blog_h"), pick(lang, "ui", "blog_p"), pick(lang, "ui", "nav_blog"))
    body = f'<div class="sx-grid">{cards}</div>'
    return shell(request, lang, "/blog", f'{pick(lang, "ui", "blog_h")} | Transparent TA', pick(lang, "ui", "blog_p"), body, hero=hr)


def p_blog_post(request, lang, slug):
    blog = pick(lang, "blog", default={}) or {}
    doc = blog.get(slug)
    if not doc:
        raise HTTPException(404)
    keys = list(blog.keys())
    i = keys.index(slug)
    more = "".join(f'<a class="sx-card" href="{esc(url(lang, "/blog/" + k))}"><h3>{esc(blog[k]["title"])}</h3><p>{esc(blog[k]["desc"])}</p></a>' for k in keys if k != slug)
    ui = lambda k: esc(pick(lang, "ui", k, default=k))
    body = (crumbs(lang, [(pick(lang, "ui", "nav_blog"), url(lang, "/blog")), (doc["title"], None)])
            + article_body(request, lang, f"/blog/{slug}", doc, doc.get("cat", ""), f'<h2 class="sx-group">{ui("more_posts")}</h2><div class="sx-grid">{more}</div>'))
    ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": doc["title"], "description": doc["desc"], "inLanguage": lang,
          "datePublished": doc.get("iso", "2026-10-01"), "dateModified": doc.get("iso", "2026-10-01"), "wordCount": wc(doc), "mainEntityOfPage": {"@type": "WebPage", "@id": base(request) + url(lang, "/blog/" + slug)}, "publisher": {"@type": "Organization", "name": "Transparent TA"}, "author": {"@type": "Organization", "name": "Transparent TA"}}
    return shell(request, lang, f"/blog/{slug}", f'{doc["title"]} | Transparent TA', doc["desc"], body, kind="article", ld=ld, noindex=wc(doc) < THIN_POST)


def p_legal(request, lang, kind):
    doc = pick(lang, "legal", kind)
    if not doc:
        raise HTTPException(404)
    body = crumbs(lang, [(doc["title"], None)]) + article_body(request, lang, "/" + kind, doc)
    if kind == "contact":
        ui = lambda k: esc(pick(lang, "ui", k, default=k))
        form = (f'<form class="sx-form" id="cf" novalidate><label for="cn">{ui("c_name")}</label><input id="cn" maxlength="120" autocomplete="name" required>'
                f'<label for="ce">{ui("c_email")}</label><input id="ce" type="email" maxlength="190" autocomplete="email" dir="ltr" required>'
                f'<label for="cm">{ui("c_msg")}</label><textarea id="cm" maxlength="3000" rows="6" required></textarea>'
                f'<input class="hp" id="cw" tabindex="-1" autocomplete="off" aria-hidden="true"><button class="btn pri" type="submit">{ui("c_send")}</button>'
                f'<p id="cs" role="status" class="muted"></p></form>')
        body = body.replace("</article>", form + "</article>", 1)
    return shell(request, lang, "/" + kind, f'{doc["title"]} | Transparent TA', doc.get("desc", ""), body, kind="article")


ROUTES = {"/learn": p_learn_index, "/faq": p_faq, "/blog": p_blog_index}


def dispatch(request: Request, lang: str, path: str) -> HTMLResponse:
    path = "/" + path.strip("/")
    page = None
    if path in ROUTES:
        page = ROUTES[path](request, lang)
    elif path in ("/about", "/contact", "/privacy", "/terms", "/disclaimer"):
        page = p_legal(request, lang, path[1:])
    elif path.startswith("/learn/") and path.count("/") == 2:
        page = p_guide(request, lang, path.split("/")[2])
    elif path.startswith("/blog/") and path.count("/") == 2:
        page = p_blog_post(request, lang, path.split("/")[2])
    if page is None:
        raise HTTPException(404)
    return HTMLResponse(page, headers={"Cache-Control": "public, max-age=300"})


def _mk(path):
    def view(request: Request):
        return dispatch(request, DEFAULT, path)
    return view


for _p in PAGE_PATHS:
    router.add_api_route(_p, _mk(_p), methods=["GET"], include_in_schema=False)
def _guide_view(request: Request, slug: str):
    return dispatch(request, DEFAULT, f"/learn/{slug}")


def _post_view(request: Request, slug: str):
    return dispatch(request, DEFAULT, f"/blog/{slug}")


router.add_api_route("/learn/{slug}", _guide_view, methods=["GET"], include_in_schema=False)
router.add_api_route("/blog/{slug}", _post_view, methods=["GET"], include_in_schema=False)


@router.get("/{lang}", include_in_schema=False)
def lang_home(request: Request, lang: str):
    """الصفحة الترحيبية بلغة محددة (اللغة تُقرأ من المسار في i18n.js)."""
    if lang not in LANGS or lang == DEFAULT:
        raise HTTPException(404)
    page = (Path(__file__).resolve().parent.parent / "static" / "landing.html").read_text(encoding="utf-8").replace("__V__", BUILD["v"]).replace("__ORIGIN__", base(request))
    return HTMLResponse(page, headers={"Cache-Control": "no-cache"})


@router.get("/{lang}/{path:path}", include_in_schema=False)
def prefixed(request: Request, lang: str, path: str):
    if lang not in LANGS or lang == DEFAULT:
        raise HTTPException(404)
    return dispatch(request, lang, path)


def all_urls():
    urls = list(PAGE_PATHS)
    urls += [f"/learn/{s}" for s in (load(DEFAULT).get("pages") or {})] + [f"/blog/{s}" for s in (load(DEFAULT).get("blog") or {})]
    return urls


def _indexable(lg, p):
    """هل تُدرَج الصفحة في الخريطة بهذه اللغة؟ مقالات المدوّنة الهزيلة تُستبعد."""
    if p.startswith("/blog/"):
        d = (load(lg).get("blog") or {}).get(p[6:])
        return bool(d) and wc(d) >= THIN_POST
    if p.startswith("/learn/"):
        return bool((load(lg).get("pages") or {}).get(p[7:]))
    return True


def _lastmod(p):
    if p.startswith("/blog/"):
        d = (load(DEFAULT).get("blog") or {}).get(p[6:]) or {}
        return d.get("iso") or C.CONTENT_DATE
    return C.CONTENT_DATE


@router.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request):
    b = base(request)
    rows = []
    for p in ["/"] + all_urls():
        langs = [lg for lg in LANGS if p == "/" or _indexable(lg, p)]
        for lg in langs:
            loc = b + (("/welcome" if lg == DEFAULT else f"/{lg}") if p == "/" else url(lg, p))
            alts = "".join(f'<xhtml:link rel="alternate" hreflang="{c}" href="{esc(b + (("/welcome" if c == DEFAULT else "/" + c) if p == "/" else url(c, p)))}"/>' for c in langs)
            rows.append(f"<url><loc>{esc(loc)}</loc><lastmod>{_lastmod(p)}</lastmod>{alts}</url>")
    xml = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">' + "".join(rows) + "</urlset>"
    return Response(xml, media_type="application/xml")


class ContactIn(BaseModel):
    name: str
    email: str
    message: str
    website: str = ""


@router.post("/api/contact")
def contact(b: ContactIn, request: Request, db: Session = Depends(get_db)):
    ip, _ = client(request)
    rate(f"contact:{ip}", 3, 3600, "too many")
    if b.website:
        return {"ok": True}
    name, email, msg = b.name.strip()[:120], b.email.strip()[:190], b.message.strip()[:3000]
    if len(name) < 2 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) or len(msg) < 10:
        raise HTTPException(422, "تحقق من الاسم والبريد والرسالة")
    to = C.SUPER_EMAIL or C.ADMIN_EMAIL
    if to:
        enqueue(db, to, f"رسالة من صفحة التواصل: {name}", mail_html("رسالة جديدة من الموقع", [("الاسم", name), ("البريد", email, True), ("الرسالة", msg)], level="verify"))
    return {"ok": True}
