@echo off
cd /d "%~dp0"
call flutter create --org com.mujeeb --project-name transparent_ta --platforms=android,ios,windows,macos,linux .
if errorlevel 1 exit /b 1
call dart run tool/patch.dart
call flutter pub get
call dart run flutter_launcher_icons
echo Done. Run:  flutter run -d windows   or   flutter build apk --release --dart-define=APP_URL=https://your-site
