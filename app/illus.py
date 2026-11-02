"""رسوم SVG متحركة بلا نصوص (محايدة لغوياً) تعتمد على متغيرات الألوان وتحترم prefers-reduced-motion."""

W, H = 480, 300


def _svg(body, label):
    return (f'<svg class="il" viewBox="0 0 {W} {H}" role="img" aria-label="{label}" focusable="false">{body}</svg>')


def _frame(extra=""):
    return f'<rect x="12" y="12" width="456" height="276" rx="26" class="i-card"/>{extra}'


def _bars(x, y, ws, gap=22, h=10):
    return "".join(f'<rect x="{x}" y="{y + i * gap}" width="{w}" height="{h}" rx="5" class="i-bar"/>' for i, w in enumerate(ws))


def hero(label):
    return _svg(_frame() + '''
<rect x="34" y="34" width="120" height="24" rx="12" class="i-deep"/>
<rect x="34" y="76" width="190" height="150" rx="18" class="i-in"/>
<circle cx="190" cy="104" r="15" fill="none" class="i-brand-s ring" pathLength="100"/>
<text x="129" y="126" text-anchor="middle" class="i-txt" font-size="13">- - - -</text>
<g class="cyc c1"><text x="129" y="188" text-anchor="middle" class="i-txt" font-size="44" direction="ltr">4719</text></g>
<g class="cyc c2"><text x="129" y="188" text-anchor="middle" class="i-txt" font-size="44" direction="ltr">2086</text></g>
<g class="cyc c3"><text x="129" y="188" text-anchor="middle" class="i-txt" font-size="44" direction="ltr">9352</text></g>
<rect x="240" y="76" width="204" height="150" rx="18" class="i-in"/>
<g class="pop"><circle cx="264" cy="106" r="10" class="i-ok"/><rect x="284" y="99" width="100" height="14" rx="7" class="i-bar"/><rect x="398" y="99" width="30" height="14" rx="7" class="i-ok"/></g>
<g class="pop d1"><circle cx="264" cy="142" r="10" class="i-ok"/><rect x="284" y="135" width="82" height="14" rx="7" class="i-bar"/><rect x="398" y="135" width="30" height="14" rx="7" class="i-ok"/></g>
<g class="pop d2"><circle cx="264" cy="178" r="10" class="i-ok"/><rect x="284" y="171" width="112" height="14" rx="7" class="i-bar"/><rect x="398" y="171" width="30" height="14" rx="7" class="i-ok"/></g>
<g class="pop d3"><circle cx="264" cy="214" r="10" class="i-warn"/><rect x="284" y="207" width="66" height="14" rx="7" class="i-bar"/><rect x="398" y="207" width="30" height="14" rx="7" class="i-warn"/></g>
<polyline points="40,262 100,246 160,254 220,236 280,246 340,228 400,240 448,226" fill="none" class="i-brand-s"/>
''', label)


def signup(label):
    return _svg(_frame() + '''
<g class="fl"><rect x="34" y="70" width="110" height="150" rx="14" class="i-in"/><rect x="46" y="86" width="86" height="12" rx="6" class="i-bar"/><rect x="46" y="112" width="86" height="12" rx="6" class="i-bar"/><rect x="46" y="138" width="86" height="12" rx="6" class="i-bar"/><rect x="46" y="176" width="86" height="26" rx="13" class="i-deep"/></g>
<path d="M150 146 H212" class="i-line flow"/>
<g class="fl2"><rect x="214" y="106" width="76" height="56" rx="10" class="i-in"/><path d="M214 114 l38 28 l38 -28" fill="none" class="i-brand-s"/><circle cx="288" cy="108" r="9" class="i-warn pulse"/></g>
<path d="M296 146 H338" class="i-line flow"/>
<g class="pop"><rect x="342" y="70" width="104" height="150" rx="14" class="i-in"/><circle cx="394" cy="124" r="26" class="i-ok"/><path d="M382 124 l9 10 l17 -20" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/><rect x="360" y="170" width="68" height="10" rx="5" class="i-bar"/><rect x="368" y="190" width="52" height="10" rx="5" class="i-bar"/></g>
''', label)


def students(label):
    def row(y, d):
        return (f'<g class="pop {d}"><circle cx="70" cy="{y}" r="15" class="i-soft"/><circle cx="70" cy="{y - 4}" r="6" class="i-brand"/>'
                f'<path d="M58 {y + 9} q12 -12 24 0" fill="none" class="i-brand-s"/><rect x="98" y="{y - 9}" width="140" height="10" rx="5" class="i-bar"/>'
                f'<rect x="98" y="{y + 5}" width="96" height="8" rx="4" class="i-bar"/>'
                f'<rect x="316" y="{y - 12}" width="120" height="24" rx="12" class="i-in"/><rect x="326" y="{y - 4}" width="64" height="8" rx="4" class="i-ok"/></g>')
    return _svg(_frame('<rect x="34" y="30" width="110" height="22" rx="11" class="i-deep"/><rect x="300" y="30" width="146" height="22" rx="11" class="i-in"/>') + row(96, "") + row(144, "d1") + row(192, "d2") + row(240, "d3") +
                '<path d="M250 96 H306 M250 144 H306 M250 192 H306 M250 240 H306" class="i-line flow"/>', label)


def code(label):
    return _svg(_frame() + '''
<rect x="30" y="40" width="210" height="200" rx="18" class="i-in"/>
<circle cx="205" cy="76" r="16" fill="none" class="i-brand-s ring" pathLength="100"/>
<g class="cyc c1"><text x="135" y="168" text-anchor="middle" class="i-txt" font-size="48" direction="ltr">4719</text></g>
<g class="cyc c2"><text x="135" y="168" text-anchor="middle" class="i-txt" font-size="48" direction="ltr">2086</text></g>
<g class="cyc c3"><text x="135" y="168" text-anchor="middle" class="i-txt" font-size="48" direction="ltr">9352</text></g>
<rect x="60" y="202" width="150" height="10" rx="5" class="i-bar"/>
<path d="M246 140 H292" class="i-line flow"/>
<g class="fl"><rect x="300" y="46" width="130" height="200" rx="22" class="i-in"/><rect x="340" y="56" width="50" height="6" rx="3" class="i-bar"/>
<rect x="316" y="104" width="98" height="38" rx="10" class="i-card"/><text x="365" y="131" text-anchor="middle" class="i-txt" font-size="22" direction="ltr">4719</text>
<rect x="318" y="184" width="94" height="32" rx="16" class="i-deep"/><path d="M350 200 l9 8 l16 -17" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>
''', label)


def quiz(label):
    return _svg(_frame() + '''
<rect x="34" y="34" width="412" height="12" rx="6" class="i-in"/><rect x="34" y="34" width="250" height="12" rx="6" class="i-brand grow-y"/>
<rect x="34" y="64" width="270" height="200" rx="18" class="i-in"/>
<rect x="52" y="84" width="200" height="12" rx="6" class="i-bar"/><rect x="52" y="104" width="150" height="10" rx="5" class="i-bar"/>
<g class="pop"><rect x="52" y="130" width="234" height="28" rx="14" class="i-card"/><circle cx="70" cy="144" r="7" class="i-line"/></g>
<g class="pop d1"><rect x="52" y="168" width="234" height="28" rx="14" class="i-soft"/><circle cx="70" cy="182" r="7" class="i-brand"/></g>
<g class="pop d2"><rect x="52" y="206" width="234" height="28" rx="14" class="i-card"/><circle cx="70" cy="220" r="7" class="i-line"/></g>
<g class="pulse"><path d="M376 90 l56 20 v52 c0 38 -28 60 -56 74 c-28 -14 -56 -36 -56 -74 v-52 z" class="i-soft"/><path d="M350 160 l20 20 l34 -40" fill="none" class="i-ok-s"/></g>
<g class="fl2"><circle cx="338" cy="244" r="10" class="i-warn"/><rect x="354" y="238" width="80" height="12" rx="6" class="i-bar"/></g>
''', label)


def shield(label):
    return _svg(_frame() + '''
<g class="pulse"><circle cx="240" cy="150" r="104" fill="none" class="i-line"/></g>
<circle cx="240" cy="150" r="78" fill="none" class="i-line flow"/>
<path d="M240 76 l62 22 v58 c0 42 -30 66 -62 82 c-32 -16 -62 -40 -62 -82 v-58 z" class="i-deep"/>
<path d="M212 152 l20 20 l38 -44" fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
<g class="fl"><circle cx="82" cy="78" r="22" class="i-soft"/><rect x="72" y="70" width="20" height="16" rx="3" class="i-brand"/></g>
<g class="fl2"><circle cx="404" cy="86" r="22" class="i-soft"/><circle cx="404" cy="86" r="9" fill="none" class="i-brand-s"/></g>
<g class="fl2"><circle cx="86" cy="224" r="22" class="i-soft"/><path d="M76 224 h20 M86 214 v20" class="i-brand-s"/></g>
<g class="fl"><circle cx="402" cy="220" r="22" class="i-soft"/><path d="M392 222 l8 8 l14 -16" fill="none" class="i-ok-s"/></g>
''', label)


def device(label):
    return _svg(_frame() + '''
<g class="fl"><rect x="150" y="34" width="110" height="232" rx="22" class="i-in"/><rect x="192" y="46" width="26" height="6" rx="3" class="i-bar"/>
<circle cx="205" cy="130" r="30" class="i-soft"/><rect x="190" y="130" width="30" height="26" rx="5" class="i-deep"/><path d="M196 130 v-8 a9 9 0 0 1 18 0 v8" fill="none" class="i-brand-s"/>
<rect x="170" y="196" width="70" height="10" rx="5" class="i-bar"/><rect x="178" y="214" width="54" height="10" rx="5" class="i-bar"/></g>
<path d="M270 150 H328" class="i-line flow"/>
<g class="pop"><rect x="334" y="96" width="104" height="108" rx="16" class="i-in"/><circle cx="386" cy="138" r="18" class="i-soft"/><circle cx="386" cy="134" r="7" class="i-brand"/><path d="M372 156 q14 -14 28 0" fill="none" class="i-brand-s"/><rect x="354" y="172" width="64" height="9" rx="4" class="i-bar"/></g>
<g class="pulse"><circle cx="82" cy="150" r="30" class="i-soft"/><path d="M68 150 l10 10 l20 -22" fill="none" class="i-ok-s"/></g>
''', label)


def materials(label):
    return _svg(_frame() + '''
<g class="fl"><rect x="36" y="58" width="130" height="164" rx="14" class="i-in"/><path d="M36 86 h130" class="i-line"/><rect x="52" y="104" width="98" height="10" rx="5" class="i-bar"/><rect x="52" y="124" width="76" height="10" rx="5" class="i-bar"/><rect x="52" y="144" width="90" height="10" rx="5" class="i-bar"/><rect x="52" y="186" width="58" height="22" rx="11" class="i-deep"/></g>
<g class="fl2"><rect x="176" y="70" width="140" height="100" rx="14" class="i-in"/><path d="M226 98 l44 22 l-44 22 z" class="i-bad"/></g>
<g class="fl"><rect x="326" y="58" width="120" height="164" rx="14" class="i-in"/><circle cx="386" cy="118" r="26" fill="none" class="i-brand-s"/><path d="M360 118 h52 M386 92 q-18 26 0 52 M386 92 q18 26 0 52" fill="none" class="i-brand-s"/><rect x="346" y="170" width="80" height="10" rx="5" class="i-bar"/></g>
<g class="fl2"><rect x="176" y="186" width="140" height="36" rx="18" class="i-soft"/><rect x="192" y="199" width="80" height="10" rx="5" class="i-brand"/></g>
''', label)


def reports(label):
    return _svg(_frame() + '''
<rect x="34" y="30" width="110" height="22" rx="11" class="i-deep"/>
<rect x="40" y="70" width="280" height="190" rx="18" class="i-in"/>
<rect x="66" y="196" width="34" height="48" rx="6" class="i-brand grow-y"/><rect x="116" y="150" width="34" height="94" rx="6" class="i-brand grow-y d1"/><rect x="166" y="170" width="34" height="74" rx="6" class="i-ok grow-y d2"/><rect x="216" y="118" width="34" height="126" rx="6" class="i-brand grow-y d3"/><rect x="266" y="140" width="34" height="104" rx="6" class="i-warn grow-y d4"/>
<g class="fl"><rect x="338" y="70" width="108" height="86" rx="14" class="i-in"/><rect x="352" y="86" width="60" height="10" rx="5" class="i-bar"/><text x="352" y="134" class="i-txt" font-size="28" direction="ltr">92%</text></g>
<g class="fl2"><rect x="338" y="170" width="108" height="90" rx="14" class="i-in"/><path d="M352 238 l22 -30 l22 12 l36 -40" fill="none" class="i-brand-s"/></g>
''', label)


def key(label):
    return _svg(_frame() + '''
<g class="fl"><circle cx="160" cy="150" r="52" class="i-soft"/><circle cx="160" cy="150" r="22" fill="none" class="i-brand-s"/><path d="M212 150 H346 M310 150 v26 M334 150 v20" class="i-brand-s"/></g>
<g class="pop"><rect x="34" y="40" width="150" height="26" rx="13" class="i-in"/><circle cx="50" cy="53" r="6" class="i-ok"/><rect x="64" y="48" width="100" height="10" rx="5" class="i-bar"/></g>
<g class="pop d1"><rect x="300" y="230" width="150" height="26" rx="13" class="i-in"/><circle cx="316" cy="243" r="6" class="i-warn"/><rect x="330" y="238" width="100" height="10" rx="5" class="i-bar"/></g>
<g class="pulse"><circle cx="400" cy="70" r="20" class="i-soft"/><path d="M392 70 l6 6 l12 -14" fill="none" class="i-ok-s"/></g>
''', label)


def schedule(label):
    return _svg(_frame() + '''
<circle cx="150" cy="150" r="82" class="i-in"/><circle cx="150" cy="150" r="82" fill="none" class="i-brand-s ring" pathLength="100"/>
<path d="M150 150 V100" class="i-brand-s"/><path d="M150 150 L186 168" class="i-brand-s pulse"/>
<g class="pop"><rect x="270" y="70" width="170" height="38" rx="12" class="i-in"/><circle cx="292" cy="89" r="9" class="i-ok"/><rect x="310" y="84" width="110" height="10" rx="5" class="i-bar"/></g>
<g class="pop d1"><rect x="270" y="130" width="170" height="38" rx="12" class="i-in"/><circle cx="292" cy="149" r="9" class="i-ok"/><rect x="310" y="144" width="90" height="10" rx="5" class="i-bar"/></g>
<g class="pop d2"><rect x="270" y="190" width="170" height="38" rx="12" class="i-in"/><circle cx="292" cy="209" r="9" class="i-warn"/><rect x="310" y="204" width="100" height="10" rx="5" class="i-bar"/></g>
''', label)


def wrench(label):
    return _svg(_frame() + '''
<g class="fl"><circle cx="240" cy="150" r="70" class="i-soft"/><path d="M200 190 l52 -52 a24 24 0 1 1 18 18 l-52 52 a12 12 0 0 1 -18 -18 z" class="i-deep"/></g>
<g class="pulse"><circle cx="100" cy="90" r="20" class="i-warn"/><path d="M100 80 v12" stroke="#1a1000" stroke-width="5" stroke-linecap="round"/><circle cx="100" cy="99" r="2.5" fill="#1a1000"/></g>
<g class="pulse"><circle cx="390" cy="210" r="20" class="i-ok"/><path d="M381 210 l7 8 l13 -15" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>
''', label)


def question(label):
    return _svg(_frame() + '''
<g class="fl"><rect x="70" y="60" width="200" height="86" rx="20" class="i-in"/><path d="M120 146 l-10 26 l34 -26" class="i-in"/><text x="170" y="122" text-anchor="middle" class="i-txt" font-size="56">?</text></g>
<g class="fl2"><rect x="210" y="156" width="200" height="86" rx="20" class="i-soft"/><rect x="232" y="180" width="140" height="10" rx="5" class="i-brand"/><rect x="232" y="202" width="100" height="10" rx="5" class="i-brand"/></g>
<g class="pulse"><circle cx="420" cy="70" r="16" class="i-warn"/></g>
''', label)


def book(label):
    return _svg(_frame() + '''
<g class="fl"><path d="M240 80 q-70 -30 -150 0 v140 q80 -30 150 0 z" class="i-in"/><path d="M240 80 q70 -30 150 0 v140 q-80 -30 -150 0 z" class="i-soft"/><path d="M240 80 v140" class="i-line"/>
<rect x="116" y="108" width="90" height="9" rx="4" class="i-bar"/><rect x="116" y="130" width="76" height="9" rx="4" class="i-bar"/><rect x="116" y="152" width="84" height="9" rx="4" class="i-bar"/>
<rect x="274" y="108" width="90" height="9" rx="4" class="i-brand"/><rect x="274" y="130" width="76" height="9" rx="4" class="i-brand"/></g>
<g class="pulse"><circle cx="390" cy="60" r="14" class="i-warn"/></g>
''', label)


def mail(label):
    return _svg(_frame() + '''
<g class="fl"><rect x="110" y="92" width="260" height="130" rx="18" class="i-in"/><path d="M110 104 l130 70 l130 -70" fill="none" class="i-brand-s"/></g>
<g class="fly"><rect x="60" y="64" width="50" height="34" rx="8" class="i-brand"/><path d="M60 70 l25 16 l25 -16" fill="none" stroke="#fff" stroke-width="3"/></g>
<g class="pulse"><circle cx="392" cy="84" r="14" class="i-ok"/></g>
''', label)


def doc(label):
    return _svg(_frame() + '''
<g class="fl"><rect x="150" y="38" width="180" height="224" rx="16" class="i-in"/><rect x="172" y="66" width="80" height="12" rx="6" class="i-deep"/>
<rect x="172" y="96" width="136" height="9" rx="4" class="i-bar"/><rect x="172" y="118" width="120" height="9" rx="4" class="i-bar"/><rect x="172" y="140" width="136" height="9" rx="4" class="i-bar"/><rect x="172" y="162" width="100" height="9" rx="4" class="i-bar"/>
<g class="pulse"><circle cx="290" cy="224" r="20" class="i-ok"/><path d="M281 224 l7 8 l13 -15" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g></g>
''', label)


ALL = {f.__name__: f for f in (hero, signup, students, code, quiz, shield, device, materials, reports, key, schedule, wrench, question, book, mail, doc)}


def draw(name, label=""):
    f = ALL.get(name) or ALL["hero"]
    return f(label.replace('"', "&quot;"))
