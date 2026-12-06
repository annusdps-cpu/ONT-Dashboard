package io.github.annusdpscpu.ontdashboard;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * A single authenticated conversation with the Huawei ONT web UI.
 *
 * <p>This is a Java port of the dashboard's Python router client. It keeps
 * cookies and the router session only in memory. No router credentials are
 * written to disk.</p>
 */
final class RouterClient {

    static class RouterException extends Exception {
        RouterException(String message) { super(message); }
    }

    static class AuthException extends RouterException {
        AuthException(String message) { super(message); }
    }

    static class SessionExpiredException extends RouterException {
        SessionExpiredException(String message) { super(message); }
    }

    static class ValidationException extends RouterException {
        ValidationException(String message) { super(message); }
    }

    static class FilterConfirmationException extends RouterException {
        FilterConfirmationException(String message) { super(message); }
    }

    static final class MacFilterState {
        boolean present;
        boolean enabled;
        String mode = "unknown";
        String token = "";
        int limit = 8;
        List<Map<String, Object>> entries = new ArrayList<>();
        List<Map<String, Object>> ssids = new ArrayList<>();
    }

    static final class FilterSnapshot {
        MacFilterState global = new MacFilterState();
        MacFilterState wlan = new MacFilterState();
    }

    static final class ParsedWifi {
        List<Map<String, Object>> networks = new ArrayList<>();
        Map<String, Map<String, Object>> rawByDomain = new LinkedHashMap<>();
        String token = "";
        String hiLinkRoll = "0";
        String kppUsed = "";
        String passwordMask = "0";
    }

    static final class Update {
        String domain;
        String ssid;
        String password;
        Map<String, Object> target;
    }

    static final class WifiForm {
        String url;
        LinkedHashMap<String, String> data;
    }

    private static final String USER_AGENT =
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    + "(KHTML, like Gecko) Chrome/124.0 Safari/537.36";

    private static final String[] DEVICE_KEYS = {
            "Domain", "IpAddr", "MacAddr", "Port", "IpType", "DevType",
            "DevStatus", "PortType", "Time", "HostName", "IPv4Enabled",
            "IPv6Enabled", "DeviceType", "UserDevAlias", "UserSpecifiedDeviceType",
            "LeaseTimeRemaining"
    };

    private static final String[] SYSTEM_KEYS = {
            "domain", "SerialNumber", "HardwareVersion", "SoftwareVersion",
            "ModelName", "VendorID", "ReleaseTime", "Mac", "Description",
            "ManufactureInfo", "DeviceAlias"
    };

    private static final String[] WLAN_WIFI_KEYS = {
            "domain", "name", "enable", "ssid", "mode", "channel", "power",
            "country", "auto_channel", "channel_width"
    };

    private static final String[] WLAN_KEYS = {
            "domain", "name", "enable", "ssid", "wlHide", "DeviceNum",
            "wmmEnable", "BeaconType", "BasicEncryptionModes",
            "BasicAuthenticationMode", "KeyIndex", "EncryptionLevel",
            "WPAEncryptionModes", "WPAAuthenticationMode",
            "IEEE11iEncryptionModes", "IEEE11iAuthenticationMode",
            "X_HW_WPAand11iEncryptionModes", "X_HW_WPAand11iAuthenticationMode",
            "WPARekey", "RadiusServer", "RadiusPort", "RadiusKey",
            "X_HW_ServiceEnable", "LowerLayers", "X_HW_WAPIEncryptionModes",
            "X_HW_WAPIAuthenticationMode", "X_HW_WAPIServer", "X_HW_WAPIPort",
            "X_HW_WPSConfigurated", "UAPSDEnable", "IsolationEnable"
    };

    static final String RESTART_PAGE = "/html/ssmp/cfgfile/cfgfile.asp";
    static final String RESTART_ACTION =
            "/html/ssmp/cfgfile/set.cgi?x=InternetGatewayDevice.X_HW_DEBUG.SSP.DBSave"
                    + "&y=InternetGatewayDevice.X_HW_DEBUG.SMP.DM.ResetBoard"
                    + "&RequestFile=html/ssmp/cfgfile/cfgfile.asp";

    static final String MACFILTER_PAGE = "/html/bbsp/macfilter/macfilter.asp";
    static final String WLAN_MACFILTER_PAGE = "/html/bbsp/wlanmacfilter/wlanmacfilter.asp";
    static final String WLAN_LIST_PAGE = "/html/amp/common/wlan_list.asp";
    static final int MACFILTER_LIMIT = 8;
    static final String GLOBAL_FILTER_SET =
            "/html/bbsp/macfilter/set.cgi?"
                    + "x=InternetGatewayDevice.X_HW_Security"
                    + "&RequestFile=html/bbsp/macfilter/macfilter.asp";
    static final String GLOBAL_FILTER_ADD =
            "/html/bbsp/macfilter/add.cgi?"
                    + "x=InternetGatewayDevice.X_HW_Security.MacFilter"
                    + "&RequestFile=html/bbsp/macfilter/macfilter.asp";
    static final String GLOBAL_FILTER_DEL =
            "/html/bbsp/macfilter/del.cgi?"
                    + "x=InternetGatewayDevice.X_HW_Security.MacFilter"
                    + "&RequestFile=html/bbsp/macfilter/macfilter.asp";
    static final String WLAN_FILTER_SET =
            "/html/bbsp/wlanmacfilter/set.cgi?"
                    + "x=InternetGatewayDevice.X_HW_Security"
                    + "&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp";
    static final String WLAN_FILTER_ADD =
            "/html/bbsp/wlanmacfilter/add.cgi?"
                    + "x=InternetGatewayDevice.X_HW_Security.WLANMacFilter"
                    + "&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp";
    static final String WLAN_FILTER_DEL =
            "/html/bbsp/wlanmacfilter/del.cgi?"
                    + "x=InternetGatewayDevice.X_HW_Security.WLANMacFilter"
                    + "&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp";

    private final String base;
    private final String host;
    private final int timeoutMs;
    private final Map<String, String> cookies = new LinkedHashMap<>();
    private String username = "";
    private long createdAt = 0L;
    private long lastUsed = 0L;

    RouterClient(String routerUrl, int timeoutSeconds) throws RouterException {
        String value = routerUrl == null ? "" : routerUrl.trim();
        try {
            URL parsed = new URL(value);
            String scheme = parsed.getProtocol();
            if (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme)) {
                throw new RouterException("The router address must start with http:// or https://.");
            }
            if (parsed.getHost() == null || parsed.getHost().isEmpty()) {
                throw new RouterException("The router address is not valid.");
            }
            this.host = parsed.getHost();
        } catch (Exception exc) {
            if (exc instanceof RouterException) throw (RouterException) exc;
            throw new RouterException("The router address is not valid.");
        }
        while (value.endsWith("/")) value = value.substring(0, value.length() - 1);
        this.base = value;
        this.timeoutMs = Math.max(3, timeoutSeconds) * 1000;
    }

    String getBase() { return base; }
    String getHost() { return host; }
    String getUsername() { return username; }
    long getCreatedAt() { return createdAt; }
    long getLastUsed() { return lastUsed; }

    void markUsed(long now) { lastUsed = now; }

    void setUsername(String value) { username = value; }

    void setCreatedAt(long value) { createdAt = value; }

    void close() {
        cookies.clear();
        username = "";
    }

    // ------------------------------------------------------------------
    // HTTP plumbing
    // ------------------------------------------------------------------

    private String resolve(String path) {
        if (path.startsWith("http://") || path.startsWith("https://")) return path;
        return base + "/" + (path.startsWith("/") ? path.substring(1) : path);
    }

    private boolean hasLoginCookie() {
        for (Map.Entry<String, String> entry : cookies.entrySet()) {
            if ("Cookie".equals(entry.getKey()) && entry.getValue().contains("sid=")) {
                return true;
            }
        }
        return false;
    }

    private String cookieHeader() {
        StringBuilder out = new StringBuilder();
        for (Map.Entry<String, String> entry : cookies.entrySet()) {
            if (out.length() > 0) out.append("; ");
            out.append(entry.getKey()).append('=').append(entry.getValue());
        }
        return out.toString();
    }

    private void captureCookies(HttpURLConnection conn) {
        for (Map.Entry<String, List<String>> entry : conn.getHeaderFields().entrySet()) {
            if (entry.getKey() == null || !"Set-Cookie".equalsIgnoreCase(entry.getKey())) continue;
            for (String header : entry.getValue()) {
                if (header == null) continue;
                int semi = header.indexOf(';');
                String pair = semi >= 0 ? header.substring(0, semi) : header;
                int equals = pair.indexOf('=');
                if (equals <= 0) continue;
                String name = pair.substring(0, equals).trim();
                String value = pair.substring(equals + 1).trim();
                if (!name.isEmpty()) cookies.put(name, value);
            }
        }
    }

    private String requestPage(
            String path,
            String method,
            Map<String, String> data,
            String referer,
            boolean followRedirects,
            boolean tolerateConnectionLoss,
            int requestTimeoutMs
    ) throws RouterException {
        String currentUrl = resolve(path);
        String currentMethod = method;
        Map<String, String> currentData = data;

        for (int redirects = 0; redirects < 8; redirects++) {
            HttpURLConnection conn = null;
            try {
                conn = (HttpURLConnection) new URL(currentUrl).openConnection();
                conn.setRequestMethod(currentMethod);
                conn.setConnectTimeout(requestTimeoutMs);
                conn.setReadTimeout(requestTimeoutMs);
                conn.setInstanceFollowRedirects(false);
                conn.setRequestProperty("User-Agent", USER_AGENT);
                conn.setRequestProperty(
                        "Accept",
                        "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
                );
                conn.setRequestProperty("Accept-Language", "en-US,en;q=0.9");
                conn.setRequestProperty("Connection", "close");
                conn.setRequestProperty("Referer", referer == null ? resolve("/index.asp") : referer);
                if (!cookies.isEmpty()) conn.setRequestProperty("Cookie", cookieHeader());

                if (currentData != null && !currentData.isEmpty()) {
                    byte[] body = encodeForm(currentData).getBytes(StandardCharsets.UTF_8);
                    conn.setDoOutput(true);
                    conn.setRequestProperty(
                            "Content-Type", "application/x-www-form-urlencoded; charset=UTF-8"
                    );
                    conn.setFixedLengthStreamingMode(body.length);
                    OutputStream out = conn.getOutputStream();
                    try {
                        out.write(body);
                    } finally {
                        out.close();
                    }
                }

                int status;
                try {
                    status = conn.getResponseCode();
                } catch (IOException exc) {
                    if (tolerateConnectionLoss) return "";
                    throw new RouterException(
                            "Could not reach the router. Check that this device is on the "
                                    + "router's network and try again."
                    );
                }

                captureCookies(conn);
                String location = conn.getHeaderField("Location");

                if (followRedirects && status >= 300 && status < 400 && location != null) {
                    try {
                        currentUrl = new URL(new URL(currentUrl), location).toString();
                    } catch (Exception exc) {
                        throw new RouterException("The router sent an invalid redirect.");
                    }
                    if (status != 307 && status != 308) {
                        currentMethod = "GET";
                        currentData = null;
                    }
                    continue;
                }

                String body;
                try {
                    body = readBody(conn, status);
                } catch (IOException exc) {
                    if (tolerateConnectionLoss) return "";
                    throw new RouterException("Lost contact with the router while reading a response.");
                }

                if (status >= 400) {
                    throw new RouterException("The router returned HTTP " + status + ".");
                }
                if (isSessionExpired(body)) {
                    throw new SessionExpiredException("The router session expired. Sign in again.");
                }
                return body;
            } catch (IOException exc) {
                if (tolerateConnectionLoss) return "";
                throw new RouterException(
                        "Could not reach the router. Check that this device is on the "
                                + "router's network and try again."
                );
            } finally {
                if (conn != null) conn.disconnect();
            }
        }
        throw new RouterException("The router redirected too many times.");
    }

    private static String readBody(HttpURLConnection conn, int status) throws IOException {
        InputStream stream = status >= 400 ? conn.getErrorStream() : conn.getInputStream();
        if (stream == null) return "";
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        byte[] chunk = new byte[8192];
        try {
            int read;
            while ((read = stream.read(chunk)) != -1) {
                buffer.write(chunk, 0, read);
            }
        } finally {
            stream.close();
        }
        String text = new String(buffer.toByteArray(), StandardCharsets.UTF_8);
        if (!text.isEmpty() && text.charAt(0) == '\uFEFF') text = text.substring(1);
        return text;
    }

    private static String encodeForm(Map<String, String> data) {
        StringBuilder out = new StringBuilder();
        for (Map.Entry<String, String> entry : data.entrySet()) {
            if (out.length() > 0) out.append('&');
            out.append(urlEncode(entry.getKey(), ""));
            out.append('=');
            out.append(urlEncode(entry.getValue() == null ? "" : entry.getValue(), ""));
        }
        return out.toString();
    }

    private static String urlEncode(String value, String safe) {
        try {
            return URLEncoder.encode(value, "UTF-8");
        } catch (Exception exc) {
            return value;
        }
    }

    private static boolean isSessionExpired(String body) {
        if (body == null || !body.contains("Waiting...") || !body.contains("pageName")) {
            return false;
        }
        Matcher match = Pattern.compile(
                "var\\s+pageName\\s*=\\s*['\"]([^'\"]*)['\"]"
        ).matcher(body);
        if (match.find() && ("".equals(match.group(1).trim()) || "/".equals(match.group(1).trim()))) {
            return true;
        }
        return Pattern.compile(
                "(?:location\\.href|location\\.replace)\\s*\\(\\s*['\"]/?login\\.asp['\"]",
                Pattern.CASE_INSENSITIVE
        ).matcher(body).find();
    }

    // ------------------------------------------------------------------
    // Authentication
    // ------------------------------------------------------------------

    static String loginFailureMessage(String body) {
        int lockLeft = 0;
        int loginTimes = 0;
        Matcher lock = Pattern.compile("var\\s+LockLeftTime\\s*=\\s*'?(\\d+)'?").matcher(body);
        if (lock.find()) lockLeft = Integer.parseInt(lock.group(1));
        Matcher times = Pattern.compile("var\\s+LoginTimes\\s*=\\s*'?(\\d+)'?").matcher(body);
        if (times.find()) loginTimes = Integer.parseInt(times.group(1));

        if (lockLeft > 0) {
            return "Too many failed attempts. The router is locked for about "
                    + lockLeft + " seconds.";
        }
        if (loginTimes > 0) {
            int remaining = Math.max(0, 3 - loginTimes);
            if (remaining > 0) {
                return "Incorrect username or password. " + remaining
                        + " attempt(s) left before the router locks.";
            }
            return "The router is temporarily locked after repeated failed attempts.";
        }
        return "Login failed. Check your username and password.";
    }

    void login(String username, String password) throws RouterException {
        String cleanUsername = username == null ? "" : username.trim();
        if (cleanUsername.isEmpty() || password == null || password.isEmpty()) {
            throw new AuthException("Enter your router username and password.");
        }

        cookies.clear();
        this.username = "";
        this.createdAt = 0L;

        String token;
        try {
            token = requestPage(
                    "/asp/GetRandCount.asp", "GET", null, base + "/", true, false, timeoutMs
            ).trim();
        } catch (SessionExpiredException exc) {
            throw new RouterException("The router did not return a login token.");
        } catch (RouterException exc) {
            throw new RouterException(
                    "Could not reach the router at " + base + ". Check the connection and try again."
            );
        }
        if (token.isEmpty() || token.length() > 128) {
            throw new RouterException("The router did not return a login token.");
        }

        cookies.put("Cookie", "body:Language:english:id=-1");

        LinkedHashMap<String, String> form = new LinkedHashMap<>();
        form.put("UserName", cleanUsername);
        form.put("PassWord", base64(password.getBytes(StandardCharsets.UTF_8)));
        form.put("Language", "english");
        form.put("x.X_HW_Token", token);

        String body;
        try {
            body = requestPage(
                    "/login.cgi", "POST", form, base + "/", true, false, timeoutMs
            );
        } catch (SessionExpiredException exc) {
            throw new AuthException(
                    "The router did not accept this login. Check your credentials and try again."
            );
        } catch (AuthException exc) {
            throw exc;
        } catch (RouterException exc) {
            throw new RouterException("Lost contact with the router while signing in. Try again.");
        }

        if (!hasLoginCookie()) {
            throw new AuthException(loginFailureMessage(body));
        }

        try {
            requestPage(
                    "/html/ssmp/deviceinfo/deviceinfo.asp", "GET", null, null, true, false, timeoutMs
            );
        } catch (SessionExpiredException exc) {
            throw new AuthException(
                    "The router did not accept this login. Check your credentials and try again."
            );
        }

        this.username = cleanUsername;
        long now = System.currentTimeMillis();
        this.createdAt = now;
        this.lastUsed = now;
    }

    private static String base64(byte[] input) {
        final String alphabet =
                "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        StringBuilder out = new StringBuilder((input.length + 2) / 3 * 4);
        int index = 0;
        while (index < input.length) {
            int b0 = input[index++] & 0xff;
            int b1 = index < input.length ? input[index++] & 0xff : -1;
            int b2 = index < input.length ? input[index++] & 0xff : -1;
            out.append(alphabet.charAt(b0 >> 2));
            out.append(alphabet.charAt(((b0 & 3) << 4) | (b1 < 0 ? 0 : b1 >> 4)));
            out.append(b1 < 0 ? '=' : alphabet.charAt(((b1 & 15) << 2) | (b2 < 0 ? 0 : b2 >> 6)));
            out.append(b2 < 0 ? '=' : alphabet.charAt(b2 & 63));
        }
        return out.toString();
    }

    // ------------------------------------------------------------------
    // Router control
    // ------------------------------------------------------------------

    Map<String, Object> restart() throws RouterException {
        String page = requestPage(RESTART_PAGE, "GET", null, null, true, false, timeoutMs);
        String token = extractInputValue(page, "onttoken");
        if (token.isEmpty()) {
            throw new RouterException(
                    "Could not read the router's restart token. Refresh and try again."
            );
        }

        LinkedHashMap<String, String> form = new LinkedHashMap<>();
        form.put("x.X_HW_Token", token);
        requestPage(
                RESTART_ACTION,
                "POST",
                form,
                resolve(RESTART_PAGE),
                false,
                true,
                Math.min(timeoutMs, 6000)
        );

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("accepted", true);
        result.put(
                "message",
                "Restart command sent. The router will be offline for about 1–2 minutes. "
                        + "Reconnect to Wi-Fi and sign in again."
        );
        return result;
    }

    // ------------------------------------------------------------------
    // MAC filters
    // ------------------------------------------------------------------

    static String validMac(Object value) {
        String mac = formatMac(value);
        return mac.matches("^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$") ? mac : "";
    }

    static boolean isMulticastMac(String mac) {
        try {
            return (Integer.parseInt(mac.substring(0, 2), 16) & 1) != 0;
        } catch (RuntimeException exc) {
            return true;
        }
    }

    static Set<String> localIpv4Addresses() {
        Set<String> addresses = new HashSet<>();
        addresses.add("127.0.0.1");
        try {
            Enumeration<NetworkInterface> interfaces = NetworkInterface.getNetworkInterfaces();
            while (interfaces != null && interfaces.hasMoreElements()) {
                NetworkInterface network = interfaces.nextElement();
                if (!network.isUp()) continue;
                Enumeration<InetAddress> candidates = network.getInetAddresses();
                while (candidates.hasMoreElements()) {
                    InetAddress address = candidates.nextElement();
                    if (address instanceof Inet4Address && !address.isLoopbackAddress()) {
                        addresses.add(address.getHostAddress());
                    }
                }
            }
        } catch (Exception ignored) {
            // Best effort only; the router/device list guard still applies.
        }
        return addresses;
    }

    static MacFilterState parseMacFilterPage(String page) {
        if (page == null) page = "";
        MacFilterState state = new MacFilterState();
        state.present = page != null && page.contains("enableFilter");
        state.enabled = "1".equals(extractJsString(page, "enableFilter", "0"));
        String rawMode = extractJsString(page, "Mode", "");
        state.mode = "1".equals(rawMode)
                ? "whitelist"
                : "0".equals(rawMode) ? "blacklist" : "unknown";
        state.token = extractInputValue(page, "onttoken");
        state.limit = MACFILTER_LIMIT;

        String array = extractJsArray(page, "MacFilter");
        for (List<String> obj : parseJsNewObjects(array, "stMacFilter")) {
            if (obj.size() < 2) continue;
            String mac = validMac(obj.get(1));
            if (mac.isEmpty()) continue;
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("domain", clean(obj.get(0)));
            entry.put("mac", mac);
            state.entries.add(entry);
        }
        return state;
    }

    static MacFilterState parseWlanMacFilterPage(String page) {
        if (page == null) page = "";
        MacFilterState state = new MacFilterState();
        state.present = page != null && page.contains("enableFilter");
        state.enabled = "1".equals(extractJsString(page, "enableFilter", "0"));
        String rawMode = extractJsString(page, "Mode", "");
        state.mode = "1".equals(rawMode)
                ? "whitelist"
                : "0".equals(rawMode) ? "blacklist" : "unknown";
        state.token = extractInputValue(page, "onttoken");
        state.limit = MACFILTER_LIMIT;

        String array = extractJsArray(page, "MacFilterSrc");
        for (List<String> obj : parseJsNewObjects(array, "stMacFilter")) {
            if (obj.size() < 3) continue;
            String mac = validMac(obj.get(2));
            if (mac.isEmpty()) continue;
            Map<String, Object> entry = new LinkedHashMap<>();
            entry.put("domain", clean(obj.get(0)));
            entry.put("ssid", clean(obj.get(1)));
            entry.put("mac", mac);
            state.entries.add(entry);
        }
        return state;
    }

    static List<Map<String, Object>> parseWlanListPage(String page) {
        if (page == null) page = "";
        List<Map<String, Object>> ssids = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        String array = extractJsArray(page, "WlanInfo");
        for (List<String> obj : parseJsNewObjects(array, "stWlanInfo")) {
            if (obj.size() < 6) continue;
            String domain = clean(obj.get(0));
            String ssid = clean(obj.get(2));
            String serviceEnable = clean(obj.get(3));
            String enabled = clean(obj.get(4));
            String band = clean(obj.get(5));
            Integer instance = instanceFromDomain(domain);
            if (instance == null) continue;
            if (!"1".equals(serviceEnable) || !"1".equals(enabled)) continue;
            String name = "SSID-" + instance;
            if (!seen.add(name)) continue;
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("name", name);
            item.put("ssid", ssid);
            item.put("band", band);
            item.put("domain", domain);
            ssids.add(item);
        }
        ssids.sort(Comparator.comparing(item -> String.valueOf(item.get("name"))));
        return ssids;
    }

    MacFilterState readGlobalFilter() throws RouterException {
        return parseMacFilterPage(
                requestPage(MACFILTER_PAGE, "GET", null, null, true, false, timeoutMs)
        );
    }

    MacFilterState readWlanFilter() throws RouterException {
        return parseWlanMacFilterPage(
                requestPage(WLAN_MACFILTER_PAGE, "GET", null, null, true, false, timeoutMs)
        );
    }

    List<Map<String, Object>> readWlanList() throws RouterException {
        return parseWlanListPage(
                requestPage(WLAN_LIST_PAGE, "GET", null, null, true, false, timeoutMs)
        );
    }

    FilterSnapshot readFilters() throws RouterException {
        FilterSnapshot snapshot = new FilterSnapshot();
        snapshot.global = readGlobalFilter();
        snapshot.wlan = readWlanFilter();
        snapshot.wlan.ssids = readWlanList();
        return snapshot;
    }

    static Map<String, Object> filterStateMap(MacFilterState state, boolean includeSsids) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("present", state.present);
        result.put("enabled", state.enabled);
        result.put("mode", state.mode);
        result.put("limit", state.limit);
        List<Map<String, Object>> entries = new ArrayList<>();
        for (Map<String, Object> entry : state.entries) {
            entries.add(new LinkedHashMap<>(entry));
        }
        result.put("entries", entries);
        if (includeSsids) {
            List<Map<String, Object>> ssids = new ArrayList<>();
            for (Map<String, Object> ssid : state.ssids) {
                ssids.add(new LinkedHashMap<>(ssid));
            }
            result.put("ssids", ssids);
        }
        return result;
    }

    static Map<String, Object> publicFilters(FilterSnapshot snapshot) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("global", filterStateMap(snapshot.global, false));
        result.put("wlan", filterStateMap(snapshot.wlan, true));
        return result;
    }

    Map<String, Object> getMacFilters() throws RouterException {
        return publicFilters(readFilters());
    }

    static void requireBlacklist(FilterSnapshot snapshot) throws ValidationException {
        if (!snapshot.global.present || !snapshot.wlan.present) {
            throw new ValidationException(
                    "This router did not expose its MAC filter pages, so device "
                            + "blocking is not available."
            );
        }
        if (!"blacklist".equals(snapshot.global.mode)
                || !"blacklist".equals(snapshot.wlan.mode)) {
            throw new ValidationException(
                    "MAC filtering is set to whitelist mode. This dashboard will "
                            + "not add or remove entries there, because that would block "
                            + "every other device. Change both filters to blacklist mode in "
                            + "the router's own settings first."
            );
        }
    }

    static boolean hasGlobalEntry(FilterSnapshot snapshot, String mac) {
        for (Map<String, Object> entry : snapshot.global.entries) {
            if (mac.equals(entry.get("mac"))) return true;
        }
        return false;
    }

    static boolean wlanHasEntry(
            FilterSnapshot snapshot, String mac, String ssidName
    ) {
        for (Map<String, Object> entry : snapshot.wlan.entries) {
            if (mac.equals(entry.get("mac"))
                    && ssidName.equals(entry.get("ssid"))) {
                return true;
            }
        }
        return false;
    }

    static boolean is5ghzBand(Object band) {
        String value = clean(band).replaceAll("\\s+", "").toLowerCase(Locale.US);
        return value.startsWith("5");
    }

    /**
     * SSIDs a block must cover. The HS8145C5 is 2.4 GHz-only, so the default
     * mode ignores its phantom 5 GHz SSID. Unblocking always removes every
     * entry for the MAC, regardless of this list.
     */
    static List<String> requiredSsids(
            FilterSnapshot snapshot, boolean include5ghz
    ) {
        List<String> names = new ArrayList<>();
        List<String> twoPointFour = new ArrayList<>();
        for (Map<String, Object> ssid : snapshot.wlan.ssids) {
            String name = String.valueOf(ssid.get("name"));
            if (name.isEmpty() || "null".equals(name)) continue;
            names.add(name);
            if (!is5ghzBand(ssid.get("band"))) {
                twoPointFour.add(name);
            }
        }
        return include5ghz ? names : twoPointFour;
    }

    static int wlanEntryCount(MacFilterState filter, String ssidName) {
        int count = 0;
        for (Map<String, Object> entry : filter.entries) {
            if (ssidName.equals(entry.get("ssid"))) count++;
        }
        return count;
    }

    void postFilter(String path, String page, Map<String, String> data)
            throws RouterException {
        requestPage(path, "POST", data, resolve(page), true, false, timeoutMs);
    }

    static void setFilterEnabled(
            RouterClient client,
            String page,
            MacFilterState state,
            String rightField,
            String policyField,
            String setPath
    ) throws RouterException {
        if (state.token == null || state.token.isEmpty()) {
            throw new RouterException(
                    "Could not read the router's MAC filter token. Refresh and try again."
            );
        }
        LinkedHashMap<String, String> form = new LinkedHashMap<>();
        form.put(rightField, "1");
        form.put(policyField, "0");
        form.put("x.X_HW_Token", state.token);
        client.postFilter(setPath, page, form);
    }

    static void sleepBriefly() {
        try {
            Thread.sleep(350L);
        } catch (InterruptedException exc) {
            Thread.currentThread().interrupt();
        }
    }

    static Map<String, Object> blockResult(
            String mac,
            String name,
            FilterSnapshot snapshot,
            List<Map<String, Object>> steps,
            String warning,
            String error,
            boolean include5ghz
    ) {
        List<String> activeSsids = requiredSsids(snapshot, include5ghz);
        boolean globalActive = snapshot.global.enabled
                && "blacklist".equals(snapshot.global.mode)
                && hasGlobalEntry(snapshot, mac);
        boolean wifiComplete = true;
        for (String ssid : activeSsids) {
            if (!wlanHasEntry(snapshot, mac, ssid)) {
                wifiComplete = false;
                break;
            }
        }
        boolean wifiActive = snapshot.wlan.enabled
                && "blacklist".equals(snapshot.wlan.mode)
                && wifiComplete;
        boolean blocked = globalActive && wifiActive;
        if (!blocked && (warning == null || warning.isEmpty())) {
            warning = "The router did not confirm the block on both filters. "
                    + "Refresh to check the current state before assuming the "
                    + "device is blocked.";
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("mac", mac);
        result.put("name", name);
        result.put("blocked", blocked);
        result.put("verified", blocked);
        result.put("warning", warning);
        result.put("error", error);
        result.put("include_5ghz", include5ghz);
        result.put("required_ssids", activeSsids);
        result.put("steps", steps);
        result.put("filters", publicFilters(snapshot));
        return result;
    }

    Map<String, Object> blockDevice(
            String mac,
            boolean confirmFilters,
            Set<String> extraSelfIps
    ) throws RouterException {
        return blockDevice(mac, confirmFilters, extraSelfIps, false);
    }

    Map<String, Object> blockDevice(
            String mac,
            boolean confirmFilters,
            Set<String> extraSelfIps,
            boolean include5ghz
    ) throws RouterException {
        String targetMac = validMac(mac);
        if (targetMac.isEmpty()) {
            throw new ValidationException("Choose a device with a valid MAC address.");
        }
        if ("00:00:00:00:00:00".equals(targetMac) || isMulticastMac(targetMac)) {
            throw new ValidationException(
                    "That is not a valid device MAC address, so it cannot be blocked."
            );
        }

        FilterSnapshot snapshot = readFilters();
        requireBlacklist(snapshot);
        if (snapshot.global.token.isEmpty() || snapshot.wlan.token.isEmpty()) {
            throw new RouterException(
                    "Could not read the router's MAC filter token. Refresh and try again."
            );
        }

        Map<String, Object> system = getSystemInfo();
        String routerMac = validMac(
                ((Map<?, ?>) system.get("device")).get("mac")
        );
        if (routerMac.isEmpty()) {
            throw new RouterException(
                    "Could not read the router's own MAC address. To avoid "
                            + "disconnecting the router, blocking is unavailable "
                            + "until the router reports it."
            );
        }
        if (targetMac.equals(routerMac)) {
            throw new ValidationException("The router's own MAC address cannot be blocked.");
        }

        List<Map<String, Object>> devices = getDevices();
        Set<String> localIps = localIpv4Addresses();
        if (extraSelfIps != null) localIps.addAll(extraSelfIps);
        Set<String> ownMacs = new HashSet<>();
        for (Map<String, Object> device : devices) {
            String ip = clean(device.get("ip"));
            String deviceMac = validMac(device.get("mac"));
            if (!deviceMac.isEmpty() && localIps.contains(ip)) {
                ownMacs.add(deviceMac);
            }
        }
        if (ownMacs.contains(targetMac)) {
            throw new ValidationException(
                    "That is the device running this dashboard. It cannot block itself."
            );
        }

        String name = "";
        for (Map<String, Object> device : devices) {
            if (targetMac.equals(device.get("mac"))) {
                name = clean(device.get("name"));
                break;
            }
        }

        List<String> activeSsids = requiredSsids(snapshot, include5ghz);
        if (!snapshot.wlan.ssids.isEmpty() && activeSsids.isEmpty()) {
            throw new ValidationException(
                    "The router only reported 5 GHz Wi-Fi networks, so a "
                            + "2.4 GHz-only block would not cover Wi-Fi. Turn on "
                            + "5 GHz features in Dashboard settings and try again."
            );
        }
        boolean globalHas = hasGlobalEntry(snapshot, targetMac);
        Map<String, Boolean> wlanHas = new LinkedHashMap<>();
        for (String ssid : activeSsids) {
            wlanHas.put(ssid, wlanHasEntry(snapshot, targetMac, ssid));
        }

        if (!globalHas && snapshot.global.entries.size() >= MACFILTER_LIMIT) {
            throw new ValidationException(
                    "The global MAC filter is full (8 entries). Unblock a "
                            + "device before adding another one."
            );
        }
        for (String ssid : activeSsids) {
            if (!Boolean.TRUE.equals(wlanHas.get(ssid))
                    && wlanEntryCount(snapshot.wlan, ssid) >= MACFILTER_LIMIT) {
                throw new ValidationException(
                        "The Wi-Fi MAC filter for " + ssid + " is full (8 entries). "
                                + "Unblock a device before adding another one."
                );
            }
        }

        boolean filtersDisabled = !(snapshot.global.enabled && snapshot.wlan.enabled);
        if (filtersDisabled && !confirmFilters) {
            throw new FilterConfirmationException(
                    "MAC filtering is off. Confirm that you want to turn on both "
                            + "the global and Wi-Fi filters in blacklist mode before "
                            + "blocking this device."
            );
        }

        List<Map<String, Object>> steps = new ArrayList<>();
        if (filtersDisabled) {
            try {
                if (!snapshot.global.enabled) {
                    setFilterEnabled(
                            this,
                            MACFILTER_PAGE,
                            snapshot.global,
                            "x.MacFilterRight",
                            "x.MacFilterPolicy",
                            GLOBAL_FILTER_SET
                    );
                    steps.add(map("filter", "global", "action", "enable", "ok", true));
                }
                if (!snapshot.wlan.enabled) {
                    setFilterEnabled(
                            this,
                            WLAN_MACFILTER_PAGE,
                            snapshot.wlan,
                            "x.WlanMacFilterRight",
                            "x.WlanMacFilterPolicy",
                            WLAN_FILTER_SET
                    );
                    steps.add(map("filter", "wifi", "action", "enable", "ok", true));
                }
            } catch (RouterException exc) {
                snapshot = readFilters();
                steps.add(map(
                        "filter", "filters", "action", "enable", "ok", false,
                        "message", exc.getMessage()
                ));
                return blockResult(
                        targetMac, name, snapshot, steps,
                        "The router did not confirm that MAC filtering was turned "
                                + "on (" + exc.getMessage() + "). No device was blocked.",
                        null,
                        include5ghz
                );
            }

            snapshot = readFilters();
            if (!snapshot.global.enabled
                    || !snapshot.wlan.enabled
                    || !"blacklist".equals(snapshot.global.mode)
                    || !"blacklist".equals(snapshot.wlan.mode)) {
                steps.add(map("filter", "filters", "action", "verify", "ok", false));
                return blockResult(
                        targetMac, name, snapshot, steps,
                        "The router did not confirm that both MAC filters are on "
                                + "in blacklist mode. No device was blocked.",
                        null,
                        include5ghz
                );
            }
            steps.add(map("filter", "filters", "action", "verify", "ok", true));
        }

        if (!hasGlobalEntry(snapshot, targetMac)) {
            try {
                LinkedHashMap<String, String> form = new LinkedHashMap<>();
                form.put("x.SourceMACAddress", targetMac);
                form.put("x.X_HW_Token", snapshot.global.token);
                postFilter(GLOBAL_FILTER_ADD, MACFILTER_PAGE, form);
                boolean verified = false;
                for (int attempt = 0; attempt < 2; attempt++) {
                    if (attempt > 0) sleepBriefly();
                    snapshot.global = readGlobalFilter();
                    if (hasGlobalEntry(snapshot, targetMac)) {
                        verified = true;
                        break;
                    }
                }
                steps.add(map(
                        "filter", "global", "action", "add", "ok", verified
                ));
                if (!verified) {
                    snapshot = readFilters();
                    return blockResult(
                            targetMac, name, snapshot, steps,
                            "The router did not confirm the global MAC filter "
                                    + "entry. The device is not fully blocked.",
                            "The global MAC filter entry was not confirmed.",
                            include5ghz
                    );
                }
            } catch (RouterException exc) {
                snapshot = readFilters();
                steps.add(map(
                        "filter", "global", "action", "add", "ok", false,
                        "message", exc.getMessage()
                ));
                return blockResult(
                        targetMac, name, snapshot, steps,
                        "The router did not accept the global MAC filter entry. "
                                + "The device is not blocked.",
                        exc.getMessage(),
                        include5ghz
                );
            }
        } else {
            steps.add(map("filter", "global", "action", "already", "ok", true));
        }

        for (String ssid : activeSsids) {
            if (wlanHasEntry(snapshot, targetMac, ssid)) {
                steps.add(map(
                        "filter", "wifi", "ssid", ssid, "action", "already", "ok", true
                ));
                continue;
            }
            try {
                if (snapshot.wlan.token.isEmpty()) {
                    throw new RouterException("Could not read the Wi-Fi MAC filter token.");
                }
                LinkedHashMap<String, String> form = new LinkedHashMap<>();
                form.put("x.SourceMACAddress", targetMac);
                form.put("x.SSIDName", ssid);
                form.put("x.Enable", "1");
                form.put("x.X_HW_Token", snapshot.wlan.token);
                postFilter(WLAN_FILTER_ADD, WLAN_MACFILTER_PAGE, form);
                boolean verified = false;
                for (int attempt = 0; attempt < 2; attempt++) {
                    if (attempt > 0) sleepBriefly();
                    snapshot.wlan = readWlanFilter();
                    if (wlanHasEntry(snapshot, targetMac, ssid)) {
                        verified = true;
                        break;
                    }
                }
                steps.add(map(
                        "filter", "wifi", "ssid", ssid, "action", "add", "ok", verified
                ));
            } catch (RouterException exc) {
                snapshot.wlan = readWlanFilter();
                steps.add(map(
                        "filter", "wifi", "ssid", ssid, "action", "add", "ok", false,
                        "message", exc.getMessage()
                ));
            }
        }

        FilterSnapshot finalSnapshot = readFilters();
        Map<String, Object> result = blockResult(
                targetMac, name, finalSnapshot, steps, null, null, include5ghz
        );
        if (!Boolean.TRUE.equals(result.get("blocked"))) {
            List<String> missing = new ArrayList<>();
            for (String ssid : activeSsids) {
                if (!wlanHasEntry(finalSnapshot, targetMac, ssid)) {
                    missing.add(ssid);
                }
            }
            if (!missing.isEmpty()) {
                result.put(
                        "warning",
                        "The device is only partly blocked. Missing Wi-Fi filter "
                                + "entries: " + String.join(", ", missing)
                                + ". Unblock and retry, or check the router's filter pages."
                );
            }
        }
        return result;
    }

    Map<String, Object> unblockDevice(String mac) throws RouterException {
        String targetMac = validMac(mac);
        if (targetMac.isEmpty()) {
            throw new ValidationException("Choose a device with a valid MAC address.");
        }

        FilterSnapshot snapshot = readFilters();
        requireBlacklist(snapshot);

        List<Map<String, Object>> globalMatches = new ArrayList<>();
        for (Map<String, Object> entry : snapshot.global.entries) {
            if (targetMac.equals(entry.get("mac"))) {
                globalMatches.add(new LinkedHashMap<>(entry));
            }
        }
        List<Map<String, Object>> wlanMatches = new ArrayList<>();
        for (Map<String, Object> entry : snapshot.wlan.entries) {
            if (targetMac.equals(entry.get("mac"))) {
                wlanMatches.add(new LinkedHashMap<>(entry));
            }
        }
        List<Map<String, Object>> steps = new ArrayList<>();
        if (globalMatches.isEmpty() && wlanMatches.isEmpty()) {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("mac", targetMac);
            result.put("unblocked", true);
            result.put("verified", true);
            result.put("warning", "This device is not in either MAC filter, so nothing was changed.");
            result.put("steps", steps);
            result.put("filters", publicFilters(snapshot));
            return result;
        }

        for (Map<String, Object> entry : globalMatches) {
            String domain = clean(entry.get("domain"));
            MacFilterState current = readGlobalFilter();
            boolean exists = false;
            for (Map<String, Object> item : current.entries) {
                if (domain.equals(item.get("domain"))) {
                    exists = true;
                    break;
                }
            }
            if (!exists) continue;
            if (current.token.isEmpty()) {
                steps.add(map(
                        "filter", "global", "action", "delete", "ok", false,
                        "message", "Missing router token."
                ));
                continue;
            }
            try {
                LinkedHashMap<String, String> form = new LinkedHashMap<>();
                form.put(domain, "");
                form.put("x.X_HW_Token", current.token);
                postFilter(GLOBAL_FILTER_DEL, MACFILTER_PAGE, form);
                for (int attempt = 0; attempt < 2; attempt++) {
                    if (attempt > 0) sleepBriefly();
                    snapshot.global = readGlobalFilter();
                    if (!hasGlobalEntry(snapshot, targetMac)) break;
                }
                boolean verified = !hasGlobalEntry(snapshot, targetMac);
                steps.add(map(
                        "filter", "global", "action", "delete", "ok", verified
                ));
            } catch (RouterException exc) {
                steps.add(map(
                        "filter", "global", "action", "delete", "ok", false,
                        "message", exc.getMessage()
                ));
            }
        }

        for (Map<String, Object> entry : wlanMatches) {
            String domain = clean(entry.get("domain"));
            MacFilterState current = readWlanFilter();
            boolean exists = false;
            for (Map<String, Object> item : current.entries) {
                if (domain.equals(item.get("domain"))) {
                    exists = true;
                    break;
                }
            }
            if (!exists) continue;
            if (current.token.isEmpty()) {
                steps.add(map(
                        "filter", "wifi", "ssid", clean(entry.get("ssid")),
                        "action", "delete", "ok", false,
                        "message", "Missing router token."
                ));
                continue;
            }
            try {
                LinkedHashMap<String, String> form = new LinkedHashMap<>();
                form.put(domain, "");
                form.put("x.X_HW_Token", current.token);
                postFilter(WLAN_FILTER_DEL, WLAN_MACFILTER_PAGE, form);
                for (int attempt = 0; attempt < 2; attempt++) {
                    if (attempt > 0) sleepBriefly();
                    snapshot.wlan = readWlanFilter();
                    boolean existsNow = false;
                    for (Map<String, Object> item : snapshot.wlan.entries) {
                        if (domain.equals(item.get("domain"))) {
                            existsNow = true;
                            break;
                        }
                    }
                    if (!existsNow) break;
                }
                boolean stillPresent = false;
                for (Map<String, Object> item : snapshot.wlan.entries) {
                    if (domain.equals(item.get("domain"))) {
                        stillPresent = true;
                        break;
                    }
                }
                steps.add(map(
                        "filter", "wifi", "ssid", clean(entry.get("ssid")),
                        "action", "delete", "ok", !stillPresent
                ));
            } catch (RouterException exc) {
                steps.add(map(
                        "filter", "wifi", "ssid", clean(entry.get("ssid")),
                        "action", "delete", "ok", false,
                        "message", exc.getMessage()
                ));
            }
        }

        FilterSnapshot finalSnapshot = readFilters();
        boolean verified = true;
        for (Map<String, Object> entry : finalSnapshot.global.entries) {
            if (targetMac.equals(entry.get("mac"))) verified = false;
        }
        for (Map<String, Object> entry : finalSnapshot.wlan.entries) {
            if (targetMac.equals(entry.get("mac"))) verified = false;
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("mac", targetMac);
        result.put("unblocked", verified);
        result.put("verified", verified);
        result.put(
                "warning",
                verified
                        ? null
                        : "The router did not confirm that every filter entry was "
                                + "removed. Refresh and try again."
        );
        result.put("steps", steps);
        result.put("filters", publicFilters(finalSnapshot));
        return result;
    }

    // ------------------------------------------------------------------
    // JavaScript parsing helpers
    // ------------------------------------------------------------------

    static String jsUnescape(String value) {
        if (value == null) return "";
        StringBuilder out = new StringBuilder(value.length());
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c != '\\' || i + 1 >= value.length()) {
                out.append(c);
                continue;
            }
            char next = value.charAt(i + 1);
            if (next == 'x' && i + 3 < value.length()) {
                String hex = value.substring(i + 2, i + 4);
                try {
                    out.append((char) Integer.parseInt(hex, 16));
                    i += 3;
                    continue;
                } catch (NumberFormatException ignored) {
                    // Fall through and keep the backslash.
                }
            } else if (next == 'u' && i + 5 < value.length()) {
                String hex = value.substring(i + 2, i + 6);
                try {
                    out.append((char) Integer.parseInt(hex, 16));
                    i += 5;
                    continue;
                } catch (NumberFormatException ignored) {
                    // Fall through and keep the backslash.
                }
            }
            switch (next) {
                case 'n': out.append('\n'); break;
                case 'r': out.append('\r'); break;
                case 't': out.append('\t'); break;
                case 'b': out.append('\b'); break;
                case 'f': out.append('\f'); break;
                case 'v': out.append('\u000b'); break;
                case '0': out.append('\0'); break;
                default: out.append(next);
            }
            i++;
        }
        return htmlUnescape(out.toString());
    }

    private static String htmlUnescape(String value) {
        if (value.indexOf('&') < 0) return value;
        Matcher matcher = Pattern.compile("&(#x?[0-9A-Fa-f]+|[a-zA-Z]+);").matcher(value);
        StringBuffer out = new StringBuffer();
        while (matcher.find()) {
            String entity = matcher.group(1);
            String replacement = null;
            if (entity.startsWith("#x") || entity.startsWith("#X")) {
                try {
                    replacement = new String(Character.toChars(Integer.parseInt(entity.substring(2), 16)));
                } catch (Exception ignored) { }
            } else if (entity.startsWith("#")) {
                try {
                    replacement = new String(Character.toChars(Integer.parseInt(entity.substring(1))));
                } catch (Exception ignored) { }
            } else {
                if ("amp".equals(entity)) replacement = "&";
                else if ("lt".equals(entity)) replacement = "<";
                else if ("gt".equals(entity)) replacement = ">";
                else if ("quot".equals(entity)) replacement = "\"";
                else if ("apos".equals(entity)) replacement = "'";
                else if ("nbsp".equals(entity)) replacement = "\u00a0";
            }
            if (replacement == null) replacement = matcher.group(0);
            matcher.appendReplacement(out, Matcher.quoteReplacement(replacement));
        }
        matcher.appendTail(out);
        return out.toString();
    }

    static String extractJsArray(String text, String varName) {
        Pattern pattern = Pattern.compile(
                "(?:var\\s+)?" + Pattern.quote(varName) + "\\s*=\\s*new\\s+Array\\s*\\("
        );
        Matcher match = pattern.matcher(text);
        if (!match.find()) return null;

        int start = match.end() - 1;
        int depth = 0;
        boolean inString = false;
        boolean escaped = false;
        char quote = 0;

        for (int index = start; index < text.length(); index++) {
            char c = text.charAt(index);
            if (inString) {
                if (escaped) escaped = false;
                else if (c == '\\') escaped = true;
                else if (c == quote) inString = false;
            } else {
                if (c == '"' || c == '\'') {
                    inString = true;
                    quote = c;
                } else if (c == '(') {
                    depth++;
                } else if (c == ')') {
                    depth--;
                    if (depth == 0) return text.substring(start + 1, index);
                }
            }
        }
        return null;
    }

    static List<List<String>> parseJsNewObjects(String content, String constructor) {
        List<List<String>> objects = new ArrayList<>();
        if (content == null) return objects;
        Pattern pattern = Pattern.compile(
                "new\\s+" + Pattern.quote(constructor) + "\\s*\\(",
                Pattern.CASE_INSENSITIVE
        );
        Matcher match = pattern.matcher(content);
        while (match.find()) {
            int index = match.end();
            int depth = 1;
            boolean inString = false;
            boolean escaped = false;
            char quote = 0;
            int argsStart = index;

            while (index < content.length() && depth > 0) {
                char c = content.charAt(index);
                if (inString) {
                    if (escaped) escaped = false;
                    else if (c == '\\') escaped = true;
                    else if (c == quote) inString = false;
                } else {
                    if (c == '"' || c == '\'') {
                        inString = true;
                        quote = c;
                    } else if (c == '(') {
                        depth++;
                    } else if (c == ')') {
                        depth--;
                    }
                }
                index++;
            }
            objects.add(splitJsArgs(content.substring(argsStart, index - 1)));
        }
        return objects;
    }

    static List<String> splitJsArgs(String args) {
        List<String> values = new ArrayList<>();
        StringBuilder current = new StringBuilder();
        boolean inString = false;
        boolean escaped = false;
        char quote = 0;
        int depth = 0;

        for (int i = 0; i < args.length(); i++) {
            char c = args.charAt(i);
            if (inString) {
                current.append(c);
                if (escaped) escaped = false;
                else if (c == '\\') escaped = true;
                else if (c == quote) inString = false;
            } else {
                if (c == '"' || c == '\'') {
                    inString = true;
                    quote = c;
                    current.append(c);
                } else if (c == '(' || c == '[' || c == '{') {
                    depth++;
                    current.append(c);
                } else if (c == ')' || c == ']' || c == '}') {
                    depth--;
                    current.append(c);
                } else if (c == ',' && depth == 0) {
                    values.add(current.toString().trim());
                    current.setLength(0);
                } else {
                    current.append(c);
                }
            }
        }
        if (current.length() > 0 || !args.trim().isEmpty()) {
            values.add(current.toString().trim());
        }

        List<String> cleaned = new ArrayList<>();
        for (String raw : values) {
            String value = raw.trim();
            if (value.length() >= 2 && value.charAt(0) == value.charAt(value.length() - 1)
                    && (value.charAt(0) == '"' || value.charAt(0) == '\'')) {
                value = value.substring(1, value.length() - 1);
            }
            cleaned.add(jsUnescape(value));
        }
        return cleaned;
    }

    static String extractJsString(String text, String name, String defaultValue) {
        Pattern pattern = Pattern.compile(
                "(?:var\\s+)?" + Pattern.quote(name) + "\\s*=\\s*(['\"])(.*?)\\1\\s*;",
                Pattern.DOTALL
        );
        Matcher match = pattern.matcher(text);
        if (!match.find()) return defaultValue;
        return jsUnescape(match.group(2));
    }

    static String extractInputValue(String text, String name) {
        Pattern tagPattern = Pattern.compile(
                "<input[^>]*\\bname\\s*=\\s*['\"]" + Pattern.quote(name) + "['\"][^>]*>",
                Pattern.CASE_INSENSITIVE
        );
        Matcher tag = tagPattern.matcher(text);
        if (!tag.find()) return "";
        Pattern valuePattern = Pattern.compile(
                "\\bvalue\\s*=\\s*(['\"])(.*?)\\1",
                Pattern.CASE_INSENSITIVE | Pattern.DOTALL
        );
        Matcher value = valuePattern.matcher(tag.group(0));
        return value.find() ? htmlUnescape(value.group(2)) : "";
    }

    // ------------------------------------------------------------------
    // Small formatting helpers
    // ------------------------------------------------------------------

    static String clean(Object value) {
        String text = value == null ? "" : String.valueOf(value);
        if ("--".equals(text) || "None".equals(text) || "null".equals(text)) return "";
        return text;
    }

    static String formatMac(Object value) {
        String cleaned = clean(value).replaceAll("[^0-9A-Fa-f]", "").toUpperCase(Locale.ROOT);
        if (cleaned.length() == 12) {
            StringBuilder out = new StringBuilder(17);
            for (int i = 0; i < 12; i += 2) {
                if (i > 0) out.append(':');
                out.append(cleaned, i, i + 2);
            }
            return out.toString();
        }
        return clean(value);
    }

    static Integer instanceFromDomain(String domain) {
        Matcher match = Pattern.compile("WLANConfiguration\\.(\\d+)").matcher(domain == null ? "" : domain);
        return match.find() ? Integer.valueOf(match.group(1)) : null;
    }

    static String inferOs(String devType, String hostname) {
        String text = (devType + " " + hostname).toLowerCase(Locale.ROOT);
        if (text.contains("android")) return "Android";
        if (text.contains("iphone") || text.contains("ipad") || text.contains("ios")) return "iOS";
        if (text.contains("msft") || text.contains("windows") || text.contains("desktop-")) return "Windows";
        if (text.contains("linux")) return "Linux";
        if (text.contains("macbook") || text.contains("imac") || text.contains("apple")) return "Apple";
        return "";
    }

    static String encryptionLabel(String value) {
        if ("TKIPandAESEncryption".equals(value)) return "TKIP/AES";
        if ("AESEncryption".equals(value)) return "AES";
        if ("TKIPEncryption".equals(value)) return "TKIP";
        if ("WEPEncryption".equals(value)) return "WEP";
        if ("None".equals(value)) return "None";
        return value == null ? "" : value;
    }

    static String securityLabel(String beaconType, String encryption) {
        String beacon = beaconType == null ? "" : beaconType;
        String base;
        if ("WPAand11i".equals(beacon)) base = "WPA/WPA2";
        else if ("11i".equals(beacon) || "WPA2".equals(beacon)) base = "WPA2";
        else if ("WPA".equals(beacon)) base = "WPA";
        else if ("Basic".equals(beacon)) {
            base = (encryption == null || encryption.isEmpty() || "None".equals(encryption))
                    ? "Open" : "WEP";
        } else if (!beacon.isEmpty()) base = beacon;
        else base = "Unknown";

        if ("Open".equals(base)) return "Open network";
        if ("WEP".equals(base)) return "WEP (legacy)";
        String enc = encryptionLabel(encryption);
        return !enc.isEmpty() && !"None".equals(enc) ? base + " · " + enc : base;
    }

    static String wifiGeneration(String mode) {
        String value = mode == null ? "" : mode.toLowerCase(Locale.ROOT);
        if (value.contains("11ax")) return "Wi-Fi 6";
        if (value.contains("11ac")) return "Wi-Fi 5";
        if (value.equals("11bgn") || value.equals("11bg") || value.equals("11gn") || value.equals("11n")) {
            return "Wi-Fi 4";
        }
        if (value.contains("11a")) return "802.11a";
        if (value.contains("11b") || value.contains("11g")) return "802.11b/g";
        return "";
    }

    static String channelLabel(Object channel) {
        String value = clean(channel);
        return value.isEmpty() || "0".equals(value) ? "Auto" : value;
    }

    // ------------------------------------------------------------------
    // System information
    // ------------------------------------------------------------------

    Map<String, Object> getSystemInfo() throws RouterException {
        String page = requestPage(
                "/html/ssmp/deviceinfo/deviceinfo.asp", "GET", null, null, true, false, timeoutMs
        );
        return parseSystemPage(page);
    }

    Map<String, Object> parseSystemPage(String page) {
        Map<String, String> device = new HashMap<>();
        String array = extractJsArray(page, "deviceInfos");
        if (array != null) {
            List<List<String>> objects = parseJsNewObjects(array, "stDeviceInfo");
            if (!objects.isEmpty()) {
                for (int i = 0; i < SYSTEM_KEYS.length; i++) {
                    List<String> obj = objects.get(0);
                    device.put(SYSTEM_KEYS[i], i < obj.size() ? obj.get(i) : "");
                }
            }
        }

        String ontStatus = "";
        String ontId = "";
        String[] ontArrays = {"ontEPONInfos", "ontInfos"};
        for (String arrayName : ontArrays) {
            String ontArray = extractJsArray(page, arrayName);
            if (ontArray == null) continue;
            List<List<String>> objects = parseJsNewObjects(ontArray, "ONTInfo");
            if (!objects.isEmpty()) {
                List<String> obj = objects.get(0);
                ontId = obj.size() > 1 ? clean(obj.get(1)) : "";
                ontStatus = obj.size() > 2 ? clean(obj.get(2)) : "";
                break;
            }
        }

        Map<String, Object> deviceInfo = new LinkedHashMap<>();
        deviceInfo.put("model", clean(device.get("ModelName")));
        deviceInfo.put("vendor", clean(device.get("VendorID")));
        deviceInfo.put("hardware", clean(device.get("HardwareVersion")));
        deviceInfo.put("software", clean(device.get("SoftwareVersion")));
        deviceInfo.put("serial", clean(device.get("SerialNumber")));
        deviceInfo.put("mac", formatMac(device.get("Mac")));
        deviceInfo.put("description", clean(device.get("Description")));
        deviceInfo.put("release_time", clean(device.get("ReleaseTime")));
        deviceInfo.put("manufacture_info", clean(device.get("ManufactureInfo")));
        deviceInfo.put("alias", clean(device.get("DeviceAlias")));

        Map<String, Object> ont = new LinkedHashMap<>();
        ont.put("status", ontStatus.isEmpty() ? "Unknown" : ontStatus);
        ont.put("id", ontId);
        ont.put("pon_mode", clean(extractJsString(page, "ontPonMode", "")).toUpperCase(Locale.ROOT));

        Map<String, Object> usage = new LinkedHashMap<>();
        usage.put("cpu", clean(extractJsString(page, "cpuUsed", "")));
        usage.put("memory", clean(extractJsString(page, "memUsed", "")));

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("device", deviceInfo);
        result.put("ont", ont);
        result.put("usage", usage);
        result.put("optical_power", clean(extractJsString(page, "opticInfo", "")));
        result.put("router_time", clean(extractJsString(page, "systemdsttime", "")));
        result.put("default_password", "1".equals(extractJsString(page, "IsDefaultPwd", "")));
        return result;
    }

    // ------------------------------------------------------------------
    // Connected devices
    // ------------------------------------------------------------------

    List<Map<String, Object>> getDevices() throws RouterException {
        String page = requestPage(
                "/html/bbsp/common/GetLanUserDevInfo.asp", "GET", null, null, true, false, timeoutMs
        );
        return parseDevicesPage(page);
    }

    List<Map<String, Object>> parseDevicesPage(String page) {
        Map<String, String> wifiModes = new HashMap<>();
        String wifiArray = extractJsArray(page, "WifiWorkingModes");
        if (wifiArray != null) {
            for (List<String> obj : parseJsNewObjects(wifiArray, "stWifiWorkingMode")) {
                if (obj.size() >= 4) {
                    wifiModes.put(formatMac(obj.get(3)).toUpperCase(Locale.ROOT), clean(obj.get(1)));
                }
            }
        }

        List<Map<String, Object>> devices = new ArrayList<>();
        String array = extractJsArray(page, "UserDevinfo");
        if (array == null) return devices;
        Set<String> localIps = localIpv4Addresses();

        for (List<String> obj : parseJsNewObjects(array, "USERDevice")) {
            Map<String, String> raw = new HashMap<>();
            for (int i = 0; i < DEVICE_KEYS.length; i++) {
                raw.put(DEVICE_KEYS[i], i < obj.size() ? obj.get(i) : "");
            }

            String mac = formatMac(raw.get("MacAddr"));
            String hostname = clean(raw.get("HostName"));
            String alias = clean(raw.get("UserDevAlias"));
            String name = !alias.isEmpty() ? alias : (!hostname.isEmpty() ? hostname : "Unknown device");
            String portType = clean(raw.get("PortType")).toUpperCase(Locale.ROOT);
            boolean online = "online".equals(clean(raw.get("DevStatus")).toLowerCase(Locale.ROOT));
            String connection;
            if ("WIFI".equals(portType)) connection = "Wi-Fi";
            else if (portType.contains("ETH")) connection = "Ethernet";
            else {
                String title = clean(raw.get("PortType"));
                connection = title.isEmpty() ? "Other" : titleCase(title);
            }

            String port = clean(raw.get("Port"));
            if ("LAN0".equals(port) || "SSID0".equals(port)) port = "";

            Map<String, Object> device = new LinkedHashMap<>();
            device.put("domain", clean(raw.get("Domain")));
            device.put("name", name);
            device.put("hostname", hostname);
            device.put("alias", alias);
            device.put("ip", clean(raw.get("IpAddr")));
            device.put("mac", mac);
            device.put("online", online);
            device.put(
                    "status",
                    clean(raw.get("DevStatus")).isEmpty() ? "Unknown" : clean(raw.get("DevStatus"))
            );
            device.put("connection", connection);
            device.put("port", port);
            device.put("ip_type", clean(raw.get("IpType")));
            device.put("device_type", clean(raw.get("DevType")));
            device.put("os", inferOs(clean(raw.get("DevType")), hostname));
            device.put("wifi_mode", wifiModes.containsKey(mac.toUpperCase(Locale.ROOT))
                    ? wifiModes.get(mac.toUpperCase(Locale.ROOT)) : "");
            device.put("ipv4", "1".equals(clean(raw.get("IPv4Enabled"))));
            device.put("ipv6", "1".equals(clean(raw.get("IPv6Enabled"))));
            device.put("lease_remaining", clean(raw.get("LeaseTimeRemaining")));
            device.put(
                    "is_self",
                    !clean(raw.get("IpAddr")).isEmpty()
                            && localIps.contains(clean(raw.get("IpAddr")))
            );
            devices.add(device);
        }

        Collections.sort(devices, new Comparator<Map<String, Object>>() {
            @Override
            public int compare(Map<String, Object> left, Map<String, Object> right) {
                boolean leftOnline = Boolean.TRUE.equals(left.get("online"));
                boolean rightOnline = Boolean.TRUE.equals(right.get("online"));
                if (leftOnline != rightOnline) return leftOnline ? -1 : 1;
                String leftName = String.valueOf(left.get("name")).toLowerCase(Locale.ROOT);
                String rightName = String.valueOf(right.get("name")).toLowerCase(Locale.ROOT);
                int byName = leftName.compareTo(rightName);
                if (byName != 0) return byName;
                return String.valueOf(left.get("ip")).compareTo(String.valueOf(right.get("ip")));
            }
        });
        return devices;
    }

    private static String titleCase(String value) {
        StringBuilder out = new StringBuilder(value.length());
        boolean start = true;
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (Character.isWhitespace(c)) {
                start = true;
                out.append(c);
            } else if (start) {
                out.append(Character.toUpperCase(c));
                start = false;
            } else {
                out.append(Character.toLowerCase(c));
            }
        }
        return out.toString();
    }

    // ------------------------------------------------------------------
    // Wi-Fi
    // ------------------------------------------------------------------

    ParsedWifi parseWifiPage(String page) {
        ParsedWifi parsed = new ParsedWifi();

        List<List<String>> wifiObjects = parseJsNewObjects(
                extractJsArray(page, "WlanWifiArr"), "stWlanWifi"
        );
        List<List<String>> wlanObjects = parseJsNewObjects(
                extractJsArray(page, "WlanArr"), "stWlan"
        );
        List<List<String>> pskObjects = parseJsNewObjects(
                extractJsArray(page, "wpaPskKey"), "stPreSharedKey"
        );

        Map<Integer, Map<String, String>> wlanByInstance = new HashMap<>();
        for (List<String> obj : wlanObjects) {
            Map<String, String> raw = new HashMap<>();
            for (int i = 0; i < WLAN_KEYS.length; i++) {
                raw.put(WLAN_KEYS[i], i < obj.size() ? obj.get(i) : "");
            }
            Integer instance = instanceFromDomain(raw.get("domain"));
            if (instance != null) wlanByInstance.put(instance, raw);
        }

        Map<Integer, Map<String, String>> pskByInstance = new HashMap<>();
        for (List<String> obj : pskObjects) {
            Map<String, String> raw = new HashMap<>();
            raw.put("domain", obj.size() > 0 ? obj.get(0) : "");
            raw.put("value", obj.size() > 1 ? obj.get(1) : "");
            raw.put("kpp", obj.size() > 2 ? obj.get(2) : "");
            Integer instance = instanceFromDomain(raw.get("domain"));
            if (instance != null) pskByInstance.put(instance, raw);
        }

        parsed.passwordMask = extractJsString(page, "wifiPasswordMask", "0");
        parsed.hiLinkRoll = extractJsString(page, "HiLinkRoll", "0");
        parsed.kppUsed = extractJsString(page, "kppUsedFlag", "");
        parsed.token = extractInputValue(page, "onttoken");

        for (List<String> obj : wifiObjects) {
            Map<String, String> raw = new HashMap<>();
            for (int i = 0; i < WLAN_WIFI_KEYS.length; i++) {
                raw.put(WLAN_WIFI_KEYS[i], i < obj.size() ? obj.get(i) : "");
            }

            String domain = clean(raw.get("domain"));
            Integer instance = instanceFromDomain(domain);
            Map<String, String> security = instance != null
                    ? wlanByInstance.get(instance) : null;
            if (security == null) security = new HashMap<>();
            Map<String, String> psk = instance != null
                    ? pskByInstance.get(instance) : null;
            if (psk == null) psk = new HashMap<>();

            String beaconType = clean(security.get("BeaconType"));
            String encryption;
            String authMode;
            if ("WPAand11i".equals(beaconType)) {
                encryption = clean(security.get("X_HW_WPAand11iEncryptionModes"));
                authMode = clean(security.get("X_HW_WPAand11iAuthenticationMode"));
            } else if ("11i".equals(beaconType) || "WPA2".equals(beaconType)) {
                encryption = clean(security.get("IEEE11iEncryptionModes"));
                authMode = clean(security.get("IEEE11iAuthenticationMode"));
            } else if ("WPA".equals(beaconType)) {
                encryption = clean(security.get("WPAEncryptionModes"));
                authMode = clean(security.get("WPAAuthenticationMode"));
            } else {
                encryption = clean(security.get("BasicEncryptionModes"));
                authMode = clean(security.get("BasicAuthenticationMode"));
            }

            String lowerLayers = clean(security.get("LowerLayers"));
            Matcher radioMatch = Pattern.compile("Radio\\.(\\d+)").matcher(lowerLayers);
            String mode = clean(raw.get("mode"));
            String modeLower = mode.toLowerCase(Locale.ROOT);
            String band;
            String bandKey;
            if (radioMatch.find()) {
                int radio = Integer.parseInt(radioMatch.group(1));
                if (radio == 1) { band = "2.4 GHz"; bandKey = "2.4g"; }
                else if (radio == 2) { band = "5 GHz"; bandKey = "5g"; }
                else if (radio == 3) { band = "6 GHz"; bandKey = "6g"; }
                else { band = "Wi-Fi"; bandKey = "other"; }
            } else if (modeLower.contains("11ac") || "11a".equals(modeLower) || "11ax".equals(modeLower)) {
                band = "5 GHz";
                bandKey = "5g";
            } else if (modeLower.contains("11b") || modeLower.contains("11g") || modeLower.contains("11n")) {
                band = "2.4 GHz";
                bandKey = "2.4g";
            } else if (instance != null && instance >= 5) {
                band = "5 GHz";
                bandKey = "5g";
            } else {
                band = "Wi-Fi";
                bandKey = "other";
            }

            String pskValue = clean(psk.get("value"));
            boolean passwordMasked = "********".equals(pskValue) || "1".equals(parsed.passwordMask);
            Object password = passwordMasked || pskValue.isEmpty() ? null : pskValue;
            boolean passwordSet = !pskValue.isEmpty();
            boolean enabled = "1".equals(clean(raw.get("enable")))
                    && "1".equals(clean(security.containsKey("enable")
                    ? security.get("enable") : "1"));

            Map<String, Object> network = new LinkedHashMap<>();
            network.put("domain", domain);
            network.put("instance", instance);
            network.put("ssid", clean(raw.get("ssid")).isEmpty() ? "Unnamed network" : clean(raw.get("ssid")));
            network.put("band", band);
            network.put("band_key", bandKey);
            network.put("enabled", enabled);
            network.put("broadcast", "1".equals(clean(security.containsKey("wlHide")
                    ? security.get("wlHide") : "1")));
            network.put("security", securityLabel(beaconType, encryption));
            network.put("beacon_type", beaconType);
            network.put("auth_mode", authMode);
            network.put("encryption", encryptionLabel(encryption));
            network.put("channel", channelLabel(raw.get("channel")));
            network.put("mode", mode);
            network.put("wifi_generation", wifiGeneration(mode));
            network.put("password", password);
            network.put("password_set", passwordSet);
            network.put("password_masked", passwordMasked);
            parsed.networks.add(network);

            Map<String, Object> rawEntry = new LinkedHashMap<>();
            rawEntry.put("wifi", raw);
            rawEntry.put("security", security);
            rawEntry.put("psk", psk);
            parsed.rawByDomain.put(domain, rawEntry);
        }

        final Map<String, Integer> bandOrder = new HashMap<>();
        bandOrder.put("2.4g", 0);
        bandOrder.put("5g", 1);
        bandOrder.put("6g", 2);
        bandOrder.put("other", 3);

        Collections.sort(parsed.networks, new Comparator<Map<String, Object>>() {
            @Override
            public int compare(Map<String, Object> left, Map<String, Object> right) {
                int leftOrder = bandOrder.containsKey(left.get("band_key"))
                        ? bandOrder.get(left.get("band_key")) : 9;
                int rightOrder = bandOrder.containsKey(right.get("band_key"))
                        ? bandOrder.get(right.get("band_key")) : 9;
                if (leftOrder != rightOrder) return leftOrder - rightOrder;
                int leftInstance = left.get("instance") == null
                        ? 99 : ((Integer) left.get("instance"));
                int rightInstance = right.get("instance") == null
                        ? 99 : ((Integer) right.get("instance"));
                return leftInstance - rightInstance;
            }
        });
        return parsed;
    }

    static List<Map<String, Object>> publicNetworks(List<Map<String, Object>> networks) {
        List<Map<String, Object>> result = new ArrayList<>();
        for (Map<String, Object> network : networks) {
            Map<String, Object> copy = new LinkedHashMap<>(network);
            copy.remove("password");
            result.add(copy);
        }
        return result;
    }

    List<Map<String, Object>> getWifi() throws RouterException {
        String page = requestPage(
                "/html/amp/wlanbasic/WlanBasic.asp", "GET", null, null, true, false, timeoutMs
        );
        return publicNetworks(parseWifiPage(page).networks);
    }

    Map<String, Object> getWifiPassword(String domain) throws RouterException {
        String wanted = domain == null ? "" : domain.trim();
        if (wanted.isEmpty()) {
            throw new ValidationException("A Wi-Fi network identifier is required.");
        }
        String page = requestPage(
                "/html/amp/wlanbasic/WlanBasic.asp", "GET", null, null, true, false, timeoutMs
        );
        ParsedWifi parsed = parseWifiPage(page);
        Map<String, Object> target = null;
        for (Map<String, Object> network : parsed.networks) {
            if (wanted.equals(network.get("domain"))) {
                target = network;
                break;
            }
        }
        if (target == null) {
            throw new ValidationException(
                    "That Wi-Fi network is no longer available. Refresh and try again."
            );
        }

        Object password = target.get("password");
        boolean masked = Boolean.TRUE.equals(target.get("password_masked"));
        boolean available = password instanceof String && !((String) password).isEmpty() && !masked;

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("domain", target.get("domain"));
        result.put("ssid", target.get("ssid"));
        result.put("password", available ? password : null);
        result.put("available", available);
        result.put("masked", masked);
        result.put("password_set", target.get("password_set"));
        return result;
    }

    Update validateUpdate(String domain, String ssid, String password, List<Map<String, Object>> networks)
            throws ValidationException {
        String wanted = domain == null ? "" : domain.trim();
        if (wanted.isEmpty()) {
            throw new ValidationException("A Wi-Fi network identifier is required.");
        }

        Map<String, Object> target = null;
        for (Map<String, Object> network : networks) {
            if (wanted.equals(network.get("domain"))) {
                target = network;
                break;
            }
        }
        if (target == null) {
            throw new ValidationException(
                    "That Wi-Fi network is no longer available. Refresh and try again."
            );
        }
        if (!"PSKAuthentication".equals(target.get("auth_mode"))) {
            throw new ValidationException(
                    "This dashboard can only change WPA/WPA2 pre-shared-key networks. "
                            + "Use the router's own settings for this network."
            );
        }

        String networkName = ssid == null ? String.valueOf(target.get("ssid")) : ssid.trim();
        if (networkName.isEmpty()) {
            throw new ValidationException("The network name cannot be empty.");
        }
        if (networkName.length() > 32) {
            throw new ValidationException("The network name must be 32 characters or fewer.");
        }
        for (int i = 0; i < networkName.length(); i++) {
            char c = networkName.charAt(i);
            if (c < 32 || c > 126) {
                throw new ValidationException("The network name must use printable ASCII characters.");
            }
        }

        String key = password == null ? "" : password;
        if (!key.isEmpty()) {
            if (key.length() < 8 || key.length() > 63) {
                throw new ValidationException("The Wi-Fi password must be 8–63 characters.");
            }
            for (int i = 0; i < key.length(); i++) {
                char c = key.charAt(i);
                if (c < 32 || c > 126) {
                    throw new ValidationException(
                            "The Wi-Fi password must use printable ASCII characters."
                    );
                }
            }
            if (!key.equals(key.trim())) {
                throw new ValidationException(
                        "The Wi-Fi password cannot start or end with a space."
                );
            }
        }

        for (Map<String, Object> network : networks) {
            if (!wanted.equals(network.get("domain"))
                    && target.get("band_key").equals(network.get("band_key"))
                    && networkName.equals(network.get("ssid"))) {
                throw new ValidationException(
                        "Another " + target.get("band") + " network already uses that name."
                );
            }
        }

        Update update = new Update();
        update.domain = wanted;
        update.ssid = networkName;
        update.password = key;
        update.target = target;
        return update;
    }

    WifiForm buildWifiForm(ParsedWifi parsed, Update update) throws RouterException {
        Map<String, Object> rawEntry = parsed.rawByDomain.get(update.target.get("domain"));
        if (rawEntry == null) {
            throw new RouterException("The router's Wi-Fi settings changed. Refresh and try again.");
        }

        @SuppressWarnings("unchecked")
        Map<String, String> wifi = (Map<String, String>) rawEntry.get("wifi");
        @SuppressWarnings("unchecked")
        Map<String, String> security = (Map<String, String>) rawEntry.get("security");
        @SuppressWarnings("unchecked")
        Map<String, String> psk = (Map<String, String>) rawEntry.get("psk");

        String beaconType = clean(security.get("BeaconType"));
        if (beaconType.isEmpty()) {
            throw new RouterException(
                    "This router did not expose its Wi-Fi security mode, so the "
                            + "settings cannot be changed safely."
            );
        }

        LinkedHashMap<String, String> data = new LinkedHashMap<>();
        data.put("x.X_HW_Token", parsed.token);
        data.put("y.Enable", emptyThen(clean(wifi.get("enable")), "1"));
        data.put("y.SSIDAdvertisementEnabled", emptyThen(clean(security.get("wlHide")), "1"));
        data.put("y.SSID", update.ssid);
        data.put("y.X_HW_AssociateNum", emptyThen(clean(security.get("DeviceNum")), "32"));
        data.put("y.BeaconType", beaconType);
        if (!clean(security.get("WPARekey")).isEmpty()) {
            data.put("y.X_HW_GroupRekey", clean(security.get("WPARekey")));
        }

        if ("WPAand11i".equals(beaconType)) {
            data.put(
                    "y.X_HW_WPAand11iAuthenticationMode",
                    emptyThen(clean(security.get("X_HW_WPAand11iAuthenticationMode")), "PSKAuthentication")
            );
            data.put(
                    "y.X_HW_WPAand11iEncryptionModes",
                    emptyThen(clean(security.get("X_HW_WPAand11iEncryptionModes")), "TKIPandAESEncryption")
            );
        } else if ("11i".equals(beaconType) || "WPA2".equals(beaconType)) {
            data.put(
                    "y.IEEE11iAuthenticationMode",
                    emptyThen(clean(security.get("IEEE11iAuthenticationMode")), "PSKAuthentication")
            );
            data.put(
                    "y.IEEE11iEncryptionModes",
                    emptyThen(clean(security.get("IEEE11iEncryptionModes")), "AESEncryption")
            );
        } else if ("WPA".equals(beaconType)) {
            data.put(
                    "y.WPAAuthenticationMode",
                    emptyThen(clean(security.get("WPAAuthenticationMode")), "PSKAuthentication")
            );
            data.put(
                    "y.WPAEncryptionModes",
                    emptyThen(clean(security.get("WPAEncryptionModes")), "TKIPEncryption")
            );
        } else if ("Basic".equals(beaconType)) {
            data.put(
                    "y.BasicAuthenticationMode",
                    emptyThen(clean(security.get("BasicAuthenticationMode")), "None")
            );
            data.put(
                    "y.BasicEncryptionModes",
                    emptyThen(clean(security.get("BasicEncryptionModes")), "None")
            );
        }

        boolean pskAuth = "PSKAuthentication".equals(update.target.get("auth_mode"));
        String keyValue = "";
        if (pskAuth) {
            String currentPsk = clean(psk.get("value"));
            if (!update.password.isEmpty()) keyValue = update.password;
            else if (!currentPsk.isEmpty() && !"********".equals(currentPsk)) keyValue = currentPsk;
            else {
                throw new ValidationException(
                        "The router hides this network's current password. Enter a new "
                                + "password to save changes to this network."
                );
            }

            data.put("k.PreSharedKey", keyValue);
            if ("1".equals(parsed.kppUsed)) data.put("k.KeyPassphrase", keyValue);
        } else if (!update.password.isEmpty()) {
            if ("Basic".equals(beaconType)) {
                throw new ValidationException(
                        "This network is open or uses WEP. Change its security mode in "
                                + "the router's own settings before setting a WPA password."
                );
            }
            throw new ValidationException(
                    "This network does not use a WPA pre-shared key. Change its "
                            + "security mode in the router's own settings first."
            );
        }

        if (pskAuth && "1".equals(parsed.hiLinkRoll)) {
            String encryptionMode = firstNonEmpty(
                    data.get("y.X_HW_WPAand11iEncryptionModes"),
                    data.get("y.IEEE11iEncryptionModes"),
                    data.get("y.WPAEncryptionModes"),
                    data.get("y.BasicEncryptionModes"),
                    "TKIPandAESEncryption"
            );
            String coverBeacon = "WPA2".equals(beaconType) ? "11i" : beaconType;
            data.put("w.SSID", update.ssid);
            data.put("w.Enable", emptyThen(clean(wifi.get("enable")), "1"));
            data.put("w.Standard", clean(wifi.get("mode")));
            data.put("w.SSIDAdvertisementEnabled", emptyThen(clean(security.get("wlHide")), "1"));
            data.put("w.WMMEnable", emptyThen(clean(security.get("wmmEnable")), "1"));
            data.put("w.MaxAssociateNum", emptyThen(clean(security.get("DeviceNum")), "32"));
            data.put("w.BasicAuthenticationMode", "None");
            data.put("w.BasicEncryptionModes", encryptionMode);
            data.put("w.WPAAuthenticationMode", "PSKAuthentication");
            data.put("w.WPAEncryptionModes", encryptionMode);
            data.put("w.IEEE11iAuthenticationMode", "PSKAuthentication");
            data.put("w.IEEE11iEncryptionModes", encryptionMode);
            data.put("w.MixAuthenticationMode", "PSKAuthentication");
            data.put("w.MixEncryptionModes", encryptionMode);
            data.put("w.BeaconType", coverBeacon);
            data.put("w.WEPEncryptionLevel", emptyThen(clean(security.get("EncryptionLevel")), "104-bit"));
            data.put("w.WEPKeyIndex", emptyThen(clean(security.get("KeyIndex")), "1"));
            data.put("w.Key", keyValue);
            if (update.target.get("instance") != null) {
                data.put("w.SsidInst", String.valueOf(update.target.get("instance")));
            }
        }

        String url = "set.cgi?y=" + urlEncode(update.target.get("domain").toString(), ".");
        if ("1".equals(parsed.hiLinkRoll)) {
            url = "set.cgi?w=InternetGatewayDevice.X_HW_DEBUG.AMP.WifiCoverSetWlanBasic"
                    + "&y=" + urlEncode(update.target.get("domain").toString(), ".");
        }
        if (pskAuth) {
            url += "&k=" + urlEncode(update.target.get("domain") + ".PreSharedKey.1", ".");
        }
        url += "&RequestFile=html/amp/wlanbasic/WlanBasic.asp";

        WifiForm form = new WifiForm();
        form.url = url;
        form.data = data;
        return form;
    }

    static String firstNonEmpty(String... values) {
        for (String value : values) {
            if (value != null && !value.isEmpty()) return value;
        }
        return "";
    }

    static String emptyThen(String value, String fallback) {
        return value == null || value.isEmpty() ? fallback : value;
    }

    Map<String, Object> setWifi(String domain, String ssid, String password) throws RouterException {
        String page = requestPage(
                "/html/amp/wlanbasic/WlanBasic.asp", "GET", null, null, true, false, timeoutMs
        );
        ParsedWifi parsed = parseWifiPage(page);
        if (parsed.token.isEmpty()) {
            throw new RouterException(
                    "Could not read the router's security token. Refresh and try again."
            );
        }

        Update update = validateUpdate(domain, ssid, password, parsed.networks);

        List<Map<String, Object>> results = new ArrayList<>();
        String warning = null;
        List<Map<String, Object>> latestNetworks = parsed.networks;

        @SuppressWarnings("unchecked")
        Map<String, String> psk = (Map<String, String>) parsed.rawByDomain
                .get(update.target.get("domain")).get("psk");
        String currentPsk = clean(psk.get("value"));
        boolean passwordChanged = !update.password.isEmpty()
                && ("********".equals(currentPsk)
                || "1".equals(parsed.passwordMask)
                || !update.password.equals(currentPsk));

        if (update.ssid.equals(update.target.get("ssid")) && !passwordChanged) {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("domain", update.target.get("domain"));
            result.put("band", update.target.get("band"));
            result.put("ssid", update.target.get("ssid"));
            result.put("ok", true);
            result.put("changed", false);
            result.put("verified", true);
            result.put("message", "No changes to save.");
            results.add(result);

            Map<String, Object> response = new LinkedHashMap<>();
            response.put("results", results);
            response.put("wifi", publicNetworks(latestNetworks));
            response.put("warning", null);
            return response;
        }

        WifiForm form = buildWifiForm(parsed, update);
        try {
            requestPage(
                    "/html/amp/wlanbasic/" + form.url,
                    "POST",
                    form.data,
                    resolve("/html/amp/wlanbasic/WlanBasic.asp"),
                    true,
                    false,
                    timeoutMs
            );
        } catch (SessionExpiredException exc) {
            throw exc;
        } catch (RouterException exc) {
            if (exc.getMessage() != null && exc.getMessage().startsWith("Could not reach")) {
                throw new RouterException(
                        "Lost contact with the router while applying the change. It "
                                + "may have restarted Wi-Fi; reconnect and refresh to check."
                );
            }
            throw exc;
        }

        boolean verified = false;
        ParsedWifi after = parsed;
        long[] delays = {450L, 1600L};
        for (long delay : delays) {
            try {
                Thread.sleep(delay);
            } catch (InterruptedException exc) {
                Thread.currentThread().interrupt();
                break;
            }
            String afterPage = requestPage(
                    "/html/amp/wlanbasic/WlanBasic.asp", "GET", null, null, true, false, timeoutMs
            );
            after = parseWifiPage(afterPage);
            latestNetworks = after.networks;

            Map<String, Object> afterTarget = null;
            for (Map<String, Object> network : after.networks) {
                if (update.target.get("domain").equals(network.get("domain"))) {
                    afterTarget = network;
                    break;
                }
            }
            if (afterTarget == null) continue;
            if (!update.ssid.equals(afterTarget.get("ssid"))) continue;
            if (passwordChanged && !Boolean.TRUE.equals(afterTarget.get("password_masked"))) {
                if (!update.password.equals(afterTarget.get("password"))) continue;
            }
            verified = true;
            break;
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("domain", update.target.get("domain"));
        result.put("band", update.target.get("band"));
        result.put("ssid", update.ssid);
        result.put("ok", true);
        result.put("changed", true);
        result.put("verified", verified);
        result.put("password_changed", passwordChanged);
        if (!verified) {
            warning = "The router accepted the change but did not confirm it yet. "
                    + "Refresh in a moment to check the current settings.";
            result.put("message", warning);
        } else {
            result.put("message", "Wi-Fi settings updated.");
            parsed = after;
        }
        results.add(result);

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("results", results);
        response.put("wifi", publicNetworks(latestNetworks));
        response.put("warning", warning);
        return response;
    }

    static Map<String, Object> map(Object... pairs) {
        Map<String, Object> result = new LinkedHashMap<>();
        for (int i = 0; i + 1 < pairs.length; i += 2) {
            result.put(String.valueOf(pairs[i]), pairs[i + 1]);
        }
        return result;
    }
}
