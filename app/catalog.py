"""كتالوج قوالب الهياكل التعليمية العالمية. كل قالب دالة تُرجع شجرة (النوع، الاسم، [الأبناء]) تُعرض معاينتها
بخانات اختيار فينشئ المستخدم ما يحتاجه فقط. البيانات هنا بنية عامة للأنظمة الشائعة (وليست مناهج): عدّل بعد الإنشاء."""
from __future__ import annotations

AR_ORD = ["الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر", "الحادي عشر", "الثاني عشر", "الثالث عشر"]
LET = "أبجدهوزحطي"


def n(i: int) -> str:
    return AR_ORD[i - 1] if 1 <= i <= len(AR_ORD) else str(i)


def secs(count: int, letters=True):
    return [("section", ("شعبة " + LET[i]) if letters else f"شعبة {i + 1}", []) for i in range(count)]


def grades(names, count, streams=None):
    out = []
    for g in names:
        kids = [("section", s, []) for s in streams] if streams and g in streams_for(names, streams) else secs(count)
        out.append(("grade", g, kids))
    return out


def streams_for(names, streams):
    return set(names)


def _stage(name, gnames, o, split_from=None, streams=None):
    gl = []
    for gi, g in enumerate(gnames):
        kids = [("section", s, []) for s in streams] if (streams and split_from is not None and gi >= split_from) else secs(o["sections"])
        gl.append(("grade", g, kids))
    return ("stage", name, gl)


def _kg(o):
    return ("stage", "رياض الأطفال (Kindergarten)", [("grade", "المستوى التمهيدي KG1", secs(o["sections"])), ("grade", "المستوى التمهيدي KG2", secs(o["sections"]))])


# ───────── المدارس
def school(tpl: str, o: dict):
    S = []
    if o["kg"] and tpl not in ("ib", "uk", "us"):
        S.append(_kg(o))
    ar = lambda a, b, suf: [f"الصف {n(i)} {suf}" for i in range(a, b + 1)]                    # noqa: E731
    if tpl == "yemen":
        S += [_stage("التعليم الأساسي", ar(1, 9, "الأساسي"), o), _stage("المرحلة الثانوية", ar(1, 3, "الثانوي"), o, 1, ["علمي", "أدبي"] if o["split"] else None)]
    elif tpl == "p6m3s3":
        S += [_stage("المرحلة الابتدائية", ar(1, 6, "الابتدائي"), o), _stage("المرحلة المتوسطة", ar(1, 3, "المتوسط"), o), _stage("المرحلة الثانوية", ar(1, 3, "الثانوي"), o, 1, ["علمي", "أدبي"] if o["split"] else None)]
    elif tpl == "egypt":
        S += [_stage("المرحلة الابتدائية", ar(1, 6, "الابتدائي"), o), _stage("المرحلة الإعدادية", ar(1, 3, "الإعدادي"), o), _stage("المرحلة الثانوية", ar(1, 3, "الثانوي"), o, 1, ["علمي علوم", "علمي رياضة", "أدبي"] if o["split"] else None)]
    elif tpl == "us":
        S += [_stage("Elementary School — الابتدائية (K–5)", ["Kindergarten — روضة"] + [f"Grade {i} — الصف {n(i)}" for i in range(1, 6)], o),
              _stage("Middle School — المتوسطة (6–8)", [f"Grade {i} — الصف {n(i)}" for i in range(6, 9)], o),
              _stage("High School — الثانوية (9–12)", ["Grade 9 — Freshman", "Grade 10 — Sophomore", "Grade 11 — Junior", "Grade 12 — Senior"], o)]
    elif tpl == "uk":
        S += [_stage("Early Years — Reception", ["Reception — الاستقبال"], o),
              _stage("Key Stage 1 — المرحلة الأولى", ["Year 1", "Year 2"], o), _stage("Key Stage 2 — المرحلة الثانية", [f"Year {i}" for i in range(3, 7)], o),
              _stage("Key Stage 3 — المرحلة الثالثة", [f"Year {i}" for i in range(7, 10)], o), _stage("Key Stage 4 — GCSE", ["Year 10", "Year 11"], o),
              _stage("Key Stage 5 — A-Level / Sixth Form", ["Year 12", "Year 13"], o)]
    elif tpl == "ib":
        S += [_stage("PYP — البرنامج الابتدائي (KG–5)", ["KG"] + [f"Grade {i}" for i in range(1, 6)], o), _stage("MYP — البرنامج المتوسط (6–10)", [f"Grade {i}" for i in range(6, 11)], o),
              _stage("DP — دبلوم البكالوريا الدولية (11–12)", ["Grade 11 (DP1)", "Grade 12 (DP2)"], o)]
    elif tpl == "french":
        S += [_stage("École primaire — الابتدائية", ["CP", "CE1", "CE2", "CM1", "CM2"], o), _stage("Collège — المتوسطة", ["6e", "5e", "4e", "3e"], o),
              _stage("Lycée — الثانوية", ["Seconde", "Première", "Terminale"], o, 1, ["S — علمي", "ES — اقتصاد", "L — آداب"] if o["split"] else None)]
    elif tpl == "german":
        S += [_stage("Grundschule — الابتدائية (1–4)", [f"Klasse {i}" for i in range(1, 5)], o), _stage("Sekundarstufe I (5–10)", [f"Klasse {i}" for i in range(5, 11)], o),
              _stage("Sekundarstufe II — Gymnasium (11–13)", [f"Klasse {i}" for i in range(11, 14)], o)]
    elif tpl == "turkey":
        S += [_stage("İlkokul — الابتدائية (1–4)", ar(1, 4, ""), o), _stage("Ortaokul — المتوسطة (5–8)", ar(5, 8, ""), o), _stage("Lise — الثانوية (9–12)", ar(9, 12, ""), o)]
    elif tpl == "india":
        S += [_stage("Primary (1–5)", [f"Class {i}" for i in range(1, 6)], o), _stage("Middle (6–8)", [f"Class {i}" for i in range(6, 9)], o),
              _stage("Secondary (9–10)", ["Class 9", "Class 10"], o),
              _stage("Senior Secondary (11–12)", ["Class 11", "Class 12"], o, 0, ["Science", "Commerce", "Humanities"] if o["split"] else None)]
    else:
        raise KeyError(tpl)
    return S


SCHOOL_T = [("yemen", "اليمن: أساسي (1–9) + ثانوي (1–3)"), ("p6m3s3", "الخليج/العراق: ابتدائي 6 + متوسط 3 + ثانوي 3"), ("egypt", "مصر والمغرب العربي: ابتدائي 6 + إعدادي 3 + ثانوي 3"),
            ("us", "الولايات المتحدة K-12: Elementary / Middle / High"), ("uk", "بريطانيا: Key Stages 1–5 (Reception → Year 13)"), ("ib", "البكالوريا الدولية IB: PYP / MYP / DP"),
            ("french", "فرنسا (المدارس الفرنسية): École / Collège / Lycée"), ("german", "ألمانيا: Grundschule / Sekundarstufe I–II"), ("turkey", "تركيا: 4+4+4"),
            ("india", "الهند CBSE: Primary → Senior Secondary")]

# ───────── الجامعات: كلية → {قسم: [تخصصات]} + سنوات الدراسة
UNI = {
    "medicine": ("كلية الطب والعلوم الصحية", 6, {"قسم الطب البشري": ["الطب العام"], "قسم طب الأسنان": ["طب الأسنان"], "قسم الصيدلة": ["الصيدلة"], "قسم التمريض": ["التمريض"], "قسم المختبرات الطبية": ["المختبرات الطبية"]}),
    "engineering": ("كلية الهندسة", 5, {"قسم الهندسة المدنية": ["الهندسة المدنية"], "قسم الهندسة المعمارية": ["الهندسة المعمارية"], "قسم الهندسة الكهربائية": ["هندسة القوى", "هندسة الاتصالات"],
                                         "قسم الهندسة الميكانيكية": ["الهندسة الميكانيكية"], "قسم الهندسة الكيميائية": ["الهندسة الكيميائية"], "قسم هندسة البترول": ["هندسة البترول"]}),
    "computer": ("كلية الحاسوب وتقنية المعلومات", 4, {"قسم علوم الحاسوب": ["علوم الحاسوب"], "قسم نظم المعلومات": ["نظم المعلومات"], "قسم هندسة البرمجيات": ["هندسة البرمجيات"], "قسم الذكاء الاصطناعي": ["الذكاء الاصطناعي وعلم البيانات"], "قسم الأمن السيبراني": ["الأمن السيبراني"]}),
    "education": ("كلية التربية", 4, {"قسم العلوم التربوية": ["تربية عامة"], "قسم اللغات": ["اللغة العربية", "اللغة الإنجليزية"], "قسم العلوم": ["الرياضيات", "الفيزياء", "الكيمياء", "الأحياء"]}),
    "commerce": ("كلية العلوم الإدارية والتجارة", 4, {"قسم المحاسبة": ["المحاسبة"], "قسم إدارة الأعمال": ["إدارة الأعمال"], "قسم الاقتصاد": ["الاقتصاد"], "قسم التسويق": ["التسويق"], "قسم العلوم المالية والمصرفية": ["العلوم المالية والمصرفية"]}),
    "sharia": ("كلية الشريعة والقانون", 4, {"قسم الشريعة": ["الشريعة الإسلامية"], "قسم القانون": ["القانون"], "قسم أصول الدين": ["أصول الدين"]}),
    "arts": ("كلية الآداب والعلوم الإنسانية", 4, {"قسم اللغة العربية": ["اللغة العربية وآدابها"], "قسم التاريخ": ["التاريخ"], "قسم الإعلام": ["الإعلام"], "قسم علم الاجتماع": ["علم الاجتماع"], "قسم الجغرافيا": ["الجغرافيا"]}),
    "science": ("كلية العلوم", 4, {"قسم الرياضيات": ["الرياضيات"], "قسم الفيزياء": ["الفيزياء"], "قسم الكيمياء": ["الكيمياء"], "قسم الأحياء": ["الأحياء"], "قسم الجيولوجيا": ["الجيولوجيا"]}),
    "languages": ("كلية اللغات والترجمة", 4, {"قسم اللغة الإنجليزية": ["اللغة الإنجليزية وآدابها", "الترجمة"], "قسم اللغة الفرنسية": ["اللغة الفرنسية"], "قسم اللغات الشرقية": ["اللغة التركية", "اللغة الصينية"]}),
    "agriculture": ("كلية الزراعة والطب البيطري", 5, {"قسم الإنتاج النباتي": ["الإنتاج النباتي"], "قسم الإنتاج الحيواني": ["الإنتاج الحيواني"], "قسم وقاية النبات": ["وقاية النبات"], "قسم الطب البيطري": ["الطب البيطري"]}),
    "nursing": ("كلية التمريض والصحة العامة", 4, {"قسم التمريض": ["التمريض العام"], "قسم القبالة": ["القبالة"], "قسم الصحة العامة": ["الصحة العامة"], "قسم التغذية": ["التغذية العلاجية"]}),
    "fine_arts": ("كلية الفنون والتصميم", 4, {"قسم التصميم الجرافيكي": ["التصميم الجرافيكي"], "قسم التصميم الداخلي": ["التصميم الداخلي"], "قسم الفنون التشكيلية": ["الفنون التشكيلية"]}),
    "sports": ("كلية التربية الرياضية", 4, {"قسم التدريب الرياضي": ["التدريب الرياضي"], "قسم الإدارة الرياضية": ["الإدارة الرياضية"]}),
}
UNI_ALL = "uni:all"


def level_names(style: str, years: int):
    if style == "years":
        return [f"السنة {n(i)}" for i in range(1, years + 1)]
    if style == "semesters":
        return [f"الفصل {i}" for i in range(1, years * 2 + 1)]
    if style == "us":
        base = ["Freshman — السنة الأولى", "Sophomore — الثانية", "Junior — الثالثة", "Senior — الرابعة"]
        return base[:years] + [f"Year {i}" for i in range(5, years + 1)]
    return [f"المستوى {n(i)}" for i in range(1, years + 1)]


def university(key: str, o: dict, college: bool):
    keys = list(UNI) if key == "all" else [key]
    out = []
    for k in keys:
        fname, years, depts = UNI[k]
        years = o["levels"] or years
        dn = []
        for dname, specs in depts.items():
            sp = [("specialization", s, [("level", lv, []) for lv in level_names(o["level_style"], years)]) for s in specs]
            dn.append(("department", dname, sp))
        if college:
            out += dn
        else:
            out.append(("faculty", fname, dn))
    return out


# ───────── المعاهد
def institute(tpl: str, o: dict):
    cohort = o.get("cohort") or "الدفعة الحالية"
    grp = [("group", f"مجموعة {LET[i]}", []) for i in range(o["sections"])]
    if tpl == "inst_tech":
        progs = ["تقنية المعلومات والحاسوب", "المحاسبة والإدارة", "الهندسة والتقنية", "اللغات", "الصحة والتمريض", "التسويق والمبيعات"]
        return [("program", p, [("cohort", cohort, list(grp))]) for p in progs]
    if tpl == "inst_lang":
        langs = ["اللغة الإنجليزية", "اللغة الفرنسية", "اللغة الألمانية", "اللغة التركية", "اللغة الإسبانية", "اللغة الصينية"]
        return [("program", lg, [("cohort", f"{c} — مستوى CEFR", list(grp)) for c in ("A1", "A2", "B1", "B2", "C1", "C2")]) for lg in langs]
    if tpl == "inst_voc":
        progs = ["الكهرباء", "ميكانيكا السيارات", "التبريد والتكييف", "اللحام والتشكيل", "النجارة", "الحاسوب والصيانة", "الخياطة والتفصيل", "التجميل", "الطاقة الشمسية"]
        return [("program", p, [("cohort", cohort, list(grp))]) for p in progs]
    raise KeyError(tpl)


INSTITUTE_T = [("inst_tech", "معهد تقني: برامج شائعة + دفعة"), ("inst_lang", "معهد لغات: لغات × مستويات CEFR (A1–C2)"), ("inst_voc", "معهد مهني: حِرف وتخصصات مهنية")]


# ───────── التحفيظ
def quran(tpl: str, o: dict):
    if tpl == "quran":
        return [("track", t, []) for t in ("مسار الحفظ", "مسار المراجعة", "مسار التلقين والتجويد")]
    if tpl == "quran_halaqat":
        hs = ["حلقة المبتدئين", "حلقة المتوسطين", "حلقة المتقدمين"]
        return [("track", t, [("halaqa", h, []) for h in hs]) for t in ("مسار الحفظ", "مسار المراجعة", "مسار التلقين والتجويد")]
    if tpl == "quran_juz":
        return [("track", "مسار الحفظ", [("halaqa", f"حلقة {n(i)} جزء", []) for i in range(1, 11)]), ("track", "مسار المراجعة", [("halaqa", "مراجعة الأجزاء الخمسة", []), ("halaqa", "مراجعة العشرة", []), ("halaqa", "مراجعة القرآن كاملاً", [])])]
    raise KeyError(tpl)


QURAN_T = [("quran", "مسارات: حفظ / مراجعة / تلقين"), ("quran_halaqat", "مسارات + حلقات حسب المستوى"), ("quran_juz", "مسار الحفظ بالأجزاء + مراجعة")]

DEFAULTS = {"sections": 0, "split": False, "kg": False, "levels": 0, "level_style": "levels", "cohort": ""}


def list_templates(itype: str):
    if itype == "school":
        return [{"id": k, "label": v, "group": "school"} for k, v in SCHOOL_T]
    if itype in ("university", "college"):
        return [{"id": UNI_ALL, "label": "كل الكليات الشائعة" if itype == "university" else "كل الأقسام الشائعة", "group": "uni"}] + [{"id": "uni:" + k, "label": v[0], "group": "uni"} for k, v in UNI.items()]
    if itype == "institute":
        return [{"id": k, "label": v, "group": "institute"} for k, v in INSTITUTE_T]
    if itype == "quran":
        return [{"id": k, "label": v, "group": "quran"} for k, v in QURAN_T]
    return []


def build(itype: str, tpl: str, o: dict):
    """يرجع الشجرة الكاملة للقالب. KeyError إن لم يناسب النوع."""
    o = {**DEFAULTS, **o}
    if itype == "school":
        if o["sections"] == 0:
            o["sections"] = 0
        return school(tpl, o)
    if itype in ("university", "college") and tpl.startswith("uni:"):
        key = tpl[4:]
        if key != "all" and key not in UNI:
            raise KeyError(tpl)
        return university(key, o, itype == "college")
    if itype == "institute":
        return institute(tpl, o)
    if itype == "quran":
        return quran(tpl, o)
    raise KeyError(tpl)


def flatten(tree, prefix=""):
    """(kind,name,children) → [{k,p,kind,name}] بمفاتيح مسارية ثابتة."""
    out = []
    for i, (kind, name, kids) in enumerate(tree):
        k = f"{prefix}{i}"
        out.append({"k": k, "p": prefix[:-1] if prefix else None, "kind": kind, "name": name})
        out += flatten(kids, k + ".")
    return out
