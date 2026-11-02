"""اللغات المدعومة. لإضافة لغة: أضف سطراً هنا + ملف app/content/{code}.json + static/i18n/{code}.json (بنفس مفاتيح العربية)."""
LANGS = {
    "ar": {"name": "العربية", "dir": "rtl", "locale": "ar_AR"},
    "en": {"name": "English", "dir": "ltr", "locale": "en_US"},
    "fr": {"name": "Français", "dir": "ltr", "locale": "fr_FR"},
    "es": {"name": "Español", "dir": "ltr", "locale": "es_ES"},
    "tr": {"name": "Türkçe", "dir": "ltr", "locale": "tr_TR"},
    "ru": {"name": "Русский", "dir": "ltr", "locale": "ru_RU"},
    "zh": {"name": "简体中文", "dir": "ltr", "locale": "zh_CN"},
    "ur": {"name": "اردو", "dir": "rtl", "locale": "ur_PK"},
}
DEFAULT = "ar"
