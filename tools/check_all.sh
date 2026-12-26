#!/usr/bin/env bash
# فحص شامل قبل أي نشر:  bash tools/check_all.sh
set -e
cd "$(dirname "$0")/.."
echo "[1/5] صياغة بايثون";  for f in app/*.py app/routers/*.py tools/*.py; do python3 -m py_compile "$f"; done
echo "[2/5] أسماء بايثون غير المعرّفة واستيرادات/سمات الوحدات"; python3 tools/check_names.py "$PWD"
echo "[3/5] صياغة JS";      for j in static/js/*.js; do node --check "$j"; done
echo "[4/5] معرّفات JS غير المعرّفة"; node --expose-internals tools/lint_js.js "$PWD"
echo "[5/5] اختبارات العزل والفوترة والنسخ (تتطلب الحزم: pip install -r requirements.txt)"
python3 tools/test_instcheck.py && python3 tools/test_filetype.py && python3 tools/test_freechat.py && python3 tools/test_push.py && python3 tools/test_llm.py && python3 tools/test_social.py
python3 tools/test_llm_fallback.py && python3 tools/test_activity.py && python3 tools/test_username.py || exit 1
  python3 tools/test_bulk.py && python3 tools/test_reorder.py && python3 tools/test_assistant.py && node tools/test_icons.js && python3 tools/test_chatfiles.py && python3 tools/test_storage.py && python3 tools/test_syncplan.py && python3 tools/test_syncsim.py && python3 tools/test_isolation.py && python3 tools/test_billing.py && python3 tools/test_backup.py && python3 tools/test_school.py && python3 tools/test_sync.py
echo "كل الفحوص نجحت"
python3 tools/check_shadow.py
python3 tools/test_accounts.py
python3 tools/test_banner_rules.py
python3 tools/test_restore_rules.py
python3 tools/test_banners_ui.py
python3 tools/test_restore_ui.py
python3 tools/test_appdl_ui.py
python3 tools/test_ai_models.py
python3 tools/test_ai_models_ui.py
python3 tools/test_mirror_rules.py
node tools/test_sw_failover.js
python3 tools/test_idle.py
python3 tools/test_telegram_rules.py
python3 tools/test_lang_menu_ui.py
python3 tools/compat_fallbacks.py --check
python3 tools/test_resume_dl_ui.py
python3 tools/test_devices.py
python3 tools/test_social_files_rules.py
python3 tools/test_files_ui.py
python3 tools/test_phase3_ui.py
python3 tools/test_phase4a_ui.py
python3 tools/test_phase4b_ui.py
python3 tools/test_phase5_ui.py
