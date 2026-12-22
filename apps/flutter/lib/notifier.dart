// إشعارات التطبيق الأصلية: إذن النظام + استطلاع دوري لإشعارات المنصة غير المقروءة وعرضها كإشعار محلي.
// صدق: بلا Firebase/FCM لا يوجد «دفع» حقيقي والتطبيق مغلق تماماً؛ الإشعارات تصل ما دام التطبيق مفتوحاً أو في الخلفية القريبة
// (يحدّد نظام أندرويد/iOS متى يُجمّد التطبيق). للدفع الكامل يلزم ربط FCM لاحقاً.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:shared_preferences/shared_preferences.dart';

class Notifier {
  Notifier._();
  static final Notifier i = Notifier._();
  static const _kOn = 'tta_notif_on', _kLast = 'tta_notif_last';
  final _fln = FlutterLocalNotificationsPlugin();
  bool _init = false;
  Timer? _t;
  Future<String?> Function()? _token;
  String Function()? _base;
  void Function(String url)? _onTap;

  bool get supported => Platform.isAndroid || Platform.isIOS || Platform.isMacOS || Platform.isLinux;

  Future<void> _setup() async {
    if (_init || !supported) return;
    _init = true;
    try {
      await _fln.initialize(
        const InitializationSettings(
          android: AndroidInitializationSettings('@mipmap/ic_launcher'),
          iOS: DarwinInitializationSettings(requestAlertPermission: false, requestBadgePermission: false, requestSoundPermission: false),
          macOS: DarwinInitializationSettings(requestAlertPermission: false, requestBadgePermission: false, requestSoundPermission: false),
          linux: LinuxInitializationSettings(defaultActionName: 'Open'),
        ),
        onDidReceiveNotificationResponse: (r) {
          final p = r.payload;
          if (p != null && p.startsWith('/')) _onTap?.call(p);
        },
      );
    } catch (_) {}
  }

  Future<bool> _perm() async {
    try {
      if (Platform.isAndroid || Platform.isIOS) {
        var s = await Permission.notification.status;
        if (!s.isGranted) s = await Permission.notification.request();
        return s.isGranted;
      }
      if (Platform.isMacOS) {
        final r = await _fln.resolvePlatformSpecificImplementation<MacOSFlutterLocalNotificationsPlugin>()?.requestPermissions(alert: true, badge: true, sound: true);
        return r ?? false;
      }
      return true; // لينكس: لا إذن
    } catch (_) {
      return false;
    }
  }

  /// 'on' | 'off' | 'denied' | 'unsupported'
  Future<String> state() async {
    if (!supported) return 'unsupported';
    try {
      if ((Platform.isAndroid || Platform.isIOS) && await Permission.notification.isPermanentlyDenied) return 'denied';
      final p = await SharedPreferences.getInstance();
      if (p.getBool(_kOn) == true && (!(Platform.isAndroid || Platform.isIOS) || await Permission.notification.isGranted)) return 'on';
    } catch (_) {}
    return 'off';
  }

  Future<String> enable() async {
    if (!supported) return 'denied';
    await _setup();
    if (!await _perm()) return 'denied';
    final p = await SharedPreferences.getInstance();
    await p.setBool(_kOn, true);
    await _prime();
    _loop();
    return 'granted';
  }

  Future<String> disable() async {
    final p = await SharedPreferences.getInstance();
    await p.setBool(_kOn, false);
    _t?.cancel();
    return 'off';
  }

  /// يُستدعى من الغلاف: يزوّد مصدر الرمز والرابط الأساسي وفتح الرابط عند النقر، ويستأنف الاستطلاع إن كان مفعّلاً.
  Future<void> start({required Future<String?> Function() token, required String Function() base, required void Function(String) onTap}) async {
    _token = token; _base = base; _onTap = onTap;
    if (!supported) return;
    await _setup();
    if (await state() == 'on') _loop();
  }

  void _loop() {
    _t?.cancel();
    _t = Timer.periodic(const Duration(seconds: 45), (_) => _poll());
  }

  Future<List<dynamic>> _fetch() async {
    final tok = await _token?.call();
    if (tok == null || tok.isEmpty) return const [];
    final cl = HttpClient()..connectionTimeout = const Duration(seconds: 12);
    try {
      final rq = await cl.getUrl(Uri.parse('${_base!()}/api/notifications?unread=1&limit=10'));
      rq.headers.set('Authorization', 'Bearer $tok');
      final rs = await rq.close().timeout(const Duration(seconds: 20));
      if (rs.statusCode != 200) return const [];
      final j = jsonDecode(await utf8.decodeStream(rs));
      return (j is Map && j['rows'] is List) ? List<dynamic>.from(j['rows'] as List) : const [];
    } catch (_) {
      return const [];
    } finally {
      cl.close(force: true);
    }
  }

  // أول تشغيل: نسجّل آخر رقم دون إشعار كي لا يغرق المستخدم بالقديم
  Future<void> _prime() async {
    final p = await SharedPreferences.getInstance();
    if (p.containsKey(_kLast)) return;
    var mx = 0;
    for (final r in await _fetch()) {
      final id = (r is Map ? r['id'] : null);
      if (id is int && id > mx) mx = id;
    }
    await p.setInt(_kLast, mx);
  }

  Future<void> _poll() async {
    try {
      final p = await SharedPreferences.getInstance();
      if (p.getBool(_kOn) != true) return;
      var last = p.getInt(_kLast) ?? 0;
      final rows = (await _fetch()).whereType<Map>().where((r) => r['id'] is int && (r['id'] as int) > last).toList()
        ..sort((a, b) => (a['id'] as int).compareTo(b['id'] as int));
      for (final r in rows.take(5)) {
        await _fln.show(
          r['id'] as int,
          '${r['title'] ?? 'Transparent TA'}',
          '${r['body'] ?? ''}',
          const NotificationDetails(
            android: AndroidNotificationDetails('tta_main', 'إشعارات المنصة', importance: Importance.high, priority: Priority.high),
            iOS: DarwinNotificationDetails(),
            macOS: DarwinNotificationDetails(),
            linux: LinuxNotificationDetails(),
          ),
          payload: '${r['url'] ?? '/student'}',
        );
      }
      for (final r in rows) { final id = r['id'] as int; if (id > last) last = id; }
      await p.setInt(_kLast, last);
    } catch (_) {}
  }
}
