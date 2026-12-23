// إشعارات التطبيق الأصلية:
//  • FCM (Firebase Cloud Messaging): دفع حقيقي يصل والتطبيق مغلق تماماً. يتطلب ملفات Firebase (انظر docs/FCM.md).
//  • احتياطي: إن لم يتوفر Firebase (لا google-services.json) نعود لاستطلاع دوري كل 45ث وعرضه كإشعار محلي (يعمل والتطبيق مفتوح/قريب الخلفية فقط).
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// معالج الخلفية/الإغلاق (يجب أن يكون دالة عليا). رسائل «notification» يعرضها النظام نفسه، فلا عمل إضافي هنا.
@pragma('vm:entry-point')
Future<void> ttaFcmBackground(RemoteMessage m) async {
  try { await Firebase.initializeApp(); } catch (_) {}
}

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
  void Function()? _onToken;
  bool fcmOk = false, _fcmTried = false;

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
      await _fln.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()?.createNotificationChannel(
        const AndroidNotificationChannel('tta_main', 'إشعارات المنصة', importance: Importance.high),
      );
    } catch (_) {}
  }

  static bool _safeUrl(Object? u) => u is String && u.startsWith('/') && !u.startsWith('//');

  void _open(RemoteMessage m) {
    final u = m.data['url'];
    if (_safeUrl(u)) _onTap?.call(u as String);
  }

  /// يهيّئ Firebase إن توفرت ملفاته. يعيد true عند النجاح؛ وإلا يبقى الاستطلاع الاحتياطي.
  Future<bool> _fcmInit() async {
    if (fcmOk) return true;
    if (_fcmTried || !(Platform.isAndroid || Platform.isIOS)) return false;
    _fcmTried = true;
    try {
      await Firebase.initializeApp();
      FirebaseMessaging.onBackgroundMessage(ttaFcmBackground);
      final fm = FirebaseMessaging.instance;
      await fm.setForegroundNotificationPresentationOptions(alert: true, badge: true, sound: true);
      FirebaseMessaging.onMessage.listen((m) async {
        // أندرويد لا يعرض إشعار FCM والتطبيق في الواجهة؛ نعرضه محلياً (iOS يعرضه النظام)
        final n = m.notification;
        if (Platform.isAndroid && n != null) {
          await _fln.show(m.hashCode & 0x7fffffff, n.title, n.body,
              const NotificationDetails(android: AndroidNotificationDetails('tta_main', 'إشعارات المنصة', importance: Importance.high, priority: Priority.high)),
              payload: _safeUrl(m.data['url']) ? m.data['url'] as String : '/student');
        }
      });
      FirebaseMessaging.onMessageOpenedApp.listen(_open);
      fm.onTokenRefresh.listen((_) => _onToken?.call());
      final first = await fm.getInitialMessage();
      if (first != null) Future.delayed(const Duration(milliseconds: 1800), () => _open(first));
      fcmOk = true;
    } catch (_) {
      fcmOk = false; // لا ملفات Firebase أو فشل التهيئة: نستمر بالاستطلاع الاحتياطي
    }
    return fcmOk;
  }

  /// رمز جهاز FCM (للربط بالحساب عبر الموقع)، أو null إن لم يتوفر.
  Future<String?> fcmToken() async {
    try {
      if (await state() != 'on' || !await _fcmInit()) return null;
      return await FirebaseMessaging.instance.getToken();
    } catch (_) {
      return null;
    }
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
    if (await _fcmInit()) return 'granted';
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
  Future<void> start({required Future<String?> Function() token, required String Function() base, required void Function(String) onTap, void Function()? onToken}) async {
    _token = token; _base = base; _onTap = onTap; _onToken = onToken;
    if (!supported) return;
    await _setup();
    if (await state() == 'on' && !await _fcmInit()) _loop();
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
