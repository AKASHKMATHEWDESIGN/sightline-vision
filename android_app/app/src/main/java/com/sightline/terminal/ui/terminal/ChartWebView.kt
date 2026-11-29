package com.sightline.terminal.ui.terminal

import android.annotation.SuppressLint
import android.graphics.Color
import android.os.Handler
import android.os.Looper
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView
import org.json.JSONObject

/** JS -> Kotlin bridge for the lightweight-charts page. */
class ChartBridge(private val onReady: () -> Unit, private val onPin: (String) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    @JavascriptInterface fun onReady() = main.post(onReady).let { }
    @JavascriptInterface fun onPinClick(json: String) = main.post { onPin(json) }.let { }
}

/**
 * TradingView Lightweight Charts (bundled locally in assets, no network) inside a WebView.
 * Candles, volume, EMA/Bollinger overlays, the ML forecast cone and event/weather pins are
 * pushed as one JSON payload; overlay toggles call into the page without reloading it.
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun ChartWebView(
    payload: String?,
    overlays: Map<String, Boolean>,
    onPin: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    var ready by remember { mutableStateOf(false) }
    var web by remember { mutableStateOf<WebView?>(null) }
    AndroidView(
        modifier = modifier,
        factory = { ctx ->
            WebView(ctx).apply {
                setBackgroundColor(Color.parseColor("#090D16"))
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = false
                settings.allowFileAccess = true          // only file:///android_asset/chart/*
                settings.allowContentAccess = false
                settings.setSupportZoom(false)
                isVerticalScrollBarEnabled = false
                webViewClient = WebViewClient()
                addJavascriptInterface(ChartBridge({ ready = true }, onPin), "Android")
                loadUrl("file:///android_asset/chart/index.html")
                web = this
            }
        },
    )
    LaunchedEffect(ready, payload) {
        if (ready && payload != null) web?.evaluateJavascript("render(${JSONObject.quote(payload)})", null)
    }
    LaunchedEffect(ready, overlays) {
        if (ready) overlays.forEach { (k, on) -> web?.evaluateJavascript("setOverlay('$k', $on)", null) }
    }
    DisposableEffect(Unit) { onDispose { web?.destroy() } }
}
