"""رسومات توضيحية SVG متحركة (بلا نصوص كي تصلح لكل اللغات). التحريك في static/css/site.css ويُعطَّل عند prefers-reduced-motion."""

DEFS = ('<defs><linearGradient id="ga" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a855f7"/><stop offset="1" stop-color="#6b21a8"/></linearGradient></defs>')


def _svg(body: str, label: str, flip=False) -> str:
    cls = "art art-flip" if flip else "art"
    return (f'<svg class="{cls}" viewBox="0 0 400 240" role="img" aria-label="{label}" focusable="false">{DEFS}'
            f'<rect x="4" y="4" width="392" height="232" rx="22" class="a-card"/>{body}</svg>')


def _node(x, y, d, cls="a-pri"):
    return f'<g transform="translate({x} {y})"><rect width="72" height="72" rx="18" class="{cls}"/><path d="{d}" class="a-ico" transform="translate(24 24) scale(1)"/></g>'


IC = {
    "user": "M12 12a4 4 0 100-8 4 4 0 000 8zM4 22v-2a5 5 0 015-5h6a5 5 0 015 5v2",
    "mail": "M2 5h20v14H2zM2 5l10 8 10-8",
    "ok": "M4 12l5 5L20 6",
    "book": "M4 4h7a3 3 0 013 3v13a2 2 0 00-2-2H4zM20 4h-6",
    "lock": "M5 11h14v10H5zM8 11V7a4 4 0 118 0v4",
}


def flow(label):
    body = ("".join(_node(x, 84, IC[i], c) for x, i, c in ((34, "user", "a-pri"), (164, "mail", "a-pri"), (294, "ok", "a-okf")))
            + '<path d="M110 120H160M240 120H290" class="a-line"/><circle r="7" cy="120" class="a-dot a-travel"/>')
    return _svg(body, label, True)


def students(label):
    rows = "".join(f'<g class="a-row a-r{i}"><circle cx="64" cy="{70 + i * 38}" r="11" class="a-okf"/><rect x="88" y="{63 + i * 38}" width="{150 - i * 14}" height="14" rx="7" class="a-in"/><rect x="300" y="{63 + i * 38}" width="62" height="14" rx="7" class="a-pri"/></g>' for i in range(4))
    return _svg('<rect x="36" y="30" width="328" height="18" rx="9" class="a-in"/>' + rows + '<g class="a-plus"><circle cx="340" cy="206" r="18" class="a-pri"/><path d="M340 198v16M332 206h16" class="a-ico-s"/></g>', label)


def code(label):
    digs = ["4719", "2086", "9352", "6140"]
    t = "".join(f'<text x="200" y="146" text-anchor="middle" class="a-big a-d{i}" direction="ltr">{d}</text>' for i, d in enumerate(digs))
    return _svg('<rect x="120" y="60" width="160" height="110" rx="20" class="a-in"/>' + t
                + '<circle cx="200" cy="198" r="14" fill="none" class="a-ring" stroke-width="5"/><circle cx="200" cy="198" r="14" fill="none" class="a-ring-p" stroke-width="5" pathLength="100"/>'
                + '<g class="a-phone"><rect x="296" y="86" width="64" height="104" rx="12" class="a-card"/><rect x="310" y="114" width="36" height="14" rx="5" class="a-in"/><circle cx="328" cy="156" r="12" class="a-okf"/></g>', label)


def quiz(label):
    opts = "".join(f'<g class="a-opt a-o{i}"><rect x="80" y="{92 + i * 36}" width="240" height="28" rx="14" class="a-in"/><circle cx="102" cy="{106 + i * 36}" r="8" class="a-ring0"/></g>' for i in range(3))
    return _svg('<rect x="80" y="40" width="240" height="38" rx="12" class="a-pri"/>' + opts
                + '<rect x="80" y="210" width="240" height="8" rx="4" class="a-in"/><rect x="80" y="210" width="240" height="8" rx="4" class="a-okf a-bar"/>', label)


def monitor(label):
    rows = ""
    for i, w in enumerate((60, 120, 200)):
        cls = ("a-okf", "a-warnf", "a-badf")[i]
        rows += f'<g><circle cx="60" cy="{80 + i * 46}" r="12" class="{cls}"/><rect x="90" y="{72 + i * 46}" width="230" height="16" rx="8" class="a-in"/><rect x="90" y="{72 + i * 46}" width="{w}" height="16" rx="8" class="{cls} a-grow a-g{i}"/></g>'
    return _svg(rows + '<path d="M40 40h320" class="a-line"/>', label)


def sync(label):
    return _svg('<g transform="translate(40 80)"><rect width="110" height="70" rx="10" class="a-in"/><rect x="-14" y="70" width="138" height="10" rx="5" class="a-pri"/></g>'
                '<g transform="translate(250 70)"><path d="M20 70a26 26 0 010-52 34 34 0 0166 6 24 24 0 01-4 46z" class="a-pri"/></g>'
                '<path d="M160 112H236" class="a-line"/><circle r="6" cy="104" class="a-dot a-travel2"/><circle r="6" cy="124" class="a-dot a-travel3"/>', label, True)


def reports(label):
    bars = "".join(f'<rect x="{60 + i * 52}" y="{190 - h}" width="34" height="{h}" rx="8" class="{c} a-up a-u{i}"/>' for i, (h, c) in enumerate(((50, "a-in"), (90, "a-pri"), (70, "a-pri"), (130, "a-okf"), (110, "a-pri"), (150, "a-okf"))))
    return _svg('<path d="M44 200H360M44 60v140" class="a-line"/>' + bars, label)


def shield(label):
    return _svg('<g class="a-pulse"><path d="M200 36l80 28v52c0 44-34 74-80 90-46-16-80-46-80-90V64z" class="a-pri"/></g><path d="M166 124l24 24 46-52" class="a-ico-s a-check"/>', label)


def materials(label):
    f = lambda x, y, c, n: f'<g class="a-float a-f{n}" transform="translate({x} {y})"><rect width="82" height="104" rx="12" class="{c}"/><rect x="14" y="20" width="54" height="8" rx="4" class="a-in"/><rect x="14" y="40" width="40" height="8" rx="4" class="a-in"/><rect x="14" y="60" width="48" height="8" rx="4" class="a-in"/></g>'
    return _svg(f(50, 70, "a-card", 0) + f(160, 50, "a-pri", 1) + f(270, 76, "a-card", 2), label)


def roles(label):
    n = lambda x, y, i, c: _node(x, y, IC[i], c)
    return _svg('<path d="M200 100L110 160M200 100L290 160" class="a-line"/>' + n(164, 40, "book", "a-pri") + n(74, 150, "user", "a-pri") + n(254, 150, "user", "a-okf")
                + '<circle r="6" class="a-dot a-pathA"/>', label)


def phone(label):
    return _svg('<g class="a-phone2"><rect x="150" y="26" width="100" height="188" rx="20" class="a-in"/><rect x="164" y="54" width="72" height="22" rx="8" class="a-pri"/><circle cx="200" cy="120" r="26" class="a-okf"/><path d="M188 120l9 9 17-20" class="a-ico-s a-check"/><rect x="170" y="164" width="60" height="12" rx="6" class="a-card"/></g>', label)


def globe(label):
    return _svg('<g class="a-spin"><circle cx="200" cy="120" r="70" class="a-in"/><ellipse cx="200" cy="120" rx="30" ry="70" fill="none" class="a-line"/><path d="M130 120h140M142 84h116M142 156h116" class="a-line"/></g><circle cx="200" cy="120" r="70" fill="none" class="a-ring"/>', label)


def lock(label):
    return _svg('<g class="a-pulse"><rect x="140" y="104" width="120" height="92" rx="16" class="a-pri"/><path d="M164 104V84a36 36 0 0172 0v20" fill="none" class="a-ico-s"/><circle cx="200" cy="150" r="10" class="a-card"/></g>', label)


def org(label):
    n = lambda x, y, c, k: f'<g class="a-float a-f{k}" transform="translate({x} {y})"><rect width="52" height="40" rx="12" class="{c}"/><rect x="12" y="15" width="28" height="9" rx="4.5" class="a-ico-f"/></g>'
    lines = "M200 82V104M200 104H110V122M200 104H290V122M110 162V178M110 178H66V190M110 178H154V190M290 162V178M290 178H246V190M290 178H334V190"
    return _svg(f'<path d="{lines}" class="a-line"/><circle r="5" class="a-dot a-pathO"/>'
                + n(174, 42, "a-pri", 0) + n(84, 122, "a-pri", 1) + n(264, 122, "a-pri", 2)
                + n(40, 190, "a-okf", 1) + n(128, 190, "a-in", 2) + n(220, 190, "a-okf", 0) + n(308, 190, "a-in", 1), label)


ART = {"org": org, "flow": flow, "students": students, "code": code, "quiz": quiz, "monitor": monitor, "sync": sync, "reports": reports,
       "shield": shield, "materials": materials, "roles": roles, "phone": phone, "globe": globe, "lock": lock}


def art(name: str, label: str) -> str:
    fn = ART.get(name)
    return fn(label) if fn else ""
