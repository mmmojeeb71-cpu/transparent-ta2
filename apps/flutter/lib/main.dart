// Transparent TA — تطبيق Flutter فاخر: شاشة بداية متحركة + تعريف أول مرة + شريط علوي أصلي
// + عرض كل ميزات الموقع بسلاسة (WebView) + رجوع + اتصال تلقائي + مشاركة + حفظ الملفات.
// العنوان: --dart-define=APP_URL=https://your-site
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_inappwebview/flutter_inappwebview.dart';
import 'package:path_provider/path_provider.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:share_plus/share_plus.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import 'dl_rules.dart';
import 'downloads.dart';
import 'notifier.dart';

const String kBase = String.fromEnvironment('APP_URL', defaultValue: 'https://transparent-ta2.onrender.com');
// خوادم احتياطية تشير إلى قاعدة البيانات نفسها (مفصولة بفواصل): --dart-define=APP_FALLBACKS=https://a.onrender.com,https://b.onrender.com
const String kFallbacks = String.fromEnvironment('APP_FALLBACKS', defaultValue: 'https://transparent-ta2-zl69.onrender.com');
const Color kBrand = Color(0xFF6B21A8);
const Color kBrand2 = Color(0xFF9333EA);
const Color kBg = Color(0xFFFAF7FF);
const Color kInk = Color(0xFF2E1065);

final bool kAr = Platform.localeName.toLowerCase().startsWith('ar');
String tr(String ar, String en) => kAr ? ar : en;

/// اختيار الخادم: يفحص كل الروابط بالتوازي ويختار أول رابط سليم بحسب الترتيب (الأصلي أولاً دائماً إن عاد للعمل).
/// القائمة = المضمّنة وقت البناء + ما يحدّثه الخادم عبر /api/app/mirrors (تُحفظ على الجهاز لتعمل حتى لو تعطّل الأول).
class Mirrors {
  static String base = _clean(kBase);
  static List<String> all = [_clean(kBase)];
  static String _clean(String u) => u.trim().replaceAll(RegExp(r'/+$'), '');
  static bool _ok(String u) => u.startsWith('https://') && Uri.tryParse(u)?.host.isNotEmpty == true;
  static List<String> _merge(Iterable<String> xs) {
    final out = <String>[];
    for (final x in xs.map(_clean)) {
      if (_ok(x) && !out.contains(x)) out.add(x);
    }
    return out;
  }

  static List<String> get hosts => all.map((u) => Uri.parse(u).host).toList();

  static Future<void> init() async {
    try {
      final p = await SharedPreferences.getInstance();
      all = _merge([kBase, ...kFallbacks.split(','), ...(p.getStringList('tta_mirrors') ?? const <String>[])]);
      final last = p.getString('tta_base');
      base = (last != null && all.contains(last)) ? last : all.first;
    } catch (_) {
      all = _merge([kBase, ...kFallbacks.split(',')]);
    }
    if (all.isEmpty) all = [_clean(kBase)];
  }

  static Future<bool> healthy(String b) async {
    final c = HttpClient()..connectionTimeout = const Duration(seconds: 6);
    try {
      final req = await c.getUrl(Uri.parse('$b/api/app/health'));
      final res = await req.close().timeout(const Duration(seconds: 7));
      final body = await res.transform(utf8.decoder).join().timeout(const Duration(seconds: 7));
      return res.statusCode == 200 && body.contains('"ok"');
    } catch (_) {
      return false;
    } finally {
      c.close(force: true);
    }
  }

  /// يختار أول خادم سليم (بالترتيب). skip: الخادم الذي فشل للتوّ. يرجع الخادم المختار (أو الحالي إن لم يعمل أي منها).
  static Future<String> pick({String? skip}) async {
    final cand = all.where((b) => b != skip).toList();
    final res = await Future.wait(cand.map(healthy));
    for (var i = 0; i < cand.length; i++) {
      if (res[i]) {
        base = cand[i];
        try {
          (await SharedPreferences.getInstance()).setString('tta_base', base);
        } catch (_) {}
        refresh();
        return base;
      }
    }
    return base;
  }

  /// يجلب قائمة الخوادم المحدّثة من الخادم الحالي (يضيفها المدير من لوحة المنصة) ويحفظها محلياً.
  static Future<void> refresh() async {
    final c = HttpClient()..connectionTimeout = const Duration(seconds: 6);
    try {
      final req = await c.getUrl(Uri.parse('$base/api/app/mirrors'));
      final res = await req.close().timeout(const Duration(seconds: 7));
      if (res.statusCode != 200) return;
      final j = jsonDecode(await res.transform(utf8.decoder).join()) as Map<String, dynamic>;
      final srv = (j['mirrors'] as List? ?? const []).map((e) => e.toString());
      all = _merge([kBase, ...kFallbacks.split(','), ...srv]);
      (await SharedPreferences.getInstance()).setStringList('tta_mirrors', all);
    } catch (_) {
    } finally {
      c.close(force: true);
    }
  }
}

String get _root => Mirrors.base;
String get _start => '$_root/welcome?source=app';
String get _host => Uri.parse(_root).host;
bool get _mobile => Platform.isAndroid || Platform.isIOS;
bool get _webviewSupported => Platform.isAndroid || Platform.isIOS || Platform.isMacOS || Platform.isWindows;

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Mirrors.init();
  await Downloads.i.load();
  if (Platform.isAndroid || Platform.isIOS) SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
    statusBarColor: Colors.transparent,
    statusBarIconBrightness: Brightness.light,
    statusBarBrightness: Brightness.dark,
  ));
  runApp(const TtaApp());
}

class TtaApp extends StatelessWidget {
  const TtaApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Transparent TA',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: kBrand), useMaterial3: true, scaffoldBackgroundColor: kBg),
        builder: (context, child) => Directionality(textDirection: kAr ? TextDirection.rtl : TextDirection.ltr, child: child ?? const SizedBox()),
        home: _webviewSupported ? const Boot() : const LinuxShell(),
      );
}

/// يقرر: تعريف أول مرة ثم التطبيق.
class Boot extends StatefulWidget {
  const Boot({super.key});
  @override
  State<Boot> createState() => _BootState();
}

class _BootState extends State<Boot> {
  bool? _seen;
  SharedPreferences? _p;

  @override
  void initState() {
    super.initState();
    SharedPreferences.getInstance().then((p) {
      _p = p;
      if (mounted) setState(() => _seen = p.getBool('seen_intro') ?? false);
    }).catchError((_) {
      if (mounted) setState(() => _seen = true);
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_seen == null) return const Scaffold(body: Splash());
    if (_seen == false) {
      return Onboarding(onDone: () {
        _p?.setBool('seen_intro', true);
        setState(() => _seen = true);
      });
    }
    return const WebShell();
  }
}

// ───────────────────────── التعريف بالتطبيق ─────────────────────────
class Onboarding extends StatefulWidget {
  final VoidCallback onDone;
  const Onboarding({super.key, required this.onDone});
  @override
  State<Onboarding> createState() => _OnboardingState();
}

class _OnboardingState extends State<Onboarding> {
  final _pc = PageController();
  int _i = 0;

  List<(IconData, String, String)> get _pages => [
        (Icons.verified_user_rounded, tr('تحضير شفاف وآمن', 'Transparent & secure attendance'), tr('تسجيل حضور موثوق بمعايير منع الغش، وكل شيء واضح للمعيد والطالب.', 'Trusted attendance with anti-cheat checks. Everything is clear to staff and students.')),
        (Icons.quiz_rounded, tr('اختبارات وتقارير فورية', 'Instant quizzes & reports'), tr('أنشئ الاختبارات وتابع النتائج وصدّر التقارير في ثوانٍ.', 'Create quizzes, follow results and export reports in seconds.')),
        (Icons.devices_rounded, tr('كل ميزات الموقع في تطبيق واحد', 'Every site feature, one app'), tr('نفس حسابك وبياناتك على كل أجهزتك، مع تحديثات فورية دون تثبيت جديد.', 'Same account and data on all your devices, with instant updates.')),
      ];

  @override
  Widget build(BuildContext context) {
    final last = _i == _pages.length - 1;
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0xFF3B0764), kBrand, kBrand2])),
        child: SafeArea(
          child: Column(children: [
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: TextButton(onPressed: widget.onDone, child: Text(tr('تخطي', 'Skip'), style: const TextStyle(color: Colors.white70))),
            ),
            Expanded(
              child: PageView.builder(
                controller: _pc,
                itemCount: _pages.length,
                onPageChanged: (v) => setState(() => _i = v),
                itemBuilder: (_, k) {
                  final p = _pages[k];
                  return Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 32),
                    child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                      Container(
                        width: 140, height: 140,
                        decoration: BoxDecoration(color: Colors.white.withValues(alpha: 0.14), shape: BoxShape.circle, border: Border.all(color: Colors.white24, width: 2)),
                        child: Icon(p.$1, size: 68, color: Colors.white),
                      ),
                      const SizedBox(height: 36),
                      Text(p.$2, textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 26, fontWeight: FontWeight.w800, height: 1.3)),
                      const SizedBox(height: 14),
                      Text(p.$3, textAlign: TextAlign.center, style: const TextStyle(color: Colors.white70, fontSize: 16, height: 1.7)),
                    ]),
                  );
                },
              ),
            ),
            Row(mainAxisAlignment: MainAxisAlignment.center, children: [
              for (var k = 0; k < _pages.length; k++)
                AnimatedContainer(duration: const Duration(milliseconds: 250), margin: const EdgeInsets.all(4), width: k == _i ? 26 : 8, height: 8,
                    decoration: BoxDecoration(color: k == _i ? Colors.white : Colors.white38, borderRadius: BorderRadius.circular(8))),
            ]),
            Padding(
              padding: const EdgeInsets.fromLTRB(28, 22, 28, 28),
              child: SizedBox(
                width: double.infinity, height: 54,
                child: FilledButton(
                  style: FilledButton.styleFrom(backgroundColor: Colors.white, foregroundColor: kBrand, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16))),
                  onPressed: () => last ? widget.onDone() : _pc.nextPage(duration: const Duration(milliseconds: 300), curve: Curves.easeOut),
                  child: Text(last ? tr('ابدأ الآن', 'Get started') : tr('التالي', 'Next'), style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
                ),
              ),
            ),
          ]),
        ),
      ),
    );
  }
}

// ───────────────────────── الغلاف الرئيسي ─────────────────────────
class WebShell extends StatefulWidget {
  const WebShell({super.key});
  @override
  State<WebShell> createState() => _WebShellState();
}

class _WebShellState extends State<WebShell> {
  InAppWebViewController? _c;
  PullToRefreshController? _ptr;
  StreamSubscription<List<ConnectivityResult>>? _net;
  String? _ua;
  bool _uaReady = false;
  bool _failed = false;
  bool _ready = false;
  bool _canBack = false;
  double _progress = 0;
  String _title = 'Transparent TA';
  Color _pageBg = kBg;

  @override
  void initState() {
    super.initState();
    if (_mobile) {
      _ptr = PullToRefreshController(
        settings: PullToRefreshSettings(color: kBrand),
        onRefresh: () async {
          final c = _c;
          if (c == null) return;
          if (_failed) {
            _load();
          } else if (Platform.isAndroid) {
            await c.reload();
          } else {
            final u = await c.getUrl();
            await c.loadUrl(urlRequest: URLRequest(url: u ?? WebUri(_start)));
          }
        },
      );
    }
    _net = Connectivity().onConnectivityChanged.listen((r) {
      final online = !r.contains(ConnectivityResult.none);
      if (online && _failed) _load();
    });
    _initUa();
    Notifier.i.start(
      token: () async {
        final v = await _c?.evaluateJavascript(source: "localStorage.getItem('tta_token')");
        return v is String ? v : null;
      },
      base: () => _root,
      onTap: (p) => _load(p),
      onToken: () => _c?.evaluateJavascript(source: 'window.ttaFcmSync&&ttaFcmSync()'),
    );
    Downloads.i.addListener(_dlBadge);
  }

  static String _micState(PermissionStatus st) => st.isGranted ? 'granted' : (st.isPermanentlyDenied || st.isRestricted) ? 'permanent' : 'denied';

  void _dlBadge() {
    _c?.evaluateJavascript(source: 'window.ttaDlBadge&&ttaDlBadge(${Downloads.i.active})');
  }

  @override
  void dispose() {
    Downloads.i.removeListener(_dlBadge);
    _net?.cancel();
    super.dispose();
  }

  Future<void> _initUa() async {
    try {
      final d = await InAppWebViewController.getDefaultUserAgent();
      _ua = '$d TTAApp/1.0 ${Platform.operatingSystem}';
    } catch (_) {
      _ua = null;
    }
    await Mirrors.pick();
    if (mounted) setState(() => _uaReady = true);
  }

  Future<void> _load([String? path]) async {
    setState(() => _failed = false);
    await Mirrors.pick();                              // الأصلي أولاً إن عاد للعمل، وإلا أول احتياطي سليم
    _c?.loadUrl(urlRequest: URLRequest(url: WebUri(path == null ? _start : '$_root$path')));
  }

  bool _switching = false;

  /// عند فشل تحميل الصفحة الرئيسية (الخادم موقوف/لا يستجيب): يحوّل إلى أول خادم احتياطي سليم. يرجع true إن بدأ التحويل.
  Future<bool> _failover() async {
    if (_switching) return false;
    _switching = true;
    try {
      final cur = Mirrors.base;
      if (await Mirrors.healthy(cur)) return false;     // الخادم سليم والعطل في الصفحة/الشبكة: لا نحوّل
      final nb = await Mirrors.pick(skip: cur);
      if (nb == cur) return false;
      if (mounted) setState(() => _failed = false);
      _toast(tr('تعذّر الاتصال بالخادم الرئيسي، جارٍ التحويل إلى خادم بديل…', 'Main server unreachable, switching to a backup…'));
      _c?.loadUrl(urlRequest: URLRequest(url: WebUri(_start)));
      return true;
    } finally {
      Future.delayed(const Duration(seconds: 5), () => _switching = false);
    }
  }

  bool _internal(String h) => Mirrors.hosts.any((x) => h == x || h.endsWith('.$x'));

  Future<void> _open(Uri u) async {
    try {
      await launchUrl(u, mode: LaunchMode.externalApplication);
    } catch (_) {}
  }

  void _toast(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m), behavior: SnackBarBehavior.floating));
  }

  // ملف جاهز من الموقع (blob/data): يطلب الإذن ثم يحفظ ثم يفتح.
  Future<void> _save(List<dynamic> a) async {
    try {
      final it = await Downloads.i.saveBytes(base64Decode(a[0] as String), (a[1] as String?) ?? 'download', (a.length > 2 ? a[2] as String? : null) ?? '');
      _afterDownload(it);
    } catch (_) {
      _toast(tr('تعذّر حفظ الملف', 'Could not save the file'));
    }
  }

  void _afterDownload(DlItem it) {
    if (!mounted) return;
    if (it.state != DlState.done) {
      _toast(tr('تعذّر حفظ الملف', 'Could not save the file'));
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text('${tr('تم التنزيل', 'Downloaded')}: ${it.name}'),
      behavior: SnackBarBehavior.floating,
      action: SnackBarAction(label: tr('فتح', 'Open'), onPressed: () => Downloads.i.open(it)),
    ));
    Downloads.i.open(it);
  }

  Future<void> _download(DownloadStartRequest r) async {
    final u = r.url;
    if (u.scheme == 'blob' || u.scheme == 'data') {
      final url = jsonEncode(u.toString());
      final name = jsonEncode(r.suggestedFilename ?? 'download');
      await _c?.evaluateJavascript(source: '''
(async()=>{try{const r=await fetch($url);const b=await r.blob();const fr=new FileReader();
fr.onloadend=()=>window.flutter_inappwebview.callHandler('save',String(fr.result).split(',')[1]||'',$name,b.type);fr.readAsDataURL(b);}catch(e){}})();''');
    } else if ((u.scheme == 'http' || u.scheme == 'https') && _internal(u.host)) {
      // رابط داخلي: يُرسَل رمز الدخول (إن وُجد) كترويسة Bearer، ولا يُرسَل أبداً لمضيف خارجي.
      var h = <String, String>{};
      try {
        final tok = await _c?.evaluateJavascript(source: "localStorage.getItem('tta_token')");
        if (tok is String && tok.isNotEmpty) h = {'Authorization': 'Bearer $tok'};
      } catch (_) {}
      _toast(tr('بدأ التنزيل…', 'Download started…'));
      _afterDownload(await Downloads.i.fetch(Uri.parse(u.toString()), suggested: r.suggestedFilename, headers: h));
    } else {
      await _open(Uri.parse(u.toString()));
    }
  }

  bool _full = false;
  void _toggleFull() {
    if (!_mobile) return;
    setState(() => _full = !_full);
    SystemChrome.setEnabledSystemUIMode(_full ? SystemUiMode.immersiveSticky : SystemUiMode.edgeToEdge);
  }

  Future<void> _syncChrome() async {
    final c = _c;
    if (c == null) return;
    try {
      final t = await c.getTitle();
      final bgv = await c.evaluateJavascript(source: 'getComputedStyle(document.body).backgroundColor');
      final back = await c.canGoBack();
      Color? bg;
      final m = RegExp(r'(\d+)\D+(\d+)\D+(\d+)').firstMatch('${bgv ?? ''}');
      if (m != null) bg = Color.fromARGB(255, int.parse(m[1]!), int.parse(m[2]!), int.parse(m[3]!));
      if (!mounted) return;
      setState(() {
        _canBack = back;
        if (t != null && t.trim().isNotEmpty) _title = t.replaceAll(RegExp(r'\s*[—|-]\s*Transparent TA.*$'), '').trim();
        if (_title.isEmpty) _title = 'Transparent TA';
        if (bg != null) _pageBg = bg;
      });
    } catch (_) {}
  }

  Future<void> _back() async {
    final c = _c;
    if (c != null && !_failed && await c.canGoBack()) {
      await c.goBack();
    } else if (_mobile) {
      SystemNavigator.pop();
    }
  }

  void _menu(String v) {
    switch (v) {
      case 'home': _load();
      case 'learn': _load('/learn');
      case 'blog': _load('/blog');
      case 'reload': _failed ? _load() : _c?.reload();
      case 'share': Share.share(_root);
      case 'browser': _open(Uri.parse(_root));
      case 'privacy': _load('/privacy');
      case 'downloads': showDownloads(context, kAr);
      case 'full': _toggleFull();
    }
  }

  @override
  Widget build(BuildContext context) {
    final showSplash = !_uaReady || !_ready;
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) async {
        if (!didPop) await _back();
      },
      child: Scaffold(
        backgroundColor: _pageBg,
        body: Column(children: [
          _TopBar(title: _title, canBack: _canBack && !_failed, onBack: _back, onReload: () => _menu('reload'), onMenu: _menu),
          if (_ready && _progress < 1 && !_failed) LinearProgressIndicator(value: _progress, minHeight: 2.5, color: kBrand2, backgroundColor: Colors.transparent),
          Expanded(
            child: SafeArea(
              top: false,
              child: Stack(children: [
                if (_uaReady)
                  Positioned.fill(child: InAppWebView(
                    initialUrlRequest: URLRequest(url: WebUri(_start)),
                    initialSettings: InAppWebViewSettings(
                      userAgent: _ua,
                      javaScriptEnabled: true,
                      domStorageEnabled: true,
                      databaseEnabled: true,
                      useShouldOverrideUrlLoading: true,
                      useOnDownloadStart: true,
                      mediaPlaybackRequiresUserGesture: false,
                      allowsInlineMediaPlayback: true,
                      supportZoom: false,
                      transparentBackground: false,
                      javaScriptCanOpenWindowsAutomatically: true,
                      supportMultipleWindows: true,
                    ),
                    pullToRefreshController: _ptr,
                    onWebViewCreated: (c) {
                      _c = c;
                      c.addJavaScriptHandler(handlerName: 'save', callback: (a) => _save(a));
                      // حالة الميكروفون: granted | denied (لم يُطلب أو رُفض مرة) | permanent (رفض دائم → الإعدادات)
                      c.addJavaScriptHandler(handlerName: 'micStatus', callback: (a) async => _micState(await Permission.microphone.status));
                      c.addJavaScriptHandler(handlerName: 'micRequest', callback: (a) async => _micState(await Permission.microphone.request()));
                      c.addJavaScriptHandler(handlerName: 'openSettings', callback: (a) async => await openAppSettings());
                      c.addJavaScriptHandler(handlerName: 'fcmToken', callback: (a) => Notifier.i.fcmToken());
                      c.addJavaScriptHandler(handlerName: 'notifState', callback: (a) => Notifier.i.state());
                      c.addJavaScriptHandler(handlerName: 'enableNotifications', callback: (a) => Notifier.i.enable());
                      c.addJavaScriptHandler(handlerName: 'disableNotifications', callback: (a) => Notifier.i.disable());
                      c.addJavaScriptHandler(handlerName: 'downloads', callback: (a) { if (mounted) showDownloads(context, kAr); return null; });
                    },
                    shouldOverrideUrlLoading: (c, a) async {
                      final u = a.request.url;
                      if (u == null || !a.isForMainFrame) return NavigationActionPolicy.ALLOW;
                      final s = u.scheme;
                      if (s == 'http' || s == 'https') {
                        if (_internal(u.host)) return NavigationActionPolicy.ALLOW;
                        await _open(Uri.parse(u.toString()));
                        return NavigationActionPolicy.CANCEL;
                      }
                      if (const ['about', 'blob', 'data', 'file', 'javascript'].contains(s)) return NavigationActionPolicy.ALLOW;
                      await _open(Uri.parse(u.toString()));
                      return NavigationActionPolicy.CANCEL;
                    },
                    onCreateWindow: (c, a) async {
                      final u = a.request.url;
                      if (u != null) await _open(Uri.parse(u.toString()));
                      return true;
                    },
                    onDownloadStartRequest: (c, r) => _download(r),
                    onPermissionRequest: (c, r) async {
                      // نمنح الميكروفون فقط (لتسجيل الرسائل الصوتية) وبعد موافقة النظام؛ كل مورد آخر (كاميرا/موقع...) مرفوض
                      final only = r.resources.isNotEmpty && r.resources.every((x) => x == PermissionResourceType.MICROPHONE);
                      if (only) {
                        var st = await Permission.microphone.status;
                        if (!st.isGranted) st = await Permission.microphone.request();
                        if (st.isGranted) return PermissionResponse(resources: r.resources, action: PermissionResponseAction.GRANT);
                      }
                      return PermissionResponse(resources: r.resources, action: PermissionResponseAction.DENY);
                    },
                    onLoadStart: (c, u) => setState(() => _failed = false),
                    onProgressChanged: (c, p) => setState(() => _progress = p / 100),
                    onUpdateVisitedHistory: (c, u, r) => _syncChrome(),
                    onLoadStop: (c, u) async {
                      _ptr?.endRefreshing();
                      if (!_ready && mounted) setState(() => _ready = true);
                      await _syncChrome();
                    },
                    onReceivedError: (c, req, err) async {
                      _ptr?.endRefreshing();
                      if (req.isForMainFrame ?? true) {
                        if (await _failover()) return;
                        if (mounted) setState(() { _failed = true; _ready = true; });
                      }
                    },
                    onReceivedHttpError: (c, req, resp) async {
                      if ((req.isForMainFrame ?? false) && (resp.statusCode ?? 0) >= 500) await _failover();
                    },
                  )),
                if (_failed) Positioned.fill(child: _Offline(onRetry: _load)),
                if (showSplash && !_failed) const Positioned.fill(child: Splash()),
              ]),
            ),
          ),
        ]),
      ),
    );
  }
}

class _TopBar extends StatelessWidget {
  final String title;
  final bool canBack;
  final VoidCallback onBack, onReload;
  final void Function(String) onMenu;
  const _TopBar({required this.title, required this.canBack, required this.onBack, required this.onReload, required this.onMenu});

  @override
  Widget build(BuildContext context) {
    final top = MediaQuery.of(context).padding.top;
    return Container(
      padding: EdgeInsets.only(top: top),
      decoration: const BoxDecoration(
        gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF4C1D95), kBrand, kBrand2]),
        boxShadow: [BoxShadow(color: Color(0x33000000), blurRadius: 8, offset: Offset(0, 2))],
      ),
      child: SizedBox(
        height: 56,
        child: Row(children: [
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 200),
            child: canBack
                ? IconButton(key: const ValueKey('b'), onPressed: onBack, icon: Icon(kAr ? Icons.arrow_forward_rounded : Icons.arrow_back_rounded, color: Colors.white), tooltip: tr('رجوع', 'Back'))
                : Padding(
                    key: const ValueKey('l'),
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    child: ClipRRect(borderRadius: BorderRadius.circular(9), child: Image.asset('assets/icon.png', width: 32, height: 32)),
                  ),
          ),
          Expanded(child: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w800))),
          IconButton(onPressed: onReload, icon: const Icon(Icons.refresh_rounded, color: Colors.white), tooltip: tr('تحديث', 'Refresh')),
          PopupMenuButton<String>(
            icon: const Icon(Icons.more_vert_rounded, color: Colors.white),
            onSelected: onMenu,
            itemBuilder: (_) => [
              _mi('home', Icons.home_rounded, tr('الرئيسية', 'Home')),
              _mi('learn', Icons.school_rounded, tr('المركز التعليمي', 'Learning center')),
              _mi('blog', Icons.article_rounded, tr('المدونة', 'Blog')),
              _mi('share', Icons.share_rounded, tr('مشاركة التطبيق', 'Share the app')),
              _mi('browser', Icons.open_in_browser_rounded, tr('فتح في المتصفح', 'Open in browser')),
              _mi('downloads', Icons.download_rounded, tr('التنزيلات', 'Downloads')),
              if (Platform.isAndroid || Platform.isIOS) _mi('full', Icons.fullscreen_rounded, tr('ملء الشاشة', 'Full screen')),
              _mi('privacy', Icons.privacy_tip_rounded, tr('سياسة الخصوصية', 'Privacy policy')),
            ],
          ),
        ]),
      ),
    );
  }

  PopupMenuItem<String> _mi(String v, IconData i, String t) => PopupMenuItem(value: v, child: Row(children: [Icon(i, color: kBrand, size: 20), const SizedBox(width: 12), Text(t)]));
}

// ───────────────────────── شاشات مساعدة ─────────────────────────
class Splash extends StatefulWidget {
  const Splash({super.key});
  @override
  State<Splash> createState() => _SplashState();
}

class _SplashState extends State<Splash> with SingleTickerProviderStateMixin {
  late final AnimationController _a = AnimationController(vsync: this, duration: const Duration(milliseconds: 1400))..repeat(reverse: true);

  @override
  void dispose() {
    _a.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        decoration: const BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0xFF3B0764), kBrand, kBrand2])),
        child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
          ScaleTransition(
            scale: Tween(begin: 0.92, end: 1.06).animate(CurvedAnimation(parent: _a, curve: Curves.easeInOut)),
            child: Container(
              decoration: BoxDecoration(borderRadius: BorderRadius.circular(34), boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.35), blurRadius: 40, offset: const Offset(0, 16))]),
              child: ClipRRect(borderRadius: BorderRadius.circular(34), child: Image.asset('assets/icon.png', width: 120, height: 120)),
            ),
          ),
          const SizedBox(height: 26),
          const Text('Transparent TA', style: TextStyle(color: Colors.white, fontSize: 26, fontWeight: FontWeight.w800, letterSpacing: 0.4)),
          const SizedBox(height: 6),
          Text(tr('تحضير المعيد الشفاف', 'Transparent attendance'), style: const TextStyle(color: Colors.white70, fontSize: 15)),
          const SizedBox(height: 30),
          const SizedBox(width: 26, height: 26, child: CircularProgressIndicator(strokeWidth: 3, color: Colors.white)),
        ]),
      );
}

class _Offline extends StatelessWidget {
  final VoidCallback onRetry;
  const _Offline({required this.onRetry});
  @override
  Widget build(BuildContext context) => Container(
        color: kBg,
        width: double.infinity,
        padding: const EdgeInsets.all(28),
        child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
          Container(
            width: 110, height: 110,
            decoration: BoxDecoration(color: kBrand.withValues(alpha: 0.1), shape: BoxShape.circle),
            child: const Icon(Icons.wifi_off_rounded, size: 54, color: kBrand),
          ),
          const SizedBox(height: 20),
          Text(tr('لا يوجد اتصال بالإنترنت', 'No internet connection'), style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w800, color: kInk)),
          const SizedBox(height: 8),
          Text(tr('سنعيد المحاولة تلقائياً عند عودة الشبكة.', 'We will retry automatically when you are back online.'), textAlign: TextAlign.center, style: const TextStyle(color: Color(0xFF6B5B8A), height: 1.6)),
          const SizedBox(height: 22),
          FilledButton.icon(onPressed: onRetry, icon: const Icon(Icons.refresh_rounded), label: Text(tr('إعادة المحاولة', 'Retry')), style: FilledButton.styleFrom(backgroundColor: kBrand, padding: const EdgeInsets.symmetric(horizontal: 26, vertical: 14))),
        ]),
      );
}

/// لينكس: لا يوجد WebView مدعوم؛ نفتح الموقع في المتصفح (أو يُثبَّت كـ PWA من Chrome).
class LinuxShell extends StatefulWidget {
  const LinuxShell({super.key});
  @override
  State<LinuxShell> createState() => _LinuxShellState();
}

class _LinuxShellState extends State<LinuxShell> {
  @override
  void initState() {
    super.initState();
    launchUrl(Uri.parse(_start), mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        body: Center(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            ClipRRect(borderRadius: BorderRadius.circular(28), child: Image.asset('assets/icon.png', width: 96, height: 96)),
            const SizedBox(height: 16),
            FilledButton(onPressed: () => launchUrl(Uri.parse(_start), mode: LaunchMode.externalApplication), style: FilledButton.styleFrom(backgroundColor: kBrand), child: Text(tr('فتح الموقع', 'Open site'))),
          ]),
        ),
      );
}
