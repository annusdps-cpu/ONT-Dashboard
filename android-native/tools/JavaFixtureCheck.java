package io.github.annusdpscpu.ontdashboard;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.List;
import java.util.Map;

/** Desktop-only check of the Java parsers using the project's router fixtures. */
public final class JavaFixtureCheck {
    public static void main(String[] args) throws Exception {
        String fixtures = args[0];
        RouterClient client = new RouterClient("http://router.test", 2);

        String system = read(fixtures + "/deviceinfo.asp");
        Map<String, Object> systemData = client.parseSystemPage(system);

        String devices = read(fixtures + "/lan_devices.asp");
        List<Map<String, Object>> deviceData = client.parseDevicesPage(devices);

        String wifi = read(fixtures + "/wlanbasic.asp");
        RouterClient.ParsedWifi parsed = client.parseWifiPage(wifi);

        System.out.println(Json.stringify(RouterClient.map(
                "system", systemData,
                "devices", deviceData,
                "wifi", RouterClient.publicNetworks(parsed.networks)
        )));
    }

    private static String read(String path) throws Exception {
        return new String(Files.readAllBytes(Paths.get(path)), StandardCharsets.UTF_8);
    }
}
