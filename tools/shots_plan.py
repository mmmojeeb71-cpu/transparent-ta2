def nav(tab):
    return lambda pg: (pg.click(f'[data-a="nav"][data-id="{tab}"]'), pg.wait_for_timeout(1500))
def nav_then(tab, fn):
    def f(pg):
        pg.click(f'[data-a="nav"][data-id="{tab}"]'); pg.wait_for_timeout(1500); fn(pg)
    return f
def clean(pg):
    pg.add_style_tag(content=".lang-float,.back-btn{display:none!important}")
    pg.wait_for_timeout(200)
def after(fn=None):
    def f(pg):
        clean(pg)
        if fn: fn(pg)
        clean(pg)
    return f
D = dict(w=1760, h=1100)
if mode in ("all", "app"):
    shot("dash", "/admin", prep=after(), **D)
    shot("students", "/admin", prep=after(nav("students")), **D)
    shot("att", "/admin", prep=after(nav("att")), **D)
    shot("quiz", "/admin", prep=after(nav("quiz")), **D)
    shot("monitor", "/admin", prep=after(nav_then("quiz", lambda pg: (pg.click('[data-a="qmon"]'), pg.wait_for_timeout(1500)))), **D)
if mode in ("all", "phone"):
    shot("m-lab", "/student", role="student", w=390, h=844, mobile=True, prep=after())
    def exam(pg):
        pg.click('#qbtn'); pg.wait_for_timeout(600); pg.click('dialog [data-r="1"]'); pg.wait_for_timeout(1500)
    shot("m-exam", "/student", role="student", w=390, h=844, mobile=True, prep=after(exam))
def scrolled(pg):
    h = pg.evaluate("document.body.scrollHeight")
    for y in range(0, h, 500):
        pg.evaluate(f"window.scrollTo(0,{y})"); pg.wait_for_timeout(120)
    pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(600)
if mode in ("all", "pages"):
    shot("landing", "/welcome", w=1440, h=900, full=True, scale=1, prep=scrolled)
    shot("landing-m", "/welcome", w=390, h=844, full=True, scale=1, mobile=True, prep=scrolled)
    shot("login", "/login", w=1440, h=900, scale=1)

if mode in ("all", "org"):
    shot("org-ov", "/org", role="org", prep=after(), **D)
    shot("org-un", "/org", role="org", prep=after(nav("un")), **D)
    shot("org-us", "/org", role="org", prep=after(nav("us")), **D)
    shot("org-m", "/org", role="org", w=390, h=844, mobile=True, prep=after())
