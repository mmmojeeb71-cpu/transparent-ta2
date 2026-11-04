#!/usr/bin/env bash
# ينشئ مفتاح الرفع لـ Google Play (مرة واحدة فقط). احتفظ بالملف وكلمات السر في مكان آمن — لا يُعوَّض.
set -e
read -r -p "كلمة سر المفتاح (6+ أحرف): " PW
keytool -genkeypair -v -keystore upload-keystore.jks -alias upload -keyalg RSA -keysize 2048 -validity 10000 -storepass "$PW" -keypass "$PW" -dname "CN=Transparent TA, O=AL-MUJEEB"
echo
echo "أضف في GitHub ← Settings ← Secrets and variables ← Actions أربعة أسرار:"
echo "  ANDROID_KEYSTORE_BASE64   = $(base64 -w0 upload-keystore.jks 2>/dev/null | cut -c1-12)…  (انسخ الناتج الكامل من: base64 -w0 upload-keystore.jks)"
echo "  ANDROID_KEYSTORE_PASSWORD = كلمة السر"
echo "  ANDROID_KEY_PASSWORD      = كلمة السر"
echo "  ANDROID_KEY_ALIAS         = upload"
