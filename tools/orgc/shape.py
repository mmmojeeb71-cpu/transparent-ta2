"""هيكل صفحات دليل المؤسسات المشترك بين اللغات (المعرّفات والأيقونات والروابط)؛ النصوص في ملفات اللغات."""
SHAPE = {
    "institution-overview": {"icon": "users", "art": "org", "related": ["institution-setup", "institution-teaching", "institution-admissions-data"], "ids": ["what", "structure", "isolation"]},
    "institution-setup": {"icon": "key", "art": "", "related": ["institution-overview", "institution-teaching", "institution-admissions-data"], "ids": ["register", "structure", "staff", "brand"]},
    "institution-teaching": {"icon": "check", "art": "code", "related": ["institution-setup", "institution-admissions-data", "student-first-login"], "ids": ["roster", "attendance", "exams", "student", "quran"]},
    "institution-admissions-data": {"icon": "shield", "art": "", "related": ["institution-overview", "institution-setup", "institution-teaching"], "ids": ["admissions", "chat", "backup", "billing"]},
}
