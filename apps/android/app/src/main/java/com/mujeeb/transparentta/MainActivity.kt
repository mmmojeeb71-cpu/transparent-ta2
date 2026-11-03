package com.mujeeb.transparentta

import android.Manifest
import android.annotation.SuppressLint
import android.app.DownloadManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.ConnectivityManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import android.util.Base64
import android.webkit.*
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout
import java.io.File
import java.io.FileOutputStream
import java.net.URI

/** غلاف WebView يفتح الموقع كما هو. يتصل مباشرة بـ BuildConfig.APP_URL عند أول تشغيل. */
class MainActivity : AppCompatActivity() {
    private lateinit var web: WebView
    private lateinit var swipe: SwipeRefreshLayout
    private var fileCb: ValueCallback<Array<Uri>>? = null
    private val home = BuildConfig.APP_URL.trimEnd('/')
    private val host = URI(home).host ?: ""
    private var failed = false

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        web = WebView(this)
        swipe = SwipeRefreshLayout(this).apply { addView(web); setColorSchemeResources(R.color.brand); setOnRefreshListener { reload() } }
        setContentView(swipe)
        with(web.settings) {
            javaScriptEnabled = true; domStorageEnabled = true; databaseEnabled = true
            allowFileAccess = false; allowContentAccess = true
            mediaPlaybackRequiresUserGesture = false
            setSupportZoom(false); builtInZoomControls = false
            userAgentString = userAgentString + " TTAApp/1.0 Android"
            cacheMode = WebSettings.LOAD_DEFAULT
        }
        CookieManager.getInstance().setAcceptCookie(true)
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true)
        web.addJavascriptInterface(Bridge(), "TTANative")
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest): Boolean {
                val u = r.url
                if (u.scheme == "app" && u.host == "retry") { failed = false; web.loadUrl(home + "/welcome?source=app"); return true }
                if (u.scheme == "http" || u.scheme == "https") {
                    if (u.host == host || u.host?.endsWith(".$host") == true || u.host?.endsWith("google.com") == true && u.path?.startsWith("/recaptcha") == true) return false
                    open(u); return true
                }
                open(u); return true
            }
            override fun onPageStarted(v: WebView, url: String?, f: Bitmap?) { failed = false }
            override fun onPageFinished(v: WebView, url: String?) { swipe.isRefreshing = false }
            override fun onReceivedError(v: WebView, r: WebResourceRequest, e: WebResourceError) {
                if (r.isForMainFrame) { failed = true; swipe.isRefreshing = false; v.loadUrl("file:///android_asset/offline.html") }
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(w: WebView, cb: ValueCallback<Array<Uri>>, p: FileChooserParams): Boolean {
                fileCb?.onReceiveValue(null); fileCb = cb
                return try { startActivityForResult(p.createIntent(), 77); true } catch (e: Exception) { fileCb = null; false }
            }
            override fun onPermissionRequest(r: PermissionRequest) {
                if (r.resources.contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE) &&
                    ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                    ActivityCompat.requestPermissions(this@MainActivity, arrayOf(Manifest.permission.CAMERA), 78)
                    r.deny()
                } else r.grant(r.resources)
            }
        }
        web.setDownloadListener { url, ua, cd, mime, _ -> download(url, ua, cd, mime) }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { if (web.canGoBack() && !failed) web.goBack() else finish() }
        })
        if (b != null) web.restoreState(b) else web.loadUrl(if (online()) home + "/welcome?source=app" else "file:///android_asset/offline.html")
    }

    private fun reload() { if (failed || web.url?.startsWith("file:") == true) web.loadUrl(home + "/welcome?source=app") else web.reload() }
    private fun online(): Boolean { val c = getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager; return c.activeNetworkInfo?.isConnected == true }
    private fun open(u: Uri) { try { startActivity(Intent(Intent.ACTION_VIEW, u)) } catch (_: Exception) {} }

    private fun download(url: String, ua: String?, cd: String?, mime: String?) {
        if (url.startsWith("blob:") || url.startsWith("data:")) { web.evaluateJavascript(blobJs(url, URLUtil.guessFileName(url, cd, mime)), null); return }
        try {
            val r = DownloadManager.Request(Uri.parse(url))
            r.setMimeType(mime); r.addRequestHeader("User-Agent", ua)
            CookieManager.getInstance().getCookie(url)?.let { r.addRequestHeader("Cookie", it) }
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, URLUtil.guessFileName(url, cd, mime))
            (getSystemService(DOWNLOAD_SERVICE) as DownloadManager).enqueue(r)
            Toast.makeText(this, R.string.downloading, Toast.LENGTH_SHORT).show()
        } catch (e: Exception) { open(Uri.parse(url)) }
    }

    private fun blobJs(u: String, name: String) = """(function(){var x=new XMLHttpRequest();x.open('GET','$u',true);x.responseType='blob';
x.onload=function(){var r=new FileReader();r.onloadend=function(){TTANative.save(r.result.split(',')[1]||'','${name.replace("'", "")}',x.response.type||'application/octet-stream');};r.readAsDataURL(x.response);};x.send();})();"""

    inner class Bridge {
        @JavascriptInterface fun isApp() = true
        @JavascriptInterface fun save(b64: String, name: String, mime: String) {
            val data = Base64.decode(b64, Base64.DEFAULT)
            try {
                if (Build.VERSION.SDK_INT >= 29) {
                    val v = ContentValues().apply { put(MediaStore.Downloads.DISPLAY_NAME, name); put(MediaStore.Downloads.MIME_TYPE, mime); put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS) }
                    val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v)!!
                    contentResolver.openOutputStream(uri)!!.use { it.write(data) }
                } else {
                    val d = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS); d.mkdirs()
                    FileOutputStream(File(d, name)).use { it.write(data) }
                }
                runOnUiThread { Toast.makeText(this@MainActivity, R.string.saved, Toast.LENGTH_LONG).show() }
            } catch (e: Exception) { runOnUiThread { Toast.makeText(this@MainActivity, e.message ?: "error", Toast.LENGTH_LONG).show() } }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(rc: Int, res: Int, data: Intent?) {
        if (rc == 77) { fileCb?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, data)); fileCb = null } else super.onActivityResult(rc, res, data)
    }
    override fun onSaveInstanceState(o: Bundle) { super.onSaveInstanceState(o); web.saveState(o) }
    override fun onPause() { CookieManager.getInstance().flush(); super.onPause() }
    override fun onDestroy() { web.destroy(); super.onDestroy() }
}
