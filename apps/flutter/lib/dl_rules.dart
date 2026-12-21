// منطق نقي لأسماء الملفات والأحجام (بلا اعتماد على أي مكتبة) — له اختبار في test/dl_rules_test.dart
String sanitizeName(String n) {
  var s = n.replaceAll(RegExp(r'[\\/:*?"<>|\x00-\x1f]'), '_').trim();
  s = s.replaceAll(RegExp(r'^\.+'), '');
  if (s.length > 120) {
    final i = s.lastIndexOf('.');
    final ext = (i > 0 && s.length - i <= 8) ? s.substring(i) : '';
    s = s.substring(0, 120 - ext.length) + ext;
  }
  return s.isEmpty ? 'download' : s;
}

const Map<String, String> _mimeExt = {
  'application/pdf': 'pdf', 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/gif': 'gif',
  'application/zip': 'zip', 'text/plain': 'txt', 'text/csv': 'csv', 'video/mp4': 'mp4', 'video/webm': 'webm', 'audio/mpeg': 'mp3',
  'application/msword': 'doc', 'application/vnd.ms-excel': 'xls', 'application/vnd.ms-powerpoint': 'ppt',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'pptx',
};

/// يضيف الامتداد من نوع MIME إن لم يكن للاسم امتداد.
String withExt(String name, String mime) {
  if (RegExp(r'\.[A-Za-z0-9]{1,6}$').hasMatch(name)) return name;
  final e = _mimeExt[mime.split(';').first.trim().toLowerCase()];
  return e == null ? name : '$name.$e';
}

/// اسم لا يصطدم بملف موجود: «ملف.pdf» ثم «ملف (1).pdf» ...
String uniqueName(String name, bool Function(String) exists) {
  if (!exists(name)) return name;
  final i = name.lastIndexOf('.');
  final base = i > 0 ? name.substring(0, i) : name;
  final ext = i > 0 ? name.substring(i) : '';
  for (var n = 1; n < 1000; n++) {
    final c = '$base ($n)$ext';
    if (!exists(c)) return c;
  }
  return '$base (${DateTime.now().millisecondsSinceEpoch})$ext';
}

String fmtBytes(int b) {
  if (b < 1024) return '$b B';
  if (b < 1024 * 1024) return '${(b / 1024).toStringAsFixed(0)} KB';
  if (b < 1024 * 1024 * 1024) return '${(b / 1048576).toStringAsFixed(1)} MB';
  return '${(b / 1073741824).toStringAsFixed(2)} GB';
}

/// اسم الملف من ترويسة Content-Disposition أو من آخر جزء في المسار.
String nameFrom({String? disposition, String? url, String? suggested}) {
  if (suggested != null && suggested.trim().isNotEmpty) return suggested;
  final d = disposition ?? '';
  final u = RegExp(r"filename\*=UTF-8''([^;]+)", caseSensitive: false).firstMatch(d);
  if (u != null) {
    try {
      return Uri.decodeComponent(u.group(1)!);
    } catch (_) {}
  }
  final q = RegExp(r'filename="?([^";]+)"?', caseSensitive: false).firstMatch(d);
  if (q != null) return q.group(1)!;
  if (url != null) {
    final seg = Uri.tryParse(url)?.pathSegments.where((s) => s.isNotEmpty).toList() ?? const [];
    if (seg.isNotEmpty) return Uri.decodeComponent(seg.last);
  }
  return 'download';
}

/// تصنيف الملف للمرشّح: 'image' | 'video' | 'file' (بالامتداد ثم نوع MIME).
String kindOf(String name, [String mime = '']) {
  final n = name.toLowerCase(), m = mime.toLowerCase();
  if (RegExp(r'\.(png|jpe?g|gif|webp|bmp|svg|heic)$').hasMatch(n) || m.startsWith('image/')) return 'image';
  if (RegExp(r'\.(mp4|webm|mov|mkv|avi|m4v|3gp)$').hasMatch(n) || m.startsWith('video/')) return 'video';
  return 'file';
}
