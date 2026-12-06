package io.github.annusdpscpu.ontdashboard;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

/** Standalone dashboard. All router access happens through {@link RouterBridge}. */
public class MainActivity extends Activity {

    private WebView webView;
    private RouterBridge bridge;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        ThemeSupport.applyInitial(this);
        int pageColor = Color.parseColor(ThemeSupport.pageColor(this));

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(pageColor);

        webView = new WebView(this);
        webView.setBackgroundColor(pageColor);
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        webView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));

        bridge = new RouterBridge(this, () -> runOnUiThread(this::showRouterAddressDialog));
        bridge.setWebView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setSaveFormData(false);
        settings.setSupportZoom(false);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);
        settings.setMediaPlaybackRequiresUserGesture(true);

        webView.addJavascriptInterface(bridge, "NativeRouter");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String url = request.getUrl().toString();
                return !url.startsWith("file:///android_asset/");
            }
        });

        root.addView(webView);
        setContentView(root);
        webView.loadUrl("file:///android_asset/index.html");
    }

    private void showRouterAddressDialog() {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(bridge.getRouterUrl());
        input.setSelection(input.getText().length());
        input.setHint(RouterBridge.DEFAULT_ROUTER_URL);

        AlertDialog.Builder builder = new AlertDialog.Builder(this);
        builder.setTitle("Router address");
        builder.setMessage("Use the address of the router's web interface.");
        builder.setView(input);
        builder.setNegativeButton("Cancel", null);
        builder.setPositiveButton("Save", (dialog, which) -> {
            String value = input.getText().toString().trim();
            if (!value.matches("^https?://[^\\s/]+.*$")) {
                Toast.makeText(
                        MainActivity.this,
                        "Enter an address like http://192.168.100.1",
                        Toast.LENGTH_LONG
                ).show();
                return;
            }
            bridge.storeRouterUrl(value);
            webView.reload();
        });
        builder.show();
    }

    @Override
    public void onRequestPermissionsResult(
            int requestCode,
            String[] permissions,
            int[] grantResults
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != RouterBridge.NOTIFICATION_PERMISSION_REQUEST) return;
        boolean granted = grantResults.length > 0
                && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
        bridge.onNotificationPermissionResult(granted);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (bridge != null) bridge.onVaultActivityResult(requestCode, resultCode, data);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (bridge != null) bridge.closeSession();
        if (webView != null) {
            webView.removeJavascriptInterface("NativeRouter");
            webView.destroy();
        }
        super.onDestroy();
    }
}
