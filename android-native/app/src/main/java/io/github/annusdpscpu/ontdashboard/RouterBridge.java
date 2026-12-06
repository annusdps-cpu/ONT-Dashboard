package io.github.annusdpscpu.ontdashboard;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.RouteInfo;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.widget.Toast;

import java.net.InetAddress;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;

/**
 * The JavaScript bridge used by the bundled dashboard. It exposes a small,
 * fixed set of operations instead of a local HTTP server. Router credentials
 * are only kept in memory for the lifetime of the router session.
 */
public final class RouterBridge {

    static final String PREFS_NAME = "ont_dashboard";
    static final String KEY_ROUTER_URL = "router_url";
    static final String DEFAULT_ROUTER_URL = "http://192.168.100.1";

    private static final long IDLE_TIMEOUT_MS = 30L * 60L * 1000L;
    private static final long LOGIN_WINDOW_MS = 60L * 1000L;
    private static final int MAX_LOGIN_FAILURES = 3;

    static final int NOTIFICATION_PERMISSION_REQUEST = 4101;

    private final Activity activity;
    private final Context context;
    private final SharedPreferences prefs;
    private final Object lock = new Object();
    private final Runnable openSettings;

    private WebView webView;
    private VaultManager vaultManager;
    private RouterClient client;
    private long createdAt;
    private long lastUsed;
    private int loginFailures;
    private long firstLoginFailure;

    RouterBridge(Activity activity, Runnable openSettings) {
        this.activity = activity;
        this.context = activity.getApplicationContext();
        this.prefs = this.context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        this.openSettings = openSettings;
    }

    void setWebView(WebView webView) {
        this.webView = webView;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            this.vaultManager = new VaultManager(activity, webView);
        }
    }

    String getRouterUrl() {
        String value = prefs.getString(KEY_ROUTER_URL, DEFAULT_ROUTER_URL);
        return value == null || value.trim().isEmpty() ? DEFAULT_ROUTER_URL : value.trim();
    }

    void storeRouterUrl(String value) {
        String normalized = normalizeRouterUrl(value);
        if (normalized.isEmpty()) return;
        synchronized (lock) {
            closeSession();
            prefs.edit().putString(KEY_ROUTER_URL, normalized).apply();
            if (vaultManager != null) vaultManager.forgetSilently();
        }
    }

    void closeSession() {
        if (client != null) {
            client.close();
            client = null;
        }
        username = "";
        sessionPassword = "";
        createdAt = 0L;
        lastUsed = 0L;
    }

    private String username = "";
    private String sessionPassword = "";

    // ------------------------------------------------------------------
    // JavaScript API
    // ------------------------------------------------------------------

    @JavascriptInterface
    public String session() {
        synchronized (lock) {
            expireIfNeeded();
            return Json.stringify(RouterClient.map("ok", true, "data", sessionData()));
        }
    }

    @JavascriptInterface
    public String isDemo() {
        return "false";
    }

    @JavascriptInterface
    public String initialTheme() {
        String preference = ThemeSupport.readPreference(context);
        String theme = ThemeSupport.resolveTheme(context, preference);
        return ok(RouterClient.map(
                "preference", preference,
                "theme", theme,
                "color", ThemeSupport.colorFor(theme)
        ));
    }

    @JavascriptInterface
    public void setTheme(String preference, String theme, String color) {
        activity.runOnUiThread(
                () -> ThemeSupport.apply(activity, preference, theme, color)
        );
    }

    @JavascriptInterface
    public void openRouterSettings() {
        if (openSettings != null) activity.runOnUiThread(openSettings);
    }

    @JavascriptInterface
    public String suggestRouterUrl() {
        String suggestion = "";
        try {
            ConnectivityManager manager = (ConnectivityManager) context.getSystemService(
                    Context.CONNECTIVITY_SERVICE
            );
            if (manager != null) {
                LinkProperties properties = manager.getLinkProperties(
                        manager.getActiveNetwork()
                );
                if (properties != null) {
                    for (RouteInfo route : properties.getRoutes()) {
                        if (!route.isDefaultRoute()) continue;
                        InetAddress gateway = route.getGateway();
                        if (gateway == null
                                || gateway.isAnyLocalAddress()
                                || gateway.isLoopbackAddress()) {
                            continue;
                        }
                        String host = gateway.getHostAddress();
                        if (host != null && host.indexOf(':') < 0) {
                            suggestion = "http://" + host;
                            break;
                        }
                    }
                }
            }
        } catch (Exception exc) {
            // The dashboard keeps the manual address when detection is unavailable.
        }
        return ok(RouterClient.map(
                "router_url", suggestion,
                "current", getRouterUrl()
        ));
    }

    @JavascriptInterface
    public String setRouterUrl(String value) {
        String normalized = normalizeRouterUrl(value);
        if (normalized.isEmpty()) {
            return error(
                    "Use an http:// or https:// address, for example "
                            + "http://192.168.100.1",
                    400,
                    "validation_error"
            );
        }
        synchronized (lock) {
            closeSession();
            prefs.edit().putString(KEY_ROUTER_URL, normalized).apply();
            if (vaultManager != null) vaultManager.forgetSilently();
            return ok(RouterClient.map(
                    "router_url", normalized,
                    "signed_out", true
            ));
        }
    }

    @JavascriptInterface
    public void openRouterWeb() {
        String url = getRouterUrl();
        if (!url.startsWith("http://") && !url.startsWith("https://")) {
            return;
        }
        activity.runOnUiThread(() -> {
            try {
                Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                activity.startActivity(intent);
            } catch (Exception exc) {
                Toast.makeText(
                        activity,
                        "No browser is available to open the router interface.",
                        Toast.LENGTH_LONG
                ).show();
            }
        });
    }

    // ------------------------------------------------------------------
    // Notifications
    // ------------------------------------------------------------------

    @JavascriptInterface
    public String notificationStatus() {
        NotificationManager manager = (NotificationManager) context.getSystemService(
                Context.NOTIFICATION_SERVICE
        );
        boolean enabled = manager != null && manager.areNotificationsEnabled();
        boolean permission = Build.VERSION.SDK_INT < 33
                || activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                == PackageManager.PERMISSION_GRANTED;
        boolean granted = enabled && permission;
        boolean canAsk = Build.VERSION.SDK_INT >= 33 && !permission;
        return ok(RouterClient.map(
                "supported", true,
                "granted", granted,
                "canAsk", canAsk
        ));
    }

    @JavascriptInterface
    public void requestNotifications() {
        activity.runOnUiThread(() -> {
            if (Build.VERSION.SDK_INT >= 33
                    && activity.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                activity.requestPermissions(
                        new String[]{Manifest.permission.POST_NOTIFICATIONS},
                        NOTIFICATION_PERMISSION_REQUEST
                );
                return;
            }
            onNotificationPermissionResult(notificationsEnabled());
        });
    }

    public void onNotificationPermissionResult(boolean granted) {
        if (webView == null) return;
        webView.post(() -> webView.evaluateJavascript(
                "window.__ontNotificationResult(" + granted + ")",
                null
        ));
    }

    @JavascriptInterface
    public void openNotificationSettings() {
        activity.runOnUiThread(() -> {
            try {
                Intent intent;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    intent = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
                    intent.putExtra(Settings.EXTRA_APP_PACKAGE, context.getPackageName());
                } else {
                    intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                    intent.setData(Uri.parse("package:" + context.getPackageName()));
                }
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                activity.startActivity(intent);
            } catch (Exception exc) {
                Toast.makeText(
                        activity,
                        "Open Android Settings → Apps → ONT Dashboard → Notifications.",
                        Toast.LENGTH_LONG
                ).show();
            }
        });
    }

    @JavascriptInterface
    public void scheduleRestartNotification(int delaySeconds) {
        RestartNotifier.schedule(context, Math.max(0, delaySeconds) * 1000L);
    }

    @JavascriptInterface
    public void cancelRestartNotification() {
        RestartNotifier.cancel(context);
    }

    @JavascriptInterface
    public void notifyRestart() {
        // The WebView called us exactly at the notification mark. Drop the
        // backup alarm and post now, so a paused timer cannot post twice.
        RestartNotifier.cancel(context);
        RestartNotifier.post(context);
    }

    private boolean notificationsEnabled() {
        return RestartNotifier.notificationsEnabled(context);
    }

    // ------------------------------------------------------------------
    // Encrypted biometric vault
    // ------------------------------------------------------------------

    @JavascriptInterface
    public String vaultStatus() {
        if (vaultManager == null) {
            return ok(RouterClient.map(
                    "available", false,
                    "enrolled", false,
                    "saved", false,
                    "label", ""
            ));
        }
        return ok(vaultManager.status());
    }

    @JavascriptInterface
    public void vaultSave(String requestId, String username, String password) {
        if (vaultManager == null) {
            vaultUnavailable(requestId);
            return;
        }
        vaultManager.save(requestId, username, password);
    }

    @JavascriptInterface
    public void vaultSaveCurrent(String requestId) {
        if (vaultManager == null) {
            vaultUnavailable(requestId);
            return;
        }
        String currentUser;
        String currentPassword;
        synchronized (lock) {
            expireIfNeeded();
            if (client == null || sessionPassword.isEmpty()) {
                vaultError(
                        requestId,
                        "Sign in with the router password before enabling biometric unlock."
                );
                return;
            }
            currentUser = username;
            currentPassword = sessionPassword;
        }
        vaultManager.save(requestId, currentUser, currentPassword);
    }

    @JavascriptInterface
    public void vaultUnlock(String requestId) {
        if (vaultManager == null) {
            vaultUnavailable(requestId);
            return;
        }
        vaultManager.unlock(requestId);
    }

    @JavascriptInterface
    public void vaultAuthorize(String requestId) {
        if (vaultManager == null) {
            vaultUnavailable(requestId);
            return;
        }
        vaultManager.authorize(requestId);
    }

    @JavascriptInterface
    public void vaultForget() {
        if (vaultManager != null) vaultManager.forget();
    }

    void onVaultActivityResult(int requestCode, int resultCode, Intent data) {
        if (vaultManager != null) {
            vaultManager.onActivityResult(requestCode, resultCode, data);
        }
    }

    private void vaultUnavailable(String requestId) {
        vaultError(requestId, "Biometric unlock is not available on this phone.");
    }

    private void vaultError(String requestId, String message) {
        if (webView == null) return;
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("ok", false);
        payload.put("error", message);
        payload.put("code", "vault_error");
        String script = "window.__ontVaultResult("
                + Json.stringify(requestId == null ? "" : requestId)
                + ","
                + Json.stringify(payload)
                + ")";
        webView.post(() -> webView.evaluateJavascript(script, null));
    }

    @JavascriptInterface
    public String clearAppData() {
        synchronized (lock) {
            closeSession();
            if (vaultManager != null) vaultManager.forgetSilently();
            prefs.edit().clear().apply();
            return ok(RouterClient.map(
                    "router_url", DEFAULT_ROUTER_URL,
                    "signed_out", true
            ));
        }
    }

    @JavascriptInterface
    public String login(String username, String password) {
        synchronized (lock) {
            long now = System.currentTimeMillis();
            if (loginFailures >= MAX_LOGIN_FAILURES
                    && now - firstLoginFailure < LOGIN_WINDOW_MS) {
                long wait = Math.max(
                        1L,
                        (LOGIN_WINDOW_MS - (now - firstLoginFailure) + 999L) / 1000L
                );
                return error(
                        "Too many failed sign-in attempts. Wait about " + wait
                                + " seconds before trying again.",
                        429,
                        "login_throttled"
                );
            }

            RouterClient candidate = null;
            try {
                candidate = new RouterClient(getRouterUrl(), 12);
                candidate.login(username, password);
                closeSession();
                client = candidate;
                createdAt = candidate.getCreatedAt();
                lastUsed = candidate.getLastUsed();
                this.username = candidate.getUsername();
                // Kept only in memory so the biometric vault can be enabled
                // with a single toggle while this session is active.
                this.sessionPassword = password;
                loginFailures = 0;
                firstLoginFailure = 0L;
                return Json.stringify(RouterClient.map("ok", true, "data", sessionData()));
            } catch (RouterClient.AuthException exc) {
                if (candidate != null) candidate.close();
                recordLoginFailure(now);
                return error(exc.getMessage(), 401, "auth_failed");
            } catch (RouterClient.SessionExpiredException exc) {
                if (candidate != null) candidate.close();
                recordLoginFailure(now);
                return error(exc.getMessage(), 401, "auth_failed");
            } catch (RouterClient.RouterException exc) {
                if (candidate != null) candidate.close();
                return error(exc.getMessage(), 502, "router_unreachable");
            } catch (Exception exc) {
                if (candidate != null) candidate.close();
                return error("Something went wrong while signing in. Try again.", 500, "internal_error");
            }
        }
    }

    @JavascriptInterface
    public String logout() {
        synchronized (lock) {
            closeSession();
            return Json.stringify(RouterClient.map(
                    "ok", true, "data", RouterClient.map("authenticated", false)
            ));
        }
    }

    @JavascriptInterface
    public String overview() {
        synchronized (lock) {
            try {
                ensureSession();
                Map<String, Object> system = client.getSystemInfo();
                List<Map<String, Object>> devices = client.getDevices();
                List<Map<String, Object>> wifi = client.getWifi();
                Map<String, Object> filters = client.getMacFilters();
                lastUsed = System.currentTimeMillis();
                Map<String, Object> data = new LinkedHashMap<>();
                data.put("system", system);
                data.put("devices", devices);
                data.put("wifi", wifi);
                data.put("filters", filters);
                data.put("counts", counts(devices));
                data.put("session", sessionInfo());
                data.put("fetched_at", nowIso());
                return ok(data);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String devices() {
        synchronized (lock) {
            try {
                ensureSession();
                List<Map<String, Object>> devices = client.getDevices();
                Map<String, Object> filters = client.getMacFilters();
                lastUsed = System.currentTimeMillis();
                Map<String, Object> data = new LinkedHashMap<>();
                data.put("devices", devices);
                data.put("filters", filters);
                data.put("counts", counts(devices));
                data.put("fetched_at", nowIso());
                return ok(data);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String wifi() {
        synchronized (lock) {
            try {
                ensureSession();
                List<Map<String, Object>> wifi = client.getWifi();
                lastUsed = System.currentTimeMillis();
                Map<String, Object> data = new LinkedHashMap<>();
                data.put("wifi", wifi);
                data.put("fetched_at", nowIso());
                return ok(data);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String system() {
        synchronized (lock) {
            try {
                ensureSession();
                Map<String, Object> system = client.getSystemInfo();
                lastUsed = System.currentTimeMillis();
                Map<String, Object> data = new LinkedHashMap<>();
                data.put("system", system);
                data.put("session", sessionInfo());
                data.put("fetched_at", nowIso());
                return ok(data);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String revealPassword(String domain) {
        synchronized (lock) {
            try {
                ensureSession();
                Map<String, Object> data = client.getWifiPassword(domain);
                lastUsed = System.currentTimeMillis();
                return ok(data);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String saveWifi(String domain, String ssid, String password) {
        synchronized (lock) {
            try {
                ensureSession();
                Map<String, Object> result = client.setWifi(domain, ssid, password);
                lastUsed = System.currentTimeMillis();
                Map<String, Object> data = new LinkedHashMap<>();
                data.put("results", result.get("results"));
                data.put("wifi", result.get("wifi"));
                data.put("fetched_at", nowIso());
                Object warning = result.get("warning");
                if (warning != null && !String.valueOf(warning).isEmpty()) {
                    data.put("warning", warning);
                }
                return ok(data);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String macFilters() {
        synchronized (lock) {
            try {
                ensureSession();
                Map<String, Object> data = new LinkedHashMap<>();
                data.put("filters", client.getMacFilters());
                data.put("fetched_at", nowIso());
                lastUsed = System.currentTimeMillis();
                return ok(data);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String block(
            String mac,
            String confirm,
            String confirmFilters,
            String include5ghz
    ) {
        synchronized (lock) {
            if (!"true".equals(confirm)) {
                return error(
                        "Confirm the block before continuing.",
                        400,
                        "confirmation_required"
                );
            }
            try {
                ensureSession();
                Map<String, Object> result = client.blockDevice(
                        mac,
                        "true".equals(confirmFilters),
                        new java.util.HashSet<String>(),
                        "true".equals(include5ghz)
                );
                lastUsed = System.currentTimeMillis();
                result.put("fetched_at", nowIso());
                return ok(result);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String unblock(String mac, String confirm) {
        synchronized (lock) {
            if (!"true".equals(confirm)) {
                return error(
                        "Confirm the unblock before continuing.",
                        400,
                        "confirmation_required"
                );
            }
            try {
                ensureSession();
                Map<String, Object> result = client.unblockDevice(mac);
                lastUsed = System.currentTimeMillis();
                result.put("fetched_at", nowIso());
                return ok(result);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    @JavascriptInterface
    public String restart(String confirm) {
        synchronized (lock) {
            if (!"true".equals(confirm)) {
                return error("Confirm the restart before continuing.", 400, "confirmation_required");
            }
            try {
                ensureSession();
                Map<String, Object> result = client.restart();
                // The router-side session ends with the reboot.
                closeSession();
                return ok(result);
            } catch (Exception exc) {
                return mapError(exc);
            }
        }
    }

    // ------------------------------------------------------------------
    // Session helpers
    // ------------------------------------------------------------------

    private void ensureSession() throws RouterClient.SessionExpiredException {
        if (client == null) {
            throw new RouterClient.SessionExpiredException("Sign in to your router to continue.");
        }
        long now = System.currentTimeMillis();
        if (now - lastUsed > IDLE_TIMEOUT_MS) {
            closeSession();
            throw new RouterClient.SessionExpiredException(
                    "Your dashboard session expired. Sign in again."
            );
        }
        lastUsed = now;
    }

    private void expireIfNeeded() {
        if (client != null && System.currentTimeMillis() - lastUsed > IDLE_TIMEOUT_MS) {
            closeSession();
        }
    }

    private Map<String, Object> sessionData() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("authenticated", client != null);
        data.put("csrf", "");
        data.put("router_url", getRouterUrl());
        if (client != null) {
            data.put("username", username);
            data.put("idle_timeout", IDLE_TIMEOUT_MS / 1000L);
            data.put("created_at", iso(createdAt));
        }
        return data;
    }

    private Map<String, Object> sessionInfo() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("username", username);
        data.put("router_url", getRouterUrl());
        data.put("idle_timeout", IDLE_TIMEOUT_MS / 1000L);
        data.put("created_at", iso(createdAt));
        return data;
    }

    private void recordLoginFailure(long now) {
        if (loginFailures == 0 || now - firstLoginFailure >= LOGIN_WINDOW_MS) {
            loginFailures = 1;
            firstLoginFailure = now;
        } else {
            loginFailures++;
        }
    }

    // ------------------------------------------------------------------
    // Response helpers
    // ------------------------------------------------------------------

    private static String normalizeRouterUrl(String value) {
        String text = value == null ? "" : value.trim();
        while (text.endsWith("/")) {
            text = text.substring(0, text.length() - 1);
        }
        if (text.isEmpty()) return "";
        try {
            Uri uri = Uri.parse(text);
            String scheme = uri.getScheme();
            if (!"http".equalsIgnoreCase(scheme)
                    && !"https".equalsIgnoreCase(scheme)) {
                return "";
            }
            if (uri.getHost() == null || uri.getHost().isEmpty()) return "";
            if (uri.getUserInfo() != null
                    || uri.getQuery() != null
                    || uri.getFragment() != null) {
                return "";
            }
            return text;
        } catch (Exception exc) {
            return "";
        }
    }

    private String ok(Object data) {
        return Json.stringify(RouterClient.map("ok", true, "data", data));
    }

    private String error(String message, int status, String code) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("ok", false);
        payload.put("error", message);
        payload.put("code", code);
        payload.put("status", status);
        return Json.stringify(payload);
    }

    private String mapError(Exception exc) {
        if (exc instanceof RouterClient.SessionExpiredException) {
            closeSession();
            return error(exc.getMessage(), 401, "session_expired");
        }
        if (exc instanceof RouterClient.AuthException) {
            return error(exc.getMessage(), 401, "auth_failed");
        }
        if (exc instanceof RouterClient.ValidationException) {
            return error(exc.getMessage(), 400, "validation_error");
        }
        if (exc instanceof RouterClient.FilterConfirmationException) {
            return error(exc.getMessage(), 409, "filter_confirmation_required");
        }
        if (exc instanceof RouterClient.RouterException) {
            return error(exc.getMessage(), 502, "router_error");
        }
        return error("Something went wrong. Try again.", 500, "internal_error");
    }

    private static Map<String, Object> counts(List<Map<String, Object>> devices) {
        int online = 0;
        int wifi = 0;
        int ethernet = 0;
        for (Map<String, Object> device : devices) {
            if (!Boolean.TRUE.equals(device.get("online"))) continue;
            online++;
            Object connection = device.get("connection");
            if ("Wi-Fi".equals(connection)) wifi++;
            else if ("Ethernet".equals(connection)) ethernet++;
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("total", devices.size());
        result.put("online", online);
        result.put("offline", devices.size() - online);
        result.put("wifi", wifi);
        result.put("ethernet", ethernet);
        return result;
    }

    private static String nowIso() {
        return iso(System.currentTimeMillis());
    }

    private static String iso(long millis) {
        if (millis <= 0L) return "";
        SimpleDateFormat format = new SimpleDateFormat(
                "yyyy-MM-dd'T'HH:mm:ss'+00:00'", Locale.US
        );
        format.setTimeZone(TimeZone.getTimeZone("UTC"));
        return format.format(new Date(millis));
    }
}
