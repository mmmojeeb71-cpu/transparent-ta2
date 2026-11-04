#!/usr/bin/env bash
# تجهيز مشروع Flutter كاملاً (مرة واحدة). يتطلب Flutter مثبّتاً: https://docs.flutter.dev/get-started/install
set -e
cd "$(dirname "$0")"
flutter create --org com.mujeeb --project-name transparent_ta --platforms=android,ios,windows,macos,linux .
dart run tool/patch.dart
flutter pub get
dart run flutter_launcher_icons
echo "تم. شغّل:  flutter run   أو  flutter build apk --release --dart-define=APP_URL=https://موقعك"
