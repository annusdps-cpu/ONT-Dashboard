package io.github.annusdpscpu.ontdashboard;

import java.util.Collections;
import java.util.List;
import java.util.Map;

/** Desktop-only end-to-end check against the local fake router. */
public final class JavaHttpCheck {
    private static void requireAllStepsOk(List<Map<String, Object>> steps, String action) {
        if (steps.isEmpty()) {
            throw new AssertionError(action + " reported no steps");
        }
        for (Map<String, Object> step : steps) {
            if (!Boolean.TRUE.equals(step.get("ok"))) {
                throw new AssertionError(action + " step failed: " + step);
            }
        }
    }

    public static void main(String[] args) throws Exception {
        int port = Integer.parseInt(args[0]);
        RouterClient client = new RouterClient("http://127.0.0.1:" + port, 5);

        client.login("admin", "correct");
        Map<String, Object> system = client.getSystemInfo();
        List<Map<String, Object>> devices = client.getDevices();
        List<Map<String, Object>> wifi = client.getWifi();
        String domain = "InternetGatewayDevice.LANDevice.1.WLANConfiguration.1";

        if (!"HS8145C5".equals(((Map<?, ?>) system.get("device")).get("model"))) {
            throw new AssertionError("system model");
        }
        if (devices.size() != 3) throw new AssertionError("device count");
        if (wifi.size() != 2) throw new AssertionError("wifi count");
        if (!"Home 2.4".equals(wifi.get(0).get("ssid"))) throw new AssertionError("wifi ssid");

        Map<String, Object> initialFilters = client.getMacFilters();
        Map<?, ?> initialGlobal = (Map<?, ?>) initialFilters.get("global");
        Map<?, ?> initialWlan = (Map<?, ?>) initialFilters.get("wlan");
        if (!Boolean.FALSE.equals(initialGlobal.get("enabled"))) {
            throw new AssertionError("global filter should start off");
        }
        if (!Boolean.FALSE.equals(initialWlan.get("enabled"))) {
            throw new AssertionError("wlan filter should start off");
        }
        if (initialGlobal.containsKey("token") || initialWlan.containsKey("token")) {
            throw new AssertionError("filter token leaked");
        }
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> ssids = (List<Map<String, Object>>) initialWlan.get("ssids");
        if (ssids.size() != 2) throw new AssertionError("active ssid count");

        String blockMac = "02:00:00:00:00:03";
        boolean refused = false;
        try {
            client.blockDevice(blockMac, false, null);
        } catch (RouterClient.FilterConfirmationException exc) {
            refused = true;
        }
        if (!refused) throw new AssertionError("filter confirmation was not required");

        boolean routerRefused = false;
        try {
            client.blockDevice("02:00:00:00:00:04", false, null);
        } catch (RouterClient.ValidationException exc) {
            routerRefused = true;
        }
        if (!routerRefused) throw new AssertionError("router self-block was not refused");

        boolean selfRefused = false;
        try {
            client.blockDevice(
                    "02:00:00:00:00:02",
                    false,
                    Collections.singleton("192.168.100.67")
            );
        } catch (RouterClient.ValidationException exc) {
            selfRefused = true;
        }
        if (!selfRefused) throw new AssertionError("dashboard self-block was not refused");

        Map<String, Object> block = client.blockDevice(blockMac, true, null, true);
        if (!Boolean.TRUE.equals(block.get("blocked"))) {
            throw new AssertionError("block not verified");
        }
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> blockSteps =
                (List<Map<String, Object>>) block.get("steps");
        requireAllStepsOk(blockSteps, "block");
        Map<String, Object> afterBlock = client.getMacFilters();
        Map<?, ?> blockedGlobal = (Map<?, ?>) afterBlock.get("global");
        Map<?, ?> blockedWlan = (Map<?, ?>) afterBlock.get("wlan");
        if (!Boolean.TRUE.equals(blockedGlobal.get("enabled"))
                || !Boolean.TRUE.equals(blockedWlan.get("enabled"))) {
            throw new AssertionError("filters not enabled after block");
        }
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> globalEntries =
                (List<Map<String, Object>>) blockedGlobal.get("entries");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> wlanEntries =
                (List<Map<String, Object>>) blockedWlan.get("entries");
        if (globalEntries.size() != 1) throw new AssertionError("global entry count");
        if (wlanEntries.size() != 2) throw new AssertionError("wlan entry count");

        Map<String, Object> unblock = client.unblockDevice(blockMac);
        if (!Boolean.TRUE.equals(unblock.get("unblocked"))) {
            throw new AssertionError("unblock not verified");
        }
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> unblockSteps =
                (List<Map<String, Object>>) unblock.get("steps");
        requireAllStepsOk(unblockSteps, "unblock");
        Map<String, Object> afterUnblock = client.getMacFilters();
        Map<?, ?> openGlobal = (Map<?, ?>) afterUnblock.get("global");
        Map<?, ?> openWlan = (Map<?, ?>) afterUnblock.get("wlan");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> openGlobalEntries =
                (List<Map<String, Object>>) openGlobal.get("entries");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> openWlanEntries =
                (List<Map<String, Object>>) openWlan.get("entries");
        if (!openGlobalEntries.isEmpty() || !openWlanEntries.isEmpty()) {
            throw new AssertionError("filter entries remain after unblock");
        }
        if (!Boolean.TRUE.equals(openGlobal.get("enabled"))
                || !Boolean.TRUE.equals(openWlan.get("enabled"))) {
            throw new AssertionError("filters should stay enabled after unblock");
        }

        Map<String, Object> twoPointFour = client.blockDevice(
                blockMac, false, null, false
        );
        if (!Boolean.TRUE.equals(twoPointFour.get("blocked"))
                || !Boolean.FALSE.equals(twoPointFour.get("include_5ghz"))) {
            throw new AssertionError("2.4-only block not verified");
        }
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> twoPointFourSsids =
                (List<Map<String, Object>>) twoPointFour.get("required_ssids");
        if (twoPointFourSsids.size() != 1
                || !"SSID-1".equals(twoPointFourSsids.get(0))) {
            throw new AssertionError("2.4-only required SSIDs");
        }
        Map<String, Object> twoPointFourFilters = client.getMacFilters();
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> twoPointFourWlan =
                (List<Map<String, Object>>) ((Map<?, ?>) twoPointFourFilters.get("wlan"))
                        .get("entries");
        if (twoPointFourWlan.size() != 1
                || !"SSID-1".equals(twoPointFourWlan.get(0).get("ssid"))) {
            throw new AssertionError("2.4-only WLAN entry");
        }
        Map<String, Object> cleanupUnblock = client.unblockDevice(blockMac);
        if (!Boolean.TRUE.equals(cleanupUnblock.get("verified"))) {
            throw new AssertionError("2.4-only cleanup unblock failed");
        }

        Map<String, Object> secret = client.getWifiPassword(domain);
        if (!"oldpass24".equals(secret.get("password"))) {
            throw new AssertionError("initial password");
        }

        Map<String, Object> ssidResult = client.setWifi(domain, "Home 2.4 New", "");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> results = (List<Map<String, Object>>) ssidResult.get("results");
        if (!Boolean.TRUE.equals(results.get(0).get("verified"))) {
            throw new AssertionError("ssid update not verified");
        }
        List<Map<String, Object>> afterSsid = client.getWifi();
        if (!"Home 2.4 New".equals(afterSsid.get(0).get("ssid"))) {
            throw new AssertionError("ssid update");
        }
        if (!"oldpass24".equals(client.getWifiPassword(domain).get("password"))) {
            throw new AssertionError("ssid-only update changed password");
        }

        Map<String, Object> passwordResult = client.setWifi(domain, "Home 2.4 New", "newpass123");
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> passwordResults =
                (List<Map<String, Object>>) passwordResult.get("results");
        if (!Boolean.TRUE.equals(passwordResults.get(0).get("verified"))) {
            throw new AssertionError("password update not verified");
        }
        if (!"newpass123".equals(client.getWifiPassword(domain).get("password"))) {
            throw new AssertionError("password update");
        }

        Map<String, Object> restart = client.restart();
        if (!Boolean.TRUE.equals(restart.get("accepted"))) {
            throw new AssertionError("restart not accepted");
        }

        client.close();
        System.out.println("java-http-check: ok");
    }
}
