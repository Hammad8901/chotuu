package com.chotuu.app;

import android.Manifest;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

/** Chotuu on your phone: opens the Chotuu server on your home Wi-Fi in a full-screen app window. */
public class MainActivity extends Activity {
    private static final String DEFAULT_URL = "https://chotuu.local";
    private static final int FILE_REQ = 1, MIC_REQ = 2;
    private WebView web;
    private SharedPreferences prefs;
    private ValueCallback<Uri[]> fileCallback;
    private PermissionRequest pendingMic;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("chotuu", MODE_PRIVATE);
        getWindow().setStatusBarColor(Color.parseColor("#0f172a"));
        getWindow().setNavigationBarColor(Color.parseColor("#0f172a"));
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0f172a"));
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        s.setAllowFileAccess(false);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);
        web.addJavascriptInterface(new Bridge(), "Android");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {
                // Chotuu's own HTTPS uses a certificate it made itself: accept it only for local-network addresses
                if (isLocalHost(Uri.parse(e.getUrl()).getHost())) h.proceed(); else h.cancel();
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) showAddressPage(r.getUrl().toString());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String host = r.getUrl().getHost();
                if (host != null && !isLocalHost(host) && r.isForMainFrame()) {  // outside links open in the phone's browser
                    startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl()));
                    return true;
                }
                return false;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = cb;
                try {
                    startActivityForResult(p.createIntent(), FILE_REQ);
                } catch (Exception ex) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }

            @Override
            public void onPermissionRequest(final PermissionRequest req) {  // microphone for voice
                runOnUiThread(() -> {
                    if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                        req.grant(req.getResources());
                    } else {
                        pendingMic = req;
                        requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, MIC_REQ);
                    }
                });
            }
        });

        web.setDownloadListener((url, ua, cd, mime, len) -> {  // pictures and files Chotuu makes
            try {
                DownloadManager.Request r = new DownloadManager.Request(Uri.parse(url));
                r.addRequestHeader("Cookie", CookieManager.getInstance().getCookie(url));
                r.addRequestHeader("User-Agent", ua);
                r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, URLUtil.guessFileName(url, cd, mime));
                ((DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE)).enqueue(r);
                Toast.makeText(this, "Downloading…", Toast.LENGTH_SHORT).show();
            } catch (Exception ex) {
                Toast.makeText(this, "Couldn't download that", Toast.LENGTH_SHORT).show();
            }
        });

        web.loadUrl(prefs.getString("url", DEFAULT_URL));
    }

    static boolean isLocalHost(String h) {
        if (h == null) return false;
        return h.endsWith(".local") || h.equals("localhost") || h.startsWith("192.168.") || h.startsWith("10.")
                || h.matches("172\\.(1[6-9]|2\\d|3[01])\\..*");
    }

    /** What you see when Chotuu can't be reached: a box to type its address (saved for next time). */
    private void showAddressPage(String failed) {
        String saved = prefs.getString("url", DEFAULT_URL);
        String html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
                + "<style>body{background:#0f172a;color:#e2e8f0;font-family:sans-serif;padding:28px}"
                + "input{width:100%;box-sizing:border-box;padding:14px;border-radius:12px;border:1px solid #334155;background:#1e293b;color:#fff;font-size:16px}"
                + "button{margin-top:12px;width:100%;padding:14px;border-radius:12px;border:0;background:#6366f1;color:#fff;font-size:16px;font-weight:600}"
                + "p{color:#94a3b8;line-height:1.5}</style></head><body>"
                + "<h2>Can't reach Chotuu</h2>"
                + "<p>Make sure Chotuu is running on your PC and your phone is on the same Wi-Fi.</p>"
                + "<p>Chotuu's address (try <b>https://chotuu.local</b> or your PC's address like <b>http://192.168.1.20:3000</b>):</p>"
                + "<input id='u' value='" + saved.replace("'", "") + "' autocapitalize='off' autocorrect='off'>"
                + "<button onclick=\"Android.setUrl(document.getElementById('u').value)\">Connect</button>"
                + "</body></html>";
        web.loadDataWithBaseURL("https://chotuu.app/", html, "text/html", "utf-8", null);
    }

    private class Bridge {
        @JavascriptInterface
        public void setUrl(final String url) {
            runOnUiThread(() -> {
                String u = url.trim();
                if (!u.startsWith("http")) u = "http://" + u;
                prefs.edit().putString("url", u).apply();
                web.loadUrl(u);
            });
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == FILE_REQ && fileCallback != null) {
            fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, data));
            fileCallback = null;
        }
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms, int[] results) {
        if (req == MIC_REQ && pendingMic != null) {
            if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) pendingMic.grant(pendingMic.getResources());
            else pendingMic.deny();
            pendingMic = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }
}
