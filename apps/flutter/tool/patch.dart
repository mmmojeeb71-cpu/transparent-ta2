// يُشغَّل بعد `flutter create`: يضيف الأذونات والأسماء. آمن للتشغيل أكثر من مرة.
import 'dart:io';

void edit(String path, String Function(String) f) {
  final file = File(path);
  if (!file.existsSync()) { stdout.writeln('skip (missing): $path'); return; }
  final a = file.readAsStringSync(), b = f(a);
  if (a != b) { file.writeAsStringSync(b); stdout.writeln('patched: $path'); }
}

void main() {
  // Android
  edit('android/app/src/main/AndroidManifest.xml', (s) {
    if (!s.contains('android.permission.INTERNET')) {
      s = s.replaceFirst('<application', '<uses-permission android:name="android.permission.INTERNET"/>\n    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE"/>\n    <uses-permission android:name="android.permission.CAMERA"/>\n    <uses-feature android:name="android.hardware.camera" android:required="false"/>\n    <application');
    }
    if (!s.contains('READ_EXTERNAL_STORAGE')) {
      s = s.replaceFirst('<application', '<uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE" android:maxSdkVersion="32"/>\n    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE" android:maxSdkVersion="29"/>\n    <application');
      s = s.replaceFirst('<application', '<application android:requestLegacyExternalStorage="true"');
    }
    if (!s.contains('RECORD_AUDIO')) {
      // الميكروفون: يُطلب وقت التسجيل لأول مرة فقط (لا عند فتح التطبيق)، مع شرح مسبق من الواجهة
      s = s.replaceFirst('<application', '<uses-permission android:name="android.permission.RECORD_AUDIO"/>\n    <uses-permission android:name="android.permission.MODIFY_AUDIO_SETTINGS"/>\n    <uses-feature android:name="android.hardware.microphone" android:required="false"/>\n    <application');
    }
    if (!s.contains('POST_NOTIFICATIONS')) {
      s = s.replaceFirst('<application', '<uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>\n    <application');
    }
    return s.replaceAll(RegExp(r'android:label="[^"]*"'), 'android:label="Transparent TA"');
  });
  // Android: flutter_local_notifications يتطلب core library desugaring (Kotlin DSL أو Groovy)
  edit('android/app/build.gradle.kts', (s) {
    if (s.contains('isCoreLibraryDesugaringEnabled')) return s;
    s = s.replaceFirst(RegExp(r'compileOptions\s*\{'), 'compileOptions {\n        isCoreLibraryDesugaringEnabled = true');
    return '$s\ndependencies {\n    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.0.4")\n}\n';
  });
  edit('android/app/build.gradle', (s) {
    if (s.contains('coreLibraryDesugaringEnabled')) return s;
    s = s.replaceFirst(RegExp(r'compileOptions\s*\{'), 'compileOptions {\n        coreLibraryDesugaringEnabled true');
    return '$s\ndependencies {\n    coreLibraryDesugaring \'com.android.tools:desugar_jdk_libs:2.0.4\'\n}\n';
  });
  // Android: Firebase (FCM). يُفعَّل فقط إن وُجد android/app/google-services.json؛ بدونه يعمل التطبيق بالاستطلاع الاحتياطي.
  if (File('android/app/google-services.json').existsSync()) {
    const ver = '4.4.2';
    edit('android/settings.gradle.kts', (s) => s.contains('com.google.gms.google-services') ? s
        : s.replaceFirst(RegExp(r'plugins\s*\{'), 'plugins {\n    id("com.google.gms.google-services") version "$ver" apply false'));
    edit('android/app/build.gradle.kts', (s) => s.contains('com.google.gms.google-services') ? s
        : s.replaceFirst(RegExp(r'plugins\s*\{'), 'plugins {\n    id("com.google.gms.google-services")'));
    edit('android/settings.gradle', (s) => s.contains('com.google.gms.google-services') ? s
        : s.replaceFirst(RegExp(r'plugins\s*\{'), 'plugins {\n    id "com.google.gms.google-services" version "$ver" apply false'));
    edit('android/app/build.gradle', (s) => s.contains('com.google.gms.google-services') ? s
        : s.replaceFirst(RegExp(r'plugins\s*\{'), 'plugins {\n    id "com.google.gms.google-services"'));
  } else {
    stdout.writeln('FCM: لا يوجد android/app/google-services.json — سيعمل الاستطلاع الاحتياطي (انظر docs/FCM.md)');
  }
  // iOS
  edit('ios/Runner/Info.plist', (s) {
    s = s.replaceAllMapped(RegExp(r'(<key>CFBundleDisplayName</key>\s*<string>)[^<]*(</string>)'), (m) => '${m[1]}Transparent TA${m[2]}');
    if (!s.contains('UIFileSharingEnabled')) {
      s = s.replaceFirst(RegExp(r'</dict>\s*</plist>'), '\t<key>UIFileSharingEnabled</key>\n\t<true/>\n\t<key>LSSupportsOpeningDocumentsInPlace</key>\n\t<true/>\n</dict>\n</plist>');
    }
    if (!s.contains('NSCameraUsageDescription')) {
      s = s.replaceFirst(RegExp(r'</dict>\s*</plist>'), '\t<key>NSCameraUsageDescription</key>\n\t<string>لالتقاط الصور ورفع الملفات</string>\n\t<key>NSPhotoLibraryUsageDescription</key>\n\t<string>لاختيار الملفات والصور للرفع</string>\n\t<key>NSMicrophoneUsageDescription</key>\n\t<string>للميزات التي تستخدم الميكروفون</string>\n</dict>\n</plist>');
    }
    return s;
  });
  // macOS
  for (final n in ['DebugProfile', 'Release']) {
    edit('macos/Runner/$n.entitlements', (s) {
      if (!s.contains('network.client')) {
        s = s.replaceFirst(RegExp(r'</dict>\s*</plist>'), '\t<key>com.apple.security.network.client</key>\n\t<true/>\n\t<key>com.apple.security.files.downloads.read-write</key>\n\t<true/>\n\t<key>com.apple.security.device.camera</key>\n\t<true/>\n</dict>\n</plist>');
      }
      return s;
    });
  }
  edit('macos/Runner/Configs/AppInfo.xcconfig', (s) => s.replaceAll(RegExp(r'PRODUCT_NAME = .*'), 'PRODUCT_NAME = Transparent TA'));
  // Windows
  edit('windows/runner/main.cpp', (s) => s.replaceAll('L"transparent_ta"', 'L"Transparent TA"'));
  // اختبار القالب الافتراضي لا يناسب التطبيق
  final t = File('test/widget_test.dart');
  if (t.existsSync()) { t.deleteSync(); stdout.writeln('removed: test/widget_test.dart'); }
}
