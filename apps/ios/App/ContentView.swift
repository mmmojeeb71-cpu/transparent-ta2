import SwiftUI
import WebKit

struct ContentView: View {
    var body: some View { WebContainer() }
}

struct WebContainer: UIViewRepresentable {
    static let base: String = (Bundle.main.object(forInfoDictionaryKey: "APP_URL") as? String ?? "https://transparent-ta2.onrender.com").trimmingCharacters(in: CharacterSet(charactersIn: "/"))

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.allowsInlineMediaPlayback = true
        cfg.websiteDataStore = .default()
        cfg.applicationNameForUserAgent = "TTAApp/1.0 iOS"
        let wv = WKWebView(frame: .zero, configuration: cfg)
        wv.navigationDelegate = context.coordinator
        wv.uiDelegate = context.coordinator
        wv.allowsBackForwardNavigationGestures = true
        wv.scrollView.contentInsetAdjustmentBehavior = .automatic
        let rc = UIRefreshControl()
        rc.addTarget(context.coordinator, action: #selector(Coordinator.refresh(_:)), for: .valueChanged)
        wv.scrollView.refreshControl = rc
        context.coordinator.web = wv
        context.coordinator.start()
        return wv
    }
    func updateUIView(_ uiView: WKWebView, context: Context) {}

    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        weak var web: WKWebView?
        var failed = false
        var host: String { URL(string: WebContainer.base)?.host ?? "" }

        func start() {
            failed = false
            if let u = URL(string: WebContainer.base + "/welcome?source=app") { web?.load(URLRequest(url: u)) }
        }
        @objc func refresh(_ rc: UIRefreshControl) {
            if failed || web?.url == nil { start() } else { web?.reload() }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { rc.endRefreshing() }
        }
        func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let u = a.request.url else { decisionHandler(.cancel); return }
            if u.scheme == "about" || u.scheme == "blob" || u.scheme == "data" { decisionHandler(.allow); return }
            if u.scheme == "http" || u.scheme == "https" {
                if let h = u.host, h == host || h.hasSuffix("." + host) { decisionHandler(.allow); return }
                if a.navigationType == .linkActivated || a.targetFrame == nil { UIApplication.shared.open(u); decisionHandler(.cancel); return }
                decisionHandler(.allow); return
            }
            UIApplication.shared.open(u); decisionHandler(.cancel)
        }
        func webView(_ w: WKWebView, didFinish n: WKNavigation!) { w.scrollView.refreshControl?.endRefreshing() }
        func webView(_ w: WKWebView, didFail n: WKNavigation!, withError e: Error) { offline(w) }
        func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { offline(w) }
        func offline(_ w: WKWebView) {
            failed = true
            let html = """
            <html dir="rtl"><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0;min-height:100vh;display:grid;place-items:center;font-family:-apple-system,sans-serif;background:#faf7ff;color:#2e1065;text-align:center;padding:24px}p{color:#6b5b8a;line-height:1.7}a{display:inline-block;background:#6B21A8;color:#fff;border-radius:14px;padding:14px 28px;text-decoration:none;font-weight:700}</style></head><body><div><h2>لا يوجد اتصال بالإنترنت</h2><p>تحقق من الشبكة ثم أعد المحاولة.<br>No internet connection.</p><a href="\(WebContainer.base)/welcome?source=app">إعادة المحاولة · Retry</a></div></body></html>
            """
            w.loadHTMLString(html, baseURL: URL(string: WebContainer.base))
        }
        func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures f: WKWindowFeatures) -> WKWebView? {
            if let u = a.request.url { UIApplication.shared.open(u) }
            return nil
        }
    }
}
