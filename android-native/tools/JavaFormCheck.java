package io.github.annusdpscpu.ontdashboard;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;

/** Desktop-only check of the Java Wi-Fi form builder. */
public final class JavaFormCheck {
    public static void main(String[] args) throws Exception {
        String page = new String(
                Files.readAllBytes(Paths.get(args[0] + "/wlanbasic.asp")),
                StandardCharsets.UTF_8
        );
        RouterClient client = new RouterClient("http://router.test", 2);
        RouterClient.ParsedWifi parsed = client.parseWifiPage(page);
        String domain = "InternetGatewayDevice.LANDevice.1.WLANConfiguration.1";

        RouterClient.Update ssidOnly = client.validateUpdate(domain, "Home 2.4 New", "", parsed.networks);
        RouterClient.WifiForm form = client.buildWifiForm(parsed, ssidOnly);
        System.out.println(Json.stringify(RouterClient.map(
                "url", form.url,
                "data", form.data
        )));

        RouterClient.Update withPassword = client.validateUpdate(
                domain, "Home 2.4", "newpass123", parsed.networks
        );
        RouterClient.WifiForm passwordForm = client.buildWifiForm(parsed, withPassword);
        System.out.println(Json.stringify(RouterClient.map(
                "url", passwordForm.url,
                "data", passwordForm.data
        )));
    }
}
