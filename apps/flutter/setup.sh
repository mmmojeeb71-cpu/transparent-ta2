#!/usr/bin/env bash
# تجهيز مشروع Flutter كاملاً (مرة واحدة). يتطلب Flutter مثبّتاً: https://docs.flutter.dev/get-started/install
set -e
cd "$(dirname "$0")"
flutter create --org com.mujeeb --project-name transparent_ta --platforms=android,ios,windows,macos,linux .
# ملفات Firebase (اختيارية): ضعها في apps/flutter/firebase/ قبل التشغيل لتفعيل إشعارات FCM
mkdir -p firebase
[ -f firebase/google-services.json ] && cp firebase/google-services.json android/app/google-services.json
[ -f firebase/GoogleService-Info.plist ] && cp firebase/GoogleService-Info.plist ios/Runner/GoogleService-Info.plist
dart run tool/patch.dart
flutter pub get
# توافق مع AGP 9 (إن استُخدم): استبدال proguard-android.txt في مكوّنات الحزم
find "${PUB_CACHE:-$HOME/.pub-cache}/hosted" -path '*android/build.gradle*' -exec sed -i "s/proguard-android.txt/proguard-android-optimize.txt/g" {} + 2>/dev/null || true
dart run flutter_launcher_icons
echo "تم. شغّل:  flutter run   أو  flutter build apk --release --dart-define=APP_URL=https://موقعك"
