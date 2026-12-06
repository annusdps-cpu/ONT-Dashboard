package io.github.annusdpscpu.ontdashboard;

import android.app.Activity;
import android.webkit.JavascriptInterface;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import java.util.regex.Pattern;

/**
 * A completely local, simulated version of {@link RouterBridge}.
 *
 * <p>This class exists only in the DEMO APK. It never opens a network
 * connection, never reads real credentials and never sends a router command.
 * The JavaScript dashboard talks to it through the same NativeRouter
 * interface, so the demo looks and behaves like the real app.</p>
 */
public final class DemoBridge {

    private static final String DEMO_ROUTER_URL = "DEMO - no router connection";
    private static final long IDLE_TIMEOUT_SECONDS = 30L * 60L;
    private static final String ROUTER_MAC = "00:1A:2B:3C:4D:5F";
    private static final String SELF_MAC = "8C:85:90:AA:BB:CC";
    private static final int FILTER_LIMIT = 8;
    private static final Pattern MAC_PATTERN = Pattern.compile(
            "^[0-9A-F]{2}(:[0-9A-F]{2}){5}$"
    );

    private final Activity activity;
    private final List<Map<String, Object>> devices = new ArrayList<>();
    private final List<Map<String, Object>> networks = new ArrayList<>();
    private final Map<String, String> passwords = new LinkedHashMap<>();
    private final List<Map<String, Object>> globalFilterEntries = new ArrayList<>();
    private final List<Map<String, Object>> wlanFilterEntries = new ArrayList<>();

    private boolean authenticated;
    private boolean filtersEnabled;
    private long filterSequence = 1L;
    private String username = "";
    private long createdAt;

    DemoBridge(Activity activity) {
        this.activity = activity;
        addDevices();
        addWifiNetworks();
    }

    // ------------------------------------------------------------------
    // JavaScript API
    // ------------------------------------------------------------------

    @JavascriptInterface
    public synchronized String session() {
        return ok(sessionData());
    }

    @JavascriptInterface
    public String isDemo() {
        return "true";
    }

    @JavascriptInterface
    public String initialTheme() {
        String preference = ThemeSupport.readPreference(activity);
        String theme = ThemeSupport.resolveTheme(activity, preference);
        return ok(map(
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
    public synchronized String suggestRouterUrl() {
        return ok(map(
                "router_url", "",
                "current", DEMO_ROUTER_URL
        ));
    }

    @JavascriptInterface
    public synchronized String setRouterUrl(String value) {
        return error(
                "The demo has no real router address. The production app can change it.",
                400,
                "not_available"
        );
    }

    @JavascriptInterface
    public void openRouterWeb() {
        // The demo has no router web interface.
    }

    @JavascriptInterface
    public synchronized String notificationStatus() {
        return ok(map(
                "supported", false,
                "granted", false,
                "canAsk", false
        ));
    }

    @JavascriptInterface
    public void requestNotifications() {
        // Notifications are disabled in the demo.
    }

    @JavascriptInterface
    public void openNotificationSettings() {
        // Notifications are disabled in the demo.
    }

    @JavascriptInterface
    public void notifyRestart() {
        // The demo restart is simulated and never posts a notification.
    }

    @JavascriptInterface
    public synchronized String vaultStatus() {
        return ok(map(
                "available", false,
                "enrolled", false,
                "saved", false,
                "label", ""
        ));
    }

    @JavascriptInterface
    public void vaultSave(String requestId, String username, String password) {
        // Biometric unlock is intentionally unavailable in the demo.
    }

    @JavascriptInterface
    public void vaultUnlock(String requestId) {
        // Biometric unlock is intentionally unavailable in the demo.
    }

    @JavascriptInterface
    public void vaultAuthorize(String requestId) {
        // Biometric unlock is intentionally unavailable in the demo.
    }

    @JavascriptInterface
    public void vaultForget() {
        // Nothing is saved in the demo.
    }

    @JavascriptInterface
    public synchronized String resetDemo() {
        clearSession();
        devices.clear();
        networks.clear();
        passwords.clear();
        globalFilterEntries.clear();
        wlanFilterEntries.clear();
        filtersEnabled = false;
        filterSequence = 1L;
        addDevices();
        addWifiNetworks();
        return ok(map("reset", true));
    }

    @JavascriptInterface
    public synchronized String clearAppData() {
        resetDemo();
        return ok(map(
                "router_url", DEMO_ROUTER_URL,
                "signed_out", true
        ));
    }

    @JavascriptInterface
    public synchronized String login(String username, String password) {
        if (username == null || username.trim().isEmpty()
                || password == null || password.isEmpty()) {
            return error(
                    "Enter a demo username and password. Any values will work.",
                    400,
                    "validation_error"
            );
        }
        this.username = username.trim();
        this.createdAt = System.currentTimeMillis();
        this.authenticated = true;
        return ok(sessionData());
    }

    @JavascriptInterface
    public synchronized String logout() {
        clearSession();
        return ok(map("authenticated", false));
    }

    @JavascriptInterface
    public synchronized String overview() {
        if (!authenticated) return sessionExpired();
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("system", systemData());
        data.put("devices", new ArrayList<>(devices));
        data.put("wifi", publicNetworks());
        data.put("filters", filtersData());
        data.put("counts", counts());
        data.put("session", sessionInfo());
        data.put("fetched_at", nowIso());
        return ok(data);
    }

    @JavascriptInterface
    public synchronized String devices() {
        if (!authenticated) return sessionExpired();
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("devices", new ArrayList<>(devices));
        data.put("filters", filtersData());
        data.put("counts", counts());
        data.put("fetched_at", nowIso());
        return ok(data);
    }

    @JavascriptInterface
    public synchronized String wifi() {
        if (!authenticated) return sessionExpired();
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("wifi", publicNetworks());
        data.put("fetched_at", nowIso());
        return ok(data);
    }

    @JavascriptInterface
    public synchronized String system() {
        if (!authenticated) return sessionExpired();
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("system", systemData());
        data.put("session", sessionInfo());
        data.put("fetched_at", nowIso());
        return ok(data);
    }

    @JavascriptInterface
    public synchronized String macFilters() {
        if (!authenticated) return sessionExpired();
        return ok(map(
                "filters", filtersData(),
                "fetched_at", nowIso()
        ));
    }

    @JavascriptInterface
    public synchronized String block(
            String mac,
            String confirm,
            String confirmFilters,
            String include5ghz
    ) {
        boolean with5ghz = "true".equals(include5ghz);
        if (!"true".equals(confirm)) {
            return error("Confirm the block before continuing.", 400, "confirmation_required");
        }
        if (!authenticated) return sessionExpired();

        String target = normalizeMac(mac);
        if (target.isEmpty()
                || "00:00:00:00:00:00".equals(target)
                || isMulticast(target)) {
            return error(
                    "That is not a valid device MAC address, so it cannot be blocked.",
                    400,
                    "validation_error"
            );
        }
        if (ROUTER_MAC.equals(target)) {
            return error(
                    "The router's own MAC address cannot be blocked.",
                    400,
                    "validation_error"
            );
        }
        if (SELF_MAC.equals(target)) {
            return error(
                    "That is the device running this demo. It cannot block itself.",
                    400,
                    "validation_error"
            );
        }

        boolean enableFilters = "true".equals(confirmFilters);
        if (!filtersEnabled && !enableFilters) {
            return error(
                    "MAC filtering is off. Confirm that you want to turn on both "
                            + "the global and Wi-Fi filters in blacklist mode before "
                            + "blocking this device.",
                    409,
                    "filter_confirmation_required"
            );
        }

        boolean globalHas = hasGlobalEntry(target);
        if (!globalHas && globalFilterEntries.size() >= FILTER_LIMIT) {
            return error(
                    "The global MAC filter is full (8 entries). Unblock a device "
                            + "before adding another one.",
                    400,
                    "validation_error"
            );
        }
        List<Map<String, Object>> ssids = requiredSsids(with5ghz);
        if (activeSsids().size() > 0 && ssids.isEmpty()) {
            return error(
                    "The demo router only reported 5 GHz Wi-Fi networks, so a "
                            + "2.4 GHz-only block would not cover Wi-Fi. Turn on "
                            + "5 GHz features in Dashboard settings and try again.",
                    400,
                    "validation_error"
            );
        }
        for (Map<String, Object> ssid : ssids) {
            String name = String.valueOf(ssid.get("name"));
            if (!hasWlanEntry(target, name) && wlanEntryCount(name) >= FILTER_LIMIT) {
                return error(
                        "The Wi-Fi MAC filter for " + name + " is full (8 entries). "
                                + "Unblock a device before adding another one.",
                        400,
                        "validation_error"
                );
            }
        }

        List<Map<String, Object>> steps = new ArrayList<>();
        if (!filtersEnabled) {
            filtersEnabled = true;
            steps.add(map("filter", "global", "action", "enable", "ok", true));
            steps.add(map("filter", "wifi", "action", "enable", "ok", true));
        }

        if (!globalHas) {
            globalFilterEntries.add(map(
                    "domain", nextFilterDomain("MacFilter"),
                    "mac", target
            ));
            steps.add(map("filter", "global", "action", "add", "ok", true));
        }
        for (Map<String, Object> ssid : ssids) {
            String name = String.valueOf(ssid.get("name"));
            if (hasWlanEntry(target, name)) continue;
            wlanFilterEntries.add(map(
                    "domain", nextFilterDomain("WLANMacFilter"),
                    "ssid", name,
                    "mac", target
            ));
            steps.add(map(
                    "filter", "wifi",
                    "ssid", name,
                    "action", "add",
                    "ok", true
            ));
        }

        List<String> requiredNames = new ArrayList<>();
        for (Map<String, Object> ssid : ssids) {
            requiredNames.add(String.valueOf(ssid.get("name")));
        }
        List<String> missing = missingWlanSsids(target, ssids);
        boolean blocked = filtersEnabled && hasGlobalEntry(target) && missing.isEmpty();
        Map<String, Object> device = findDevice(target);
        String name = device == null ? "Blocked device" : String.valueOf(device.get("name"));
        String warning = blocked
                ? null
                : "The demo did not confirm the block on both filters.";
        return ok(map(
                "mac", target,
                "name", name,
                "blocked", blocked,
                "verified", blocked,
                "warning", warning,
                "error", null,
                "include_5ghz", with5ghz,
                "required_ssids", requiredNames,
                "steps", steps,
                "filters", filtersData(),
                "fetched_at", nowIso()
        ));
    }

    @JavascriptInterface
    public synchronized String unblock(String mac, String confirm) {
        if (!"true".equals(confirm)) {
            return error("Confirm the unblock before continuing.", 400, "confirmation_required");
        }
        if (!authenticated) return sessionExpired();

        String target = normalizeMac(mac);
        if (target.isEmpty()) {
            return error(
                    "Choose a device with a valid MAC address.",
                    400,
                    "validation_error"
            );
        }

        List<Map<String, Object>> steps = new ArrayList<>();
        Iterator<Map<String, Object>> globalIterator = globalFilterEntries.iterator();
        while (globalIterator.hasNext()) {
            Map<String, Object> entry = globalIterator.next();
            if (!target.equals(entry.get("mac"))) continue;
            globalIterator.remove();
            steps.add(map("filter", "global", "action", "delete", "ok", true));
        }
        Iterator<Map<String, Object>> wlanIterator = wlanFilterEntries.iterator();
        while (wlanIterator.hasNext()) {
            Map<String, Object> entry = wlanIterator.next();
            if (!target.equals(entry.get("mac"))) continue;
            wlanIterator.remove();
            steps.add(map(
                    "filter", "wifi",
                    "ssid", entry.get("ssid"),
                    "action", "delete",
                    "ok", true
            ));
        }

        boolean verified = !hasGlobalEntry(target) && !hasAnyWlanEntry(target);
        String warning = verified && steps.isEmpty()
                ? "This device is not in either MAC filter, so nothing was changed."
                : verified
                        ? null
                        : "The demo did not confirm that every filter entry was removed.";
        return ok(map(
                "mac", target,
                "unblocked", verified,
                "verified", verified,
                "warning", warning,
                "steps", steps,
                "filters", filtersData(),
                "fetched_at", nowIso()
        ));
    }

    @JavascriptInterface
    public synchronized String revealPassword(String domain) {
        if (!authenticated) return sessionExpired();
        Map<String, Object> network = findNetwork(domain);
        if (network == null) {
            return error(
                    "That Wi-Fi network is not in this demo. Refresh and try again.",
                    400,
                    "validation_error"
            );
        }
        boolean masked = Boolean.TRUE.equals(network.get("password_masked"));
        String password = passwords.get(domain);
        boolean available = !masked && password != null && !password.isEmpty();
        return ok(map(
                "domain", domain,
                "ssid", network.get("ssid"),
                "password", available ? password : null,
                "available", available,
                "masked", masked,
                "password_set", network.get("password_set")
        ));
    }

    @JavascriptInterface
    public synchronized String saveWifi(String domain, String ssid, String password) {
        if (!authenticated) return sessionExpired();

        Map<String, Object> network = findNetwork(domain);
        if (network == null) {
            return error(
                    "That Wi-Fi network is not in this demo. Refresh and try again.",
                    400,
                    "validation_error"
            );
        }

        String nextSsid = ssid == null ? "" : ssid.trim();
        if (nextSsid.isEmpty()) {
            return error("Enter a network name.", 400, "validation_error");
        }
        if (nextSsid.length() > 32) {
            return error("Use 32 characters or fewer for the network name.", 400, "validation_error");
        }

        String nextPassword = password == null ? "" : password;
        if (!nextPassword.isEmpty() && nextPassword.length() < 8) {
            return error("Use at least 8 characters for the password.", 400, "validation_error");
        }
        if (nextPassword.length() > 63) {
            return error("Use 63 characters or fewer for the password.", 400, "validation_error");
        }

        boolean passwordChanged = !nextPassword.isEmpty();
        network.put("ssid", nextSsid);
        if (passwordChanged) {
            passwords.put(domain, nextPassword);
            network.put("password_set", true);
            network.put("password_masked", false);
        }

        List<Map<String, Object>> results = new ArrayList<>();
        results.add(map(
                "domain", domain,
                "ssid", nextSsid,
                "password_changed", passwordChanged,
                "message", "DEMO: simulated Wi-Fi settings updated on this phone only."
        ));

        Map<String, Object> data = new LinkedHashMap<>();
        data.put("results", results);
        data.put("wifi", publicNetworks());
        data.put("fetched_at", nowIso());
        return ok(data);
    }

    @JavascriptInterface
    public synchronized String restart(String confirm) {
        if (!"true".equals(confirm)) {
            return error("Confirm the restart before continuing.", 400, "confirmation_required");
        }
        if (!authenticated) return sessionExpired();
        clearSession();
        return ok(map(
                "message",
                "DEMO: restart simulated. Your router was not rebooted. Sign in again to keep exploring."
        ));
    }

    // ------------------------------------------------------------------
    // Session helpers
    // ------------------------------------------------------------------

    private void clearSession() {
        authenticated = false;
        username = "";
        createdAt = 0L;
    }

    private Map<String, Object> sessionData() {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("authenticated", authenticated);
        data.put("csrf", "");
        data.put("router_url", DEMO_ROUTER_URL);
        if (authenticated) {
            data.put("username", username);
            data.put("idle_timeout", IDLE_TIMEOUT_SECONDS);
            data.put("created_at", iso(createdAt));
        }
        return data;
    }

    private Map<String, Object> sessionInfo() {
        return map(
                "username", username,
                "router_url", DEMO_ROUTER_URL,
                "idle_timeout", IDLE_TIMEOUT_SECONDS,
                "created_at", iso(createdAt)
        );
    }

    private String sessionExpired() {
        return error("This demo session ended. Sign in again to continue.", 401, "session_expired");
    }

    // ------------------------------------------------------------------
    // Demo data
    // ------------------------------------------------------------------

    private void addDevices() {
        addDevice("Maya's iPhone", "Mayas-iPhone", "192.168.100.42",
                "A4:83:E7:11:22:33", true, "Wi-Fi", "SSID1", "iPhone", "iOS", "Wi-Fi 6");
        addDevice("Living Room TV", "LivingRoomTV", "192.168.100.51",
                "3C:5A:B4:44:55:66", true, "Wi-Fi", "SSID1", "Smart TV", "Tizen", "Wi-Fi 5");
        addDevice("Work MacBook", "Work-MacBook", "192.168.100.36",
                "F0:18:98:77:88:99", true, "Wi-Fi", "SSID9", "MacBook Pro", "macOS", "Wi-Fi 6");
        addDevice("Pixel 8", "Pixel-8", "192.168.100.47",
                "8C:85:90:AA:BB:CC", true, "Wi-Fi", "SSID9", "Pixel 8", "Android", "Wi-Fi 6");
        addDevice("Kids' iPad", "Kids-iPad", "192.168.100.53",
                "9C:8E:99:DD:EE:FF", true, "Wi-Fi", "SSID1", "iPad Air", "iPadOS", "Wi-Fi 5");
        addDevice("Office Desktop", "Office-PC", "192.168.100.20",
                "00:1A:2B:3C:4D:5E", true, "Ethernet", "LAN1", "Desktop", "Windows 11", "");
        addDevice("NAS Storage", "DiskStation", "192.168.100.10",
                "00:11:32:64:12:AB", true, "Ethernet", "LAN2", "NAS", "Linux", "");
        addDevice("Printer", "HP-LaserJet", "192.168.100.60",
                "3C:52:82:12:34:56", true, "Wi-Fi", "SSID1", "Printer", "Printer", "Wi-Fi 4");
        addDevice("Front Door Camera", "Tapo-C200", "192.168.100.61",
                "7C:8B:CA:23:45:67", true, "Wi-Fi", "SSID1", "IP Camera", "Tapo", "Wi-Fi 4");
        addDevice("Thermostat", "Nest-Thermostat", "192.168.100.62",
                "18:B4:30:34:56:78", true, "Wi-Fi", "SSID1", "IoT", "Nest", "Wi-Fi 4");
        addDevice("Kitchen Speaker", "Echo-Dot", "192.168.100.63",
                "74:C2:46:45:67:89", true, "Wi-Fi", "SSID1", "Speaker", "Fire OS", "Wi-Fi 5");
        addDevice("PlayStation 5", "PS5-Living-Room", "192.168.100.21",
                "78:C8:81:56:78:9A", true, "Ethernet", "LAN3", "Game Console", "PlayStation", "");
        addDevice("Guest Phone", "Guest-Phone", "192.168.100.70",
                "5C:AA:FD:67:89:AB", true, "Wi-Fi", "SSID5", "Galaxy S21", "Android", "Wi-Fi 5");
        addDevice("Smart Bulb", "Hue-Bulb", "192.168.100.64",
                "EC:FA:BC:78:9A:BC", true, "Wi-Fi", "SSID1", "IoT", "Hue", "Wi-Fi 4");
        addDevice("Wired TV Box", "TV-Box", "192.168.100.22",
                "D8:3A:DD:89:AB:CD", true, "Ethernet", "LAN4", "TV Box", "Linux", "");

        addDevice("Old Laptop", "Old-Laptop", "192.168.100.80",
                "84:0D:8E:9A:BC:DE", false, "Wi-Fi", "SSID1", "ThinkPad", "Windows 10", "Wi-Fi 4");
        addDevice("Garage Door", "MyQ-Garage", "192.168.100.81",
                "60:6D:C7:AB:CD:EF", false, "Wi-Fi", "SSID1", "IoT", "MyQ", "Wi-Fi 4");
        addDevice("Spare Tablet", "Spare-Tablet", "192.168.100.82",
                "2C:54:91:BC:DE:F0", false, "Wi-Fi", "SSID9", "Galaxy Tab", "Android", "Wi-Fi 5");
        addDevice("Unknown Device", "Unknown", "192.168.100.83",
                "90:9A:4A:CD:EF:01", false, "Wi-Fi", "SSID1", "Unknown", "Unknown", "Wi-Fi 4");
        addDevice("Smart Plug", "Garden-Plug", "192.168.100.84",
                "B0:BE:76:DE:F0:12", false, "Wi-Fi", "SSID1", "IoT", "Tapo", "Wi-Fi 4");
    }

    private void addDevice(
            String name,
            String hostname,
            String ip,
            String mac,
            boolean online,
            String connection,
            String port,
            String deviceType,
            String os,
            String wifiMode
    ) {
        Map<String, Object> device = map(
                "domain", "InternetGatewayDevice.LANDevice.1.Hosts.Host." + (devices.size() + 1),
                "name", name,
                "hostname", hostname,
                "alias", name,
                "ip", ip,
                "mac", mac,
                "online", online,
                "status", online ? "Online" : "Offline",
                "connection", connection,
                "port", port,
                "ip_type", "DHCP",
                "device_type", deviceType,
                "os", os,
                "wifi_mode", wifiMode,
                "ipv4", true,
                "ipv6", false,
                "lease_remaining", online ? "41,230" : "0",
                "is_self", SELF_MAC.equals(mac)
        );
        devices.add(device);
    }

    private void addWifiNetworks() {
        addWifi(
                1,
                "Annu Demo",
                "2.4 GHz",
                "2.4g",
                "Wi-Fi 4",
                "WPA/WPA2 · TKIP/AES",
                "11bgn",
                "Auto",
                "DemoHome-2.4-2026",
                false
        );
        addWifi(
                5,
                "Annu Guest",
                "2.4 GHz",
                "2.4g",
                "Wi-Fi 4",
                "WPA2 · AES",
                "11bgn",
                "Auto",
                "DemoGuest-2026",
                true
        );
        addWifi(
                9,
                "Annu Demo 5G",
                "5 GHz",
                "5g",
                "Wi-Fi 5",
                "WPA2 · AES",
                "11ac",
                "Auto",
                "DemoHome-5G-2026",
                false
        );
    }

    private void addWifi(
            int instance,
            String ssid,
            String band,
            String bandKey,
            String generation,
            String security,
            String mode,
            String channel,
            String password,
            boolean passwordMasked
    ) {
        String domain = "InternetGatewayDevice.LANDevice.1.WLANConfiguration." + instance;
        Map<String, Object> network = map(
                "domain", domain,
                "instance", instance,
                "ssid", ssid,
                "band", band,
                "band_key", bandKey,
                "enabled", true,
                "broadcast", true,
                "security", security,
                "beacon_type", "WPAand11i",
                "auth_mode", "PSKAuthentication",
                "encryption", "AES",
                "channel", channel,
                "mode", mode,
                "wifi_generation", generation,
                "password_set", true,
                "password_masked", passwordMasked
        );
        networks.add(network);
        passwords.put(domain, password);
    }

    private Map<String, Object> findNetwork(String domain) {
        if (domain == null) return null;
        for (Map<String, Object> network : networks) {
            if (domain.equals(network.get("domain"))) return network;
        }
        return null;
    }

    private List<Map<String, Object>> publicNetworks() {
        // The real bridge never sends current passwords in the list response.
        // DemoBridge stores passwords separately for exactly the same shape.
        return new ArrayList<>(networks);
    }

    private Map<String, Object> findDevice(String mac) {
        String target = normalizeMac(mac);
        if (target.isEmpty()) return null;
        for (Map<String, Object> device : devices) {
            if (target.equals(normalizeMac(String.valueOf(device.get("mac"))))) {
                return device;
            }
        }
        return null;
    }

    private List<Map<String, Object>> activeSsids() {
        List<Map<String, Object>> ssids = new ArrayList<>();
        for (Map<String, Object> network : networks) {
            if (!Boolean.TRUE.equals(network.get("enabled"))) continue;
            Object instance = network.get("instance");
            ssids.add(map(
                    "name", "SSID-" + instance,
                    "ssid", network.get("ssid"),
                    "band", network.get("band"),
                    "domain", network.get("domain")
            ));
        }
        return ssids;
    }

    private Map<String, Object> filtersData() {
        Map<String, Object> global = map(
                "present", true,
                "enabled", filtersEnabled,
                "mode", "blacklist",
                "entries", new ArrayList<>(globalFilterEntries),
                "limit", FILTER_LIMIT
        );
        Map<String, Object> wlan = map(
                "present", true,
                "enabled", filtersEnabled,
                "mode", "blacklist",
                "entries", new ArrayList<>(wlanFilterEntries),
                "limit", FILTER_LIMIT,
                "ssids", activeSsids()
        );
        return map("global", global, "wlan", wlan);
    }

    private String nextFilterDomain(String kind) {
        return "InternetGatewayDevice.X_HW_Security." + kind + "." + (filterSequence++);
    }

    private boolean hasGlobalEntry(String mac) {
        String target = normalizeMac(mac);
        for (Map<String, Object> entry : globalFilterEntries) {
            if (target.equals(entry.get("mac"))) return true;
        }
        return false;
    }

    private boolean hasWlanEntry(String mac, String ssidName) {
        String target = normalizeMac(mac);
        for (Map<String, Object> entry : wlanFilterEntries) {
            if (target.equals(entry.get("mac")) && ssidName.equals(entry.get("ssid"))) {
                return true;
            }
        }
        return false;
    }

    private boolean hasAnyWlanEntry(String mac) {
        String target = normalizeMac(mac);
        for (Map<String, Object> entry : wlanFilterEntries) {
            if (target.equals(entry.get("mac"))) return true;
        }
        return false;
    }

    private int wlanEntryCount(String ssidName) {
        int count = 0;
        for (Map<String, Object> entry : wlanFilterEntries) {
            if (ssidName.equals(entry.get("ssid"))) count++;
        }
        return count;
    }

    private List<Map<String, Object>> requiredSsids(boolean include5ghz) {
        List<Map<String, Object>> ssids = new ArrayList<>();
        for (Map<String, Object> ssid : activeSsids()) {
            if (!include5ghz && is5ghzBand(ssid.get("band"))) continue;
            ssids.add(ssid);
        }
        return ssids;
    }

    private static boolean is5ghzBand(Object band) {
        String value = band == null
                ? ""
                : String.valueOf(band).replaceAll("\\s+", "").toLowerCase(Locale.US);
        return value.startsWith("5");
    }

    private List<String> missingWlanSsids(
            String mac, List<Map<String, Object>> ssids
    ) {
        List<String> missing = new ArrayList<>();
        for (Map<String, Object> ssid : ssids) {
            String name = String.valueOf(ssid.get("name"));
            if (!hasWlanEntry(mac, name)) missing.add(name);
        }
        return missing;
    }

    private static String normalizeMac(String value) {
        if (value == null) return "";
        String cleaned = value.trim()
                .replace('-', ':')
                .toUpperCase(Locale.US);
        return MAC_PATTERN.matcher(cleaned).matches() ? cleaned : "";
    }

    private static boolean isMulticast(String mac) {
        if (mac.length() < 2) return false;
        try {
            return (Integer.parseInt(mac.substring(0, 2), 16) & 1) == 1;
        } catch (NumberFormatException exc) {
            return false;
        }
    }

    private Map<String, Object> counts() {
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
        return map(
                "total", devices.size(),
                "online", online,
                "offline", devices.size() - online,
                "wifi", wifi,
                "ethernet", ethernet
        );
    }

    private Map<String, Object> systemData() {
        Map<String, Object> device = map(
                "model", "EchoLife HS8145C5",
                "vendor", "Huawei",
                "hardware", "HS8145C5 (DEMO)",
                "software", "V5R020C10S100-demo",
                "serial", "DEMO-48575443A1B2C3D4",
                "mac", ROUTER_MAC,
                "description", "Simulated router for the demo build",
                "release_time", "2025_11_18",
                "manufacture_info", "DEMO",
                "alias", "DEMO · Living room"
        );
        Map<String, Object> ont = map(
                "status", "ONLINE",
                "id", "DEMO-ONT-01",
                "pon_mode", "GPON"
        );
        Map<String, Object> usage = map(
                "cpu", "23%",
                "memory", "41%"
        );
        return map(
                "device", device,
                "ont", ont,
                "usage", usage,
                "optical_power", "-19.6",
                "router_time", routerTime(),
                "default_password", false
        );
    }

    // ------------------------------------------------------------------
    // Response helpers
    // ------------------------------------------------------------------

    private String ok(Object data) {
        return Json.stringify(map("ok", true, "data", data));
    }

    private String error(String message, int status, String code) {
        return Json.stringify(map(
                "ok", false,
                "error", message,
                "status", status,
                "code", code
        ));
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

    private static String routerTime() {
        SimpleDateFormat format = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US);
        format.setTimeZone(TimeZone.getTimeZone("UTC"));
        return format.format(new Date());
    }

    private static Map<String, Object> map(Object... pairs) {
        Map<String, Object> result = new LinkedHashMap<>();
        for (int i = 0; i + 1 < pairs.length; i += 2) {
            result.put(String.valueOf(pairs[i]), pairs[i + 1]);
        }
        return result;
    }
}
