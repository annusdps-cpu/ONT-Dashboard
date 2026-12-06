package io.github.annusdpscpu.ontdashboard;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.List;
import java.util.Map;

/** Desktop-only check of the Java Wi-Fi parser against a captured real page. */
public final class JavaRealPageCheck {
    public static void main(String[] args) throws Exception {
        String page = new String(Files.readAllBytes(Paths.get(args[0])), StandardCharsets.UTF_8);
        RouterClient client = new RouterClient("http://router.test", 2);
        RouterClient.ParsedWifi parsed = client.parseWifiPage(page);
        System.out.println(Json.stringify(RouterClient.map(
                "mask", parsed.passwordMask,
                "wifi", RouterClient.publicNetworks(parsed.networks)
        )));
        for (Map<String, Object> network : parsed.networks) {
            System.out.println(network.get("ssid") + " " + network.get("domain")
                    + " masked=" + network.get("password_masked")
                    + " set=" + network.get("password_set")
                    + " password=" + network.get("password"));
        }
    }
}
