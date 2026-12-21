// مدير التنزيلات: سجلّ دائم + تقدّم + فتح/مشاركة/حذف. لا يُغيّر أي منطق في الخادم.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';
import 'package:path_provider/path_provider.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:share_plus/share_plus.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'dl_rules.dart';

enum DlState { running, done, failed }

class DlItem {
  String id, name, mime, path;
  int size, total, at;
  DlState state;
  String? error;
  DlItem({required this.id, required this.name, this.mime = '', this.path = '', this.size = 0, this.total = 0, int? at, this.state = DlState.running, this.error})
      : at = at ?? DateTime.now().millisecondsSinceEpoch;
  double? get progress => state == DlState.running && total > 0 ? (size / total).clamp(0, 1).toDouble() : null;
  Map<String, dynamic> toJson() => {'id': id, 'name': name, 'mime': mime, 'path': path, 'size': size, 'total': total, 'at': at, 'state': state.index, 'error': error};
  static DlItem fromJson(Map<String, dynamic> j) => DlItem(
        id: '${j['id']}', name: '${j['name']}', mime: '${j['mime'] ?? ''}', path: '${j['path'] ?? ''}',
        size: (j['size'] as num?)?.toInt() ?? 0, total: (j['total'] as num?)?.toInt() ?? 0, at: (j['at'] as num?)?.toInt(),
        state: DlState.values[((j['state'] as num?)?.toInt() ?? 2).clamp(0, 2)], error: j['error'] as String?);
}

class Downloads extends ChangeNotifier {
  Downloads._();
  static final Downloads i = Downloads._();
  static const _key = 'tta_downloads';
  final List<DlItem> items = [];
  bool _loaded = false;
  int get active => items.where((e) => e.state == DlState.running).length;

  bool get _mobile => Platform.isAndroid || Platform.isIOS;

  Future<void> load() async {
    if (_loaded) return;
    _loaded = true;
    try {
      final p = await SharedPreferences.getInstance();
      final raw = p.getString(_key);
      if (raw != null) {
        for (final j in jsonDecode(raw) as List) {
          final it = DlItem.fromJson(Map<String, dynamic>.from(j as Map));
          // تنزيل كان جارياً عند إغلاق التطبيق: يُعدّ فاشلاً
          if (it.state == DlState.running) { it.state = DlState.failed; it.error = 'interrupted'; }
          items.add(it);
        }
      }
    } catch (_) {}
    notifyListeners();
  }

  Future<void> _persist() async {
    try {
      final p = await SharedPreferences.getInstance();
      await p.setString(_key, jsonEncode(items.take(200).map((e) => e.toJson()).toList()));
    } catch (_) {}
  }

  /// يطلب إذن التخزين (أندرويد فقط؛ الأنظمة الأخرى لا تحتاجه). يُرجع true إن صار الحفظ في مجلد التنزيلات العام ممكناً.
  Future<bool> ensurePermission() async {
    if (!Platform.isAndroid) return true;
    try {
      var s = await Permission.storage.status;
      if (s.isGranted) return true;
      s = await Permission.storage.request();
      return s.isGranted;
    } catch (_) {
      return false;
    }
  }

  Future<Directory> _dir(bool publicOk) async {
    Directory d;
    if (Platform.isAndroid) {
      d = Directory('/storage/emulated/0/Download/TransparentTA');
      if (publicOk) {
        try { await d.create(recursive: true); final t = File('${d.path}/.w'); await t.writeAsString('1'); await t.delete(); return d; } catch (_) {}
      }
      final ext = await getExternalStorageDirectory();
      d = Directory('${(ext ?? await getApplicationDocumentsDirectory()).path}/Downloads');
    } else if (Platform.isIOS) {
      d = Directory('${(await getApplicationDocumentsDirectory()).path}/Downloads');
    } else {
      final base = await getDownloadsDirectory() ?? await getApplicationDocumentsDirectory();
      d = Directory('${base.path}/TransparentTA');
    }
    await d.create(recursive: true);
    return d;
  }

  DlItem _begin(String name, String mime) {
    final it = DlItem(id: '${DateTime.now().microsecondsSinceEpoch}', name: name, mime: mime);
    items.insert(0, it);
    notifyListeners();
    return it;
  }

  Future<DlItem> _fail(DlItem it, Object e) async {
    it.state = DlState.failed; it.error = '$e';
    notifyListeners(); await _persist();
    return it;
  }

  /// حفظ بايتات جاهزة (blob/data من الموقع). يطلب الإذن أولاً ثم يحفظ.
  Future<DlItem> saveBytes(List<int> bytes, String rawName, String mime) async {
    final it = _begin(withExt(sanitizeName(rawName), mime), mime);
    try {
      final ok = await ensurePermission();
      final d = await _dir(ok);
      final name = uniqueName(it.name, (n) => File('${d.path}/$n').existsSync());
      final f = File('${d.path}/$name');
      await f.writeAsBytes(bytes, flush: true);
      it..name = name..path = f.path..size = bytes.length..total = bytes.length..state = DlState.done;
      notifyListeners(); await _persist();
      return it;
    } catch (e) { return _fail(it, e); }
  }

  /// تنزيل رابط مع بثّ التقدّم. [headers] يحمل Bearer للروابط الداخلية فقط (يقرّر المستدعي).
  Future<DlItem> fetch(Uri url, {String? suggested, Map<String, String> headers = const {}}) async {
    final it = _begin(sanitizeName(nameFrom(suggested: suggested, url: url.toString())), '');
    final cl = HttpClient()..connectionTimeout = const Duration(seconds: 20);
    try {
      final ok = await ensurePermission();
      final rq = await cl.getUrl(url);
      headers.forEach(rq.headers.set);
      final rs = await rq.close();
      if (rs.statusCode != 200) throw 'HTTP ${rs.statusCode}';
      it.mime = rs.headers.contentType?.mimeType ?? '';
      final cd = rs.headers.value('content-disposition');
      if (suggested == null || suggested.trim().isEmpty) it.name = sanitizeName(nameFrom(disposition: cd, url: url.toString()));
      it..name = withExt(it.name, it.mime)..total = rs.contentLength > 0 ? rs.contentLength : 0;
      final d = await _dir(ok);
      final name = uniqueName(it.name, (n) => File('${d.path}/$n').existsSync());
      final f = File('${d.path}/$name');
      final sink = f.openWrite();
      var last = 0;
      try {
        await for (final ch in rs) {
          sink.add(ch);
          it.size += ch.length;
          final now = DateTime.now().millisecondsSinceEpoch;
          if (now - last > 150) { last = now; notifyListeners(); }
        }
        await sink.flush();
      } finally { await sink.close(); }
      it..name = name..path = f.path..total = it.size..state = DlState.done;
      notifyListeners(); await _persist();
      return it;
    } catch (e) { return _fail(it, e); } finally { cl.close(force: true); }
  }

  Future<String?> open(DlItem it) async {
    if (it.state != DlState.done || !File(it.path).existsSync()) return 'missing';
    try {
      final r = await OpenFilex.open(it.path);
      return r.type == ResultType.done ? null : r.message;
    } catch (e) { return '$e'; }
  }

  Future<void> share(DlItem it) async {
    if (File(it.path).existsSync()) await Share.shareXFiles([XFile(it.path)]);
  }

  Future<void> remove(DlItem it, {bool deleteFile = true}) async {
    if (deleteFile && it.path.isNotEmpty) { try { final f = File(it.path); if (f.existsSync()) await f.delete(); } catch (_) {} }
    items.remove(it);
    notifyListeners(); await _persist();
  }

  Future<void> clearFinished() async {
    items.removeWhere((e) => e.state != DlState.running);
    notifyListeners(); await _persist();
  }
}

/// زر الشريط العلوي: أيقونة + شارة بعدد التنزيلات الجارية.
class DownloadsButton extends StatelessWidget {
  final bool ar;
  const DownloadsButton({super.key, required this.ar});
  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: Downloads.i,
        builder: (_, __) {
          final n = Downloads.i.active;
          return IconButton(
            tooltip: ar ? 'التنزيلات' : 'Downloads',
            onPressed: () => showDownloads(context, ar),
            icon: Badge(
              isLabelVisible: n > 0,
              label: Text('$n'),
              child: Icon(n > 0 ? Icons.downloading_rounded : Icons.download_rounded, color: Colors.white),
            ),
          );
        },
      );
}

void showDownloads(BuildContext context, bool ar) {
  String t(String a, String e) => ar ? a : e;
  var filter = 'all';
  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (ctx) => Directionality(
      textDirection: ar ? TextDirection.rtl : TextDirection.ltr,
      child: DraggableScrollableSheet(
        expand: false, initialChildSize: .6, maxChildSize: .92, minChildSize: .3,
        builder: (_, sc) => StatefulBuilder(builder: (_, setS) => ListenableBuilder(
          listenable: Downloads.i,
          builder: (_, __) {
            final all = Downloads.i.items;
            final l = filter == 'all' ? all : all.where((e) => kindOf(e.name, e.mime) == filter).toList();
            return Column(children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: Row(children: [
                  Expanded(child: Text(t('التنزيلات', 'Downloads'), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800))),
                  if (l.any((e) => e.state != DlState.running)) TextButton(onPressed: Downloads.i.clearFinished, child: Text(t('مسح السجل', 'Clear list'))),
                ]),
              ),
              SizedBox(
                height: 44,
                child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 12), children: [
                  for (final f in [['all', t('الكل', 'All')], ['file', t('الملفات', 'Files')], ['image', t('الصور', 'Images')], ['video', t('الفيديو', 'Videos')]])
                    Padding(
                      padding: const EdgeInsetsDirectional.only(end: 8),
                      child: ChoiceChip(label: Text(f[1]), selected: filter == f[0], onSelected: (_) => setS(() => filter = f[0])),
                    ),
                ]),
              ),
              Expanded(
                child: l.isEmpty
                    ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Text(t('لا توجد تنزيلات بعد. عند تنزيل أي ملف من المنصة سيظهر هنا ويُحفظ على جهازك.', 'No downloads yet. Files you download appear here and are stored on your device.'), textAlign: TextAlign.center)))
                    : ListView.builder(
                        controller: sc,
                        itemCount: l.length,
                        itemBuilder: (_, i) => _row(ctx, l[i], t),
                      ),
              ),
            ]);
          },
        )),
      ),
    ),
  );
}

Widget _row(BuildContext ctx, DlItem it, String Function(String, String) t) {
  final sub = switch (it.state) {
    DlState.running => it.total > 0 ? '${fmtBytes(it.size)} / ${fmtBytes(it.total)}' : fmtBytes(it.size),
    DlState.done => fmtBytes(it.size),
    DlState.failed => t('فشل التنزيل', 'Download failed'),
  };
  return ListTile(
    leading: (it.state == DlState.done && kindOf(it.name, it.mime) == 'image' && File(it.path).existsSync())
        ? ClipRRect(borderRadius: BorderRadius.circular(6), child: Image.file(File(it.path), width: 40, height: 40, fit: BoxFit.cover, errorBuilder: (_, __, ___) => const Icon(Icons.image_rounded)))
        : (it.state == DlState.done && kindOf(it.name, it.mime) == 'video')
            ? const Icon(Icons.movie_rounded, color: Color(0xFF6B21A8))
            : Icon(it.state == DlState.failed ? Icons.error_outline_rounded : it.state == DlState.done ? Icons.insert_drive_file_rounded : Icons.downloading_rounded,
        color: it.state == DlState.failed ? Colors.red.shade700 : const Color(0xFF6B21A8)),
    title: Text(it.name, maxLines: 1, overflow: TextOverflow.ellipsis),
    subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(sub),
      if (it.state == DlState.running) Padding(padding: const EdgeInsets.only(top: 4), child: LinearProgressIndicator(value: it.progress)),
    ]),
    onTap: it.state == DlState.done
        ? () async {
            final e = await Downloads.i.open(it);
            if (e != null && ctx.mounted) ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(e == 'missing' ? t('الملف غير موجود (ربما حُذف)', 'File not found (maybe deleted)') : t('لا يوجد تطبيق لفتح هذا الملف', 'No app can open this file'))));
          }
        : null,
    trailing: PopupMenuButton<String>(
      onSelected: (v) async {
        if (v == 'open') { await Downloads.i.open(it); }
        if (v == 'share') { await Downloads.i.share(it); }
        if (v == 'del') { await Downloads.i.remove(it); }
        if (v == 'rm') { await Downloads.i.remove(it, deleteFile: false); }
      },
      itemBuilder: (_) => [
        if (it.state == DlState.done) PopupMenuItem(value: 'open', child: Text(t('فتح', 'Open'))),
        if (it.state == DlState.done) PopupMenuItem(value: 'share', child: Text(t('مشاركة', 'Share'))),
        if (it.state == DlState.done) PopupMenuItem(value: 'del', child: Text(t('حذف من الجهاز', 'Delete from device'))),
        PopupMenuItem(value: 'rm', child: Text(t('إزالة من القائمة', 'Remove from list'))),
      ],
    ),
  );
}
