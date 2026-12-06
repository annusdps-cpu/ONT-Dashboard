from pathlib import Path

import pytest

import app.router_client as router_client
from app.router_client import (
    FilterConfirmationRequired,
    HuaweiRouterClient,
    RouterConfig,
    RouterError,
    ValidationError,
)

FIXTURES = Path(__file__).parent / "fixtures"
WLAN_PAGE = (FIXTURES / "wlanbasic.asp").read_text(encoding="utf-8")
DEVICE_PAGE = (FIXTURES / "lan_devices.asp").read_text(encoding="utf-8")
SYSTEM_PAGE = (FIXTURES / "deviceinfo.asp").read_text(encoding="utf-8")
CFGFILE_PAGE = (FIXTURES / "cfgfile.asp").read_text(encoding="utf-8")
WLAN_LIST_PAGE = (FIXTURES / "wlan_list.asp").read_text(encoding="utf-8")
MACFILTER_FIXTURE = (FIXTURES / "macfilter.asp").read_text(encoding="utf-8")
WLAN_MACFILTER_FIXTURE = (FIXTURES / "wlanmacfilter.asp").read_text(
    encoding="utf-8"
)

DOMAIN_24 = "InternetGatewayDevice.LANDevice.1.WLANConfiguration.1"
DOMAIN_5 = "InternetGatewayDevice.LANDevice.1.WLANConfiguration.9"


class FixtureClient(HuaweiRouterClient):
    """Router client whose pages come from local fixtures.

    A successful POST also mutates the fixture page, which lets the client's
    read-after-write verification succeed without a real router.
    """

    def __init__(self, page: str):
        super().__init__(RouterConfig("http://router.test", 1.0))
        self.page = page
        self.posts: list[dict] = []

    def _request_page(
        self,
        path,
        *,
        method="GET",
        data=None,
        referer=None,
        allow_redirects=True,
        tolerate_connection_loss=False,
        timeout=None,
    ):
        if method == "POST":
            payload = dict(data or {})
            self.posts.append(
                {
                    "path": path,
                    "data": payload,
                    "referer": referer,
                    "allow_redirects": allow_redirects,
                }
            )
            if "y.SSID" in payload:
                self.page = self.page.replace("Home 2.4", str(payload["y.SSID"]))
            if "k.PreSharedKey" in payload:
                self.page = self.page.replace("oldpass24", str(payload["k.PreSharedKey"]))
            return "ok"
        return self.page


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(router_client.time, "sleep", lambda _seconds: None)


def test_get_wifi_parses_bands_and_never_returns_passwords():
    client = FixtureClient(WLAN_PAGE)
    networks = client.get_wifi()

    assert [network["band"] for network in networks] == ["2.4 GHz", "5 GHz"]
    assert [network["ssid"] for network in networks] == ["Home 2.4", "Home 5"]
    assert networks[0]["security"] == "WPA/WPA2 · TKIP/AES"
    assert networks[0]["channel"] == "Auto"
    assert networks[0]["broadcast"] is True
    assert networks[0]["enabled"] is True
    assert networks[0]["password_set"] is True
    assert networks[0]["password_masked"] is False
    assert networks[0]["auth_mode"] == "PSKAuthentication"
    assert networks[0]["wifi_generation"] == "Wi-Fi 4"
    assert networks[1]["wifi_generation"] == "Wi-Fi 5"
    assert all("password" not in network for network in networks)


def test_get_wifi_password_returns_the_psk_only_on_request():
    client = FixtureClient(WLAN_PAGE)

    assert all("password" not in network for network in client.get_wifi())

    secret = client.get_wifi_password(DOMAIN_24)

    assert secret["ssid"] == "Home 2.4"
    assert secret["password"] == "oldpass24"
    assert secret["available"] is True
    assert secret["masked"] is False
    assert secret["password_set"] is True


def test_get_wifi_password_reports_networks_the_router_masks():
    masked_page = WLAN_PAGE.replace("wifiPasswordMask='0'", "wifiPasswordMask='1'").replace(
        '"oldpass24"', '"********"'
    )
    client = FixtureClient(masked_page)

    secret = client.get_wifi_password(DOMAIN_24)

    assert secret["available"] is False
    assert secret["password"] is None
    assert secret["masked"] is True


def test_get_wifi_password_rejects_unknown_networks():
    client = FixtureClient(WLAN_PAGE)

    with pytest.raises(ValidationError):
        client.get_wifi_password("WLANConfiguration.99")


def test_ssid_only_update_resubmits_the_current_psk():
    client = FixtureClient(WLAN_PAGE)

    result = client.set_wifi([{"domain": DOMAIN_24, "ssid": "Home 2.4 New", "password": ""}])

    assert len(client.posts) == 1
    post = client.posts[0]
    assert post["path"].startswith(
        "/html/amp/wlanbasic/set.cgi?w=InternetGatewayDevice.X_HW_DEBUG.AMP.WifiCoverSetWlanBasic"
    )
    assert f"&k={DOMAIN_24}.PreSharedKey.1" in post["path"]
    assert post["path"].endswith("&RequestFile=html/amp/wlanbasic/WlanBasic.asp")
    assert post["data"]["x.X_HW_Token"] == "synthetic-token"
    assert post["data"]["y.SSID"] == "Home 2.4 New"
    assert post["data"]["k.PreSharedKey"] == "oldpass24"
    assert post["data"]["y.BeaconType"] == "WPAand11i"
    assert post["data"]["y.X_HW_WPAand11iAuthenticationMode"] == "PSKAuthentication"
    assert post["data"]["y.X_HW_WPAand11iEncryptionModes"] == "TKIPandAESEncryption"
    assert post["data"]["w.SSID"] == "Home 2.4 New"
    assert post["data"]["w.Key"] == "oldpass24"
    assert post["data"]["w.SsidInst"] == "1"
    assert post["data"]["w.Standard"] == "11bgn"
    assert post["data"]["w.MaxAssociateNum"] == "32"
    assert post["data"]["w.BeaconType"] == "WPAand11i"
    assert post["data"]["w.MixAuthenticationMode"] == "PSKAuthentication"
    assert post["data"]["w.MixEncryptionModes"] == "TKIPandAESEncryption"

    assert result["results"][0]["changed"] is True
    assert result["results"][0]["verified"] is True
    assert result["warning"] is None
    assert all("password" not in network for network in result["wifi"])


def test_non_cover_mode_uses_the_simple_save_url():
    page = WLAN_PAGE.replace("var HiLinkRoll = '1';", "var HiLinkRoll = '0';")
    client = FixtureClient(page)

    client.set_wifi([{"domain": DOMAIN_24, "ssid": "Home 2.4 New", "password": ""}])

    assert len(client.posts) == 1
    path = client.posts[0]["path"]
    assert path.startswith("/html/amp/wlanbasic/set.cgi?y=")
    assert "w=InternetGatewayDevice" not in path
    assert not any(key.startswith("w.") for key in client.posts[0]["data"])


def test_password_update_sends_the_new_psk():
    client = FixtureClient(WLAN_PAGE)

    result = client.set_wifi(
        [{"domain": DOMAIN_24, "ssid": "Home 2.4", "password": "newpass123"}]
    )

    assert len(client.posts) == 1
    assert client.posts[0]["data"]["k.PreSharedKey"] == "newpass123"
    assert client.posts[0]["data"]["w.Key"] == "newpass123"
    assert result["results"][0]["password_changed"] is True
    assert result["results"][0]["verified"] is True
    assert result["wifi"][0]["password_set"] is True


def test_unchanged_network_is_a_noop():
    client = FixtureClient(WLAN_PAGE)

    result = client.set_wifi([{"domain": DOMAIN_24, "ssid": "Home 2.4", "password": ""}])

    assert client.posts == []
    assert result["results"][0]["changed"] is False
    assert result["results"][0]["verified"] is True


@pytest.mark.parametrize(
    "update",
    [
        {"domain": DOMAIN_24, "ssid": "", "password": ""},
        {"domain": DOMAIN_24, "ssid": "x" * 33, "password": ""},
        {"domain": DOMAIN_24, "ssid": "bad\nname", "password": ""},
        {"domain": DOMAIN_24, "ssid": "Home 2.4", "password": "short"},
        {"domain": DOMAIN_24, "ssid": "Home 2.4", "password": " has spaces "},
        {"domain": "InternetGatewayDevice.LANDevice.1.WLANConfiguration.99", "ssid": "x"},
        {"domain": "", "ssid": "x"},
    ],
)
def test_invalid_updates_are_rejected_before_any_request(update):
    client = FixtureClient(WLAN_PAGE)

    with pytest.raises(ValidationError):
        client.set_wifi([update])

    assert client.posts == []


def test_non_psk_network_is_rejected():
    enterprise_page = WLAN_PAGE.replace(
        '"TKIPandAESEncryption","PSKAuthentication"',
        '"TKIPandAESEncryption","WPA2"',
    )
    client = FixtureClient(enterprise_page)

    with pytest.raises(ValidationError, match="pre-shared-key"):
        client.set_wifi([{"domain": DOMAIN_24, "ssid": "Renamed", "password": ""}])

    assert client.posts == []


def test_masked_password_requires_a_new_password():
    masked_page = WLAN_PAGE.replace("wifiPasswordMask='0'", "wifiPasswordMask='1'").replace(
        '"oldpass24"', '"********"'
    )
    client = FixtureClient(masked_page)

    networks = client.get_wifi()
    assert networks[0]["password_masked"] is True
    assert networks[0]["password_set"] is True

    with pytest.raises(ValidationError, match="hides"):
        client.set_wifi([{"domain": DOMAIN_24, "ssid": "Renamed", "password": ""}])

    assert client.posts == []


def test_get_devices_parses_status_connection_and_wifi_mode():
    client = FixtureClient(DEVICE_PAGE)
    devices = client.get_devices()

    assert len(devices) == 3
    assert [device["name"] for device in devices] == [
        "Example-Laptop",
        "Example-Pixel-6-Pro",
        "Example tablet",
    ]

    ethernet = devices[0]
    assert ethernet["online"] is True
    assert ethernet["connection"] == "Ethernet"
    assert ethernet["ip"] == "192.168.100.37"
    assert ethernet["mac"] == "02:00:00:00:00:01"
    assert ethernet["os"] == "Windows"
    assert ethernet["wifi_mode"] == ""

    phone = devices[1]
    assert phone["online"] is True
    assert phone["connection"] == "Wi-Fi"
    assert phone["os"] == "Android"
    assert phone["wifi_mode"] == "11bgn"
    assert phone["ipv4"] is True
    assert phone["ipv6"] is True

    tablet = devices[2]
    assert tablet["online"] is False
    assert tablet["alias"] == "Example tablet"
    assert tablet["name"] == "Example tablet"
    assert tablet["connection"] == "Wi-Fi"


def test_get_devices_marks_only_the_device_running_the_dashboard(monkeypatch):
    monkeypatch.setattr(
        router_client,
        "_local_ipv4_addresses",
        lambda *args, **kwargs: {"127.0.0.1", "192.168.100.67"},
    )
    client = FixtureClient(DEVICE_PAGE)

    devices = client.get_devices()

    assert sum(1 for device in devices if device["is_self"]) == 1
    phone = next(
        device for device in devices if device["ip"] == "192.168.100.67"
    )
    assert phone["is_self"] is True
    assert all(
        not device["is_self"]
        for device in devices
        if device["ip"] != "192.168.100.67"
    )


def test_get_system_info_parses_device_identity():
    client = FixtureClient(SYSTEM_PAGE)
    system = client.get_system_info()

    assert system["device"]["model"] == "HS8145C5"
    assert system["device"]["vendor"] == "HWTC"
    assert system["device"]["software"] == "V5R020C00S200"
    assert system["device"]["serial"] == "48575443AABBCCDD"
    assert system["device"]["mac"] == "02:00:00:00:00:04"
    assert system["ont"]["status"] == "ONLINE"
    assert system["ont"]["pon_mode"] == "EPON"
    assert system["usage"] == {"cpu": "10%", "memory": "31%"}
    assert system["optical_power"] == "-15.50"
    assert system["default_password"] is True


def test_restart_posts_the_firmware_save_and_reboot_action():
    client = FixtureClient(CFGFILE_PAGE)

    result = client.restart()

    assert len(client.posts) == 1
    post = client.posts[0]
    assert post["path"] == HuaweiRouterClient.RESTART_ACTION
    assert post["path"].startswith(
        "/html/ssmp/cfgfile/set.cgi?x=InternetGatewayDevice.X_HW_DEBUG.SSP.DBSave"
    )
    assert "y=InternetGatewayDevice.X_HW_DEBUG.SMP.DM.ResetBoard" in post["path"]
    assert post["data"] == {"x.X_HW_Token": "synthetic-token"}
    assert post["referer"] == "http://router.test/html/ssmp/cfgfile/cfgfile.asp"
    assert post["allow_redirects"] is False
    assert result["accepted"] is True
    assert "1–2 minutes" in result["message"]


def test_restart_requires_a_fresh_security_token():
    client = FixtureClient(
        CFGFILE_PAGE.replace('value="synthetic-token"', 'value=""')
    )

    with pytest.raises(RouterError, match="restart token"):
        client.restart()

    assert client.posts == []


BLOCK_MAC = "02:00:00:00:00:05"
ROUTER_MAC = "02:00:00:00:00:04"


class MacFilterClient(HuaweiRouterClient):
    """Local fake of both filter pages that persists add/delete writes."""

    def __init__(self):
        super().__init__(RouterConfig("http://router.test", 1.0))
        self.global_enabled = False
        self.wlan_enabled = False
        self.global_mode = "0"
        self.wlan_mode = "0"
        self.global_entries: list[dict[str, str]] = []
        self.wlan_entries: list[dict[str, str]] = []
        self.global_token = "global-token-0"
        self.wlan_token = "wlan-token-0"
        self.token_seq = 0
        self.posts: list[dict] = []
        self.fail_ssids: set[str] = set()
        self.fail_global_add = False
        self.ignore_filter_enable = False

    def _global_page(self):
        rows = ",".join(
            f'new stMacFilter("{entry["domain"]}","{entry["mac"]}")'
            for entry in self.global_entries
        )
        rows = rows + "," if rows else ""
        return (
            "<html><script>"
            f"var enableFilter = '{1 if self.global_enabled else 0}';"
            f"var Mode = '{self.global_mode}';"
            f"var MacFilter = new Array({rows}null);"
            "</script>"
            f'<input type="hidden" name="onttoken" value="{self.global_token}">'
            "</html>"
        )

    def _wlan_page(self):
        rows = ",".join(
            f'new stMacFilter("{entry["domain"]}","{entry["ssid"]}","{entry["mac"]}")'
            for entry in self.wlan_entries
        )
        rows = rows + "," if rows else ""
        return (
            "<html><script>"
            f"var enableFilter = '{1 if self.wlan_enabled else 0}';"
            f"var Mode = '{self.wlan_mode}';"
            f"var MacFilterSrc = new Array({rows}null);"
            "var MacFilter = new Array();"
            "</script>"
            f'<input type="hidden" name="onttoken" value="{self.wlan_token}">'
            "</html>"
        )

    def _rotate_token(self, wlan: bool) -> None:
        self.token_seq += 1
        if wlan:
            self.wlan_token = f"wlan-token-{self.token_seq}"
        else:
            self.global_token = f"global-token-{self.token_seq}"

    def _request_page(
        self,
        path,
        *,
        method="GET",
        data=None,
        referer=None,
        allow_redirects=True,
        tolerate_connection_loss=False,
        timeout=None,
    ):
        if method == "GET":
            if path == router_client.MACFILTER_PAGE:
                return self._global_page()
            if path == router_client.WLAN_MACFILTER_PAGE:
                return self._wlan_page()
            if path == router_client.WLAN_LIST_PAGE:
                return WLAN_LIST_PAGE
            raise AssertionError(f"unexpected GET {path}")

        payload = dict(data or {})
        self.posts.append({"path": path, "data": payload, "referer": referer})
        if path.startswith("/html/bbsp/macfilter/"):
            if "x.MacFilterRight" in payload:
                if not self.ignore_filter_enable:
                    self.global_enabled = payload["x.MacFilterRight"] == "1"
                    self.global_mode = str(payload["x.MacFilterPolicy"])
            elif path == HuaweiRouterClient.GLOBAL_FILTER_ADD:
                if not self.fail_global_add:
                    self.global_entries.append(
                        {
                            "domain": (
                                "InternetGatewayDevice.X_HW_Security.MacFilter."
                                f"{len(self.global_entries) + 1}"
                            ),
                            "mac": payload["x.SourceMACAddress"],
                        }
                    )
            elif path == HuaweiRouterClient.GLOBAL_FILTER_DEL:
                domains = {
                    key for key in payload if key not in ("x.X_HW_Token",)
                }
                self.global_entries = [
                    entry
                    for entry in self.global_entries
                    if entry["domain"] not in domains
                ]
            self._rotate_token(False)
            return "ok"

        if path.startswith("/html/bbsp/wlanmacfilter/"):
            if "x.WlanMacFilterRight" in payload:
                if not self.ignore_filter_enable:
                    self.wlan_enabled = payload["x.WlanMacFilterRight"] == "1"
                    self.wlan_mode = str(payload["x.WlanMacFilterPolicy"])
            elif path == HuaweiRouterClient.WLAN_FILTER_ADD:
                ssid = payload["x.SSIDName"]
                if ssid not in self.fail_ssids:
                    self.wlan_entries.append(
                        {
                            "domain": (
                                "InternetGatewayDevice.X_HW_Security."
                                f"WLANMacFilter.{len(self.wlan_entries) + 1}"
                            ),
                            "ssid": ssid,
                            "mac": payload["x.SourceMACAddress"],
                        }
                    )
            elif path == HuaweiRouterClient.WLAN_FILTER_DEL:
                domains = {
                    key for key in payload if key not in ("x.X_HW_Token",)
                }
                self.wlan_entries = [
                    entry
                    for entry in self.wlan_entries
                    if entry["domain"] not in domains
                ]
            self._rotate_token(True)
            return "ok"

        raise AssertionError(f"unexpected POST {path}")

    def get_system_info(self):
        return {
            "device": {"mac": ROUTER_MAC},
            "ont": {"status": "ONLINE"},
        }

    def get_devices(self):
        return [
            {
                "name": "Pixel",
                "hostname": "pixel",
                "ip": "192.168.100.11",
                "mac": BLOCK_MAC,
                "online": True,
            }
        ]


def test_get_mac_filters_parses_both_filters_and_active_ssids():
    client = MacFilterClient()
    client.global_enabled = True
    client.wlan_enabled = True
    client.global_entries = [
        {"domain": "InternetGatewayDevice.X_HW_Security.MacFilter.1", "mac": BLOCK_MAC}
    ]
    client.wlan_entries = [
        {
            "domain": "InternetGatewayDevice.X_HW_Security.WLANMacFilter.1",
            "ssid": "SSID-1",
            "mac": BLOCK_MAC,
        },
        {
            "domain": "InternetGatewayDevice.X_HW_Security.WLANMacFilter.2",
            "ssid": "SSID-9",
            "mac": BLOCK_MAC,
        },
    ]

    filters = client.get_mac_filters()

    assert filters["global"]["enabled"] is True
    assert filters["global"]["mode"] == "blacklist"
    assert filters["global"]["entries"][0]["mac"] == BLOCK_MAC
    assert filters["global"]["limit"] == 8
    assert filters["wlan"]["enabled"] is True
    assert [entry["ssid"] for entry in filters["wlan"]["entries"]] == [
        "SSID-1",
        "SSID-9",
    ]
    assert [item["name"] for item in filters["wlan"]["ssids"]] == [
        "SSID-1",
        "SSID-9",
    ]
    assert [item["ssid"] for item in filters["wlan"]["ssids"]] == [
        "Home 2.4",
        "Home 5",
    ]
    assert "token" not in filters["global"]
    assert "token" not in filters["wlan"]


def test_mac_filter_parsers_read_the_router_page_shape():
    global_state = HuaweiRouterClient._parse_mac_filter_page(MACFILTER_FIXTURE)
    wlan_state = HuaweiRouterClient._parse_wlan_mac_filter_page(
        WLAN_MACFILTER_FIXTURE
    )
    ssids = HuaweiRouterClient._parse_wlan_list_page(WLAN_LIST_PAGE)

    assert global_state["present"] is True
    assert global_state["enabled"] is False
    assert global_state["mode"] == "blacklist"
    assert global_state["entries"] == [
        {
            "domain": "InternetGatewayDevice.X_HW_Security.MacFilter.1",
            "mac": BLOCK_MAC,
        }
    ]
    assert global_state["token"] == "synthetic-global-token"
    assert wlan_state["enabled"] is True
    assert [(entry["ssid"], entry["mac"]) for entry in wlan_state["entries"]] == [
        ("SSID-1", BLOCK_MAC),
        ("SSID-9", BLOCK_MAC),
    ]
    assert wlan_state["token"] == "synthetic-wlan-token"
    assert [item["name"] for item in ssids] == ["SSID-1", "SSID-9"]
    assert [item["ssid"] for item in ssids] == ["Home 2.4", "Home 5"]
    assert [item["band"] for item in ssids] == ["2.4GHz", "5GHz"]


def test_block_requires_explicit_filter_enable_confirmation():
    client = MacFilterClient()

    with pytest.raises(FilterConfirmationRequired):
        client.block_device(BLOCK_MAC)

    assert client.posts == []
    assert client.global_enabled is False
    assert client.wlan_enabled is False


def test_block_defaults_to_2_4_only_and_ignores_the_phantom_5ghz_ssid():
    client = MacFilterClient()

    result = client.block_device(BLOCK_MAC, confirm_filters=True)

    assert result["blocked"] is True
    assert result["verified"] is True
    assert result["include_5ghz"] is False
    assert result["required_ssids"] == ["SSID-1"]
    assert [post["path"] for post in client.posts] == [
        HuaweiRouterClient.GLOBAL_FILTER_SET,
        HuaweiRouterClient.WLAN_FILTER_SET,
        HuaweiRouterClient.GLOBAL_FILTER_ADD,
        HuaweiRouterClient.WLAN_FILTER_ADD,
    ]
    assert [entry["ssid"] for entry in client.wlan_entries] == ["SSID-1"]
    assert "SSID-9" not in (result["warning"] or "")
    assert "SSID-9" not in " ".join(result["required_ssids"])


def test_block_refuses_when_the_router_reports_only_5ghz_ssids(monkeypatch):
    only_5ghz = WLAN_LIST_PAGE.replace(
        'new stWlanInfo("InternetGatewayDevice\\x2eLANDevice\\x2e1\\x2eWLANConfiguration\\x2e1","ath0","Home 2.4","1","1","2\\x2e4GHz","1"),',
        "",
        1,
    )
    assert "Home 2.4" not in only_5ghz
    monkeypatch.setitem(globals(), "WLAN_LIST_PAGE", only_5ghz)
    client = MacFilterClient()

    with pytest.raises(ValidationError, match="only reported 5 GHz"):
        client.block_device(BLOCK_MAC, confirm_filters=True)

    assert client.posts == []
    assert client.global_entries == []
    assert client.wlan_entries == []


def test_block_with_5ghz_features_enabled_adds_to_every_active_ssid():
    client = MacFilterClient()

    result = client.block_device(
        BLOCK_MAC, confirm_filters=True, include_5ghz=True
    )

    assert result["blocked"] is True
    assert result["verified"] is True
    assert result["name"] == "Pixel"
    assert result["include_5ghz"] is True
    assert result["required_ssids"] == ["SSID-1", "SSID-9"]
    assert result["filters"]["global"]["enabled"] is True
    assert result["filters"]["wlan"]["enabled"] is True
    assert not any(
        "token" in state for state in result["filters"].values()
    )
    assert [post["path"] for post in client.posts] == [
        HuaweiRouterClient.GLOBAL_FILTER_SET,
        HuaweiRouterClient.WLAN_FILTER_SET,
        HuaweiRouterClient.GLOBAL_FILTER_ADD,
        HuaweiRouterClient.WLAN_FILTER_ADD,
        HuaweiRouterClient.WLAN_FILTER_ADD,
    ]
    global_set, wlan_set, global_add, wifi_24, wifi_5 = client.posts
    assert global_set["data"]["x.MacFilterRight"] == "1"
    assert global_set["data"]["x.MacFilterPolicy"] == "0"
    assert wlan_set["data"]["x.WlanMacFilterRight"] == "1"
    assert wlan_set["data"]["x.WlanMacFilterPolicy"] == "0"
    assert all(post["data"]["x.X_HW_Token"] for post in client.posts)
    assert global_add["data"] == {
        "x.SourceMACAddress": BLOCK_MAC,
        "x.X_HW_Token": global_add["data"]["x.X_HW_Token"],
    }
    assert wifi_24["data"]["x.SSIDName"] == "SSID-1"
    assert wifi_5["data"]["x.SSIDName"] == "SSID-9"
    assert wifi_24["data"]["x.Enable"] == "1"
    assert wifi_5["data"]["x.Enable"] == "1"
    assert len(client.global_entries) == 1
    assert [entry["ssid"] for entry in client.wlan_entries] == [
        "SSID-1",
        "SSID-9",
    ]
    assert {
        step["action"] for step in result["steps"]
    } == {"enable", "verify", "add"}


def test_block_refuses_whitelist_mode_before_any_write():
    client = MacFilterClient()
    client.global_mode = "1"

    with pytest.raises(ValidationError, match="whitelist"):
        client.block_device(BLOCK_MAC, confirm_filters=True)

    assert client.posts == []


def test_block_refuses_router_and_this_device():
    client = MacFilterClient()

    with pytest.raises(ValidationError, match="router"):
        client.block_device(ROUTER_MAC, confirm_filters=True)
    assert client.posts == []

    with pytest.raises(ValidationError, match="running this dashboard"):
        client.block_device(
            BLOCK_MAC,
            confirm_filters=True,
            self_ips={"192.168.100.11"},
        )
    assert client.posts == []


def test_block_stops_at_the_eight_entry_limit():
    client = MacFilterClient()
    client.global_entries = [
        {
            "domain": f"InternetGatewayDevice.X_HW_Security.MacFilter.{index}",
            "mac": f"AA:BB:CC:DD:EE:{index:02X}",
        }
        for index in range(1, 9)
    ]

    with pytest.raises(ValidationError, match="full"):
        client.block_device(BLOCK_MAC, confirm_filters=True)

    assert client.posts == []


def test_block_reports_partial_wifi_failure_without_claiming_success():
    client = MacFilterClient()
    client.fail_ssids = {"SSID-9"}

    result = client.block_device(
        BLOCK_MAC, confirm_filters=True, include_5ghz=True
    )

    assert result["blocked"] is False
    assert result["verified"] is False
    assert "SSID-9" in result["warning"]
    assert result["filters"]["global"]["entries"]
    assert [entry["ssid"] for entry in result["filters"]["wlan"]["entries"]] == [
        "SSID-1"
    ]
    assert any(
        step.get("ssid") == "SSID-9" and step["ok"] is False
        for step in result["steps"]
    )


def test_block_2_4_only_reports_partial_without_mentioning_5ghz():
    client = MacFilterClient()
    client.fail_ssids = {"SSID-1"}

    result = client.block_device(BLOCK_MAC, confirm_filters=True)

    assert result["blocked"] is False
    assert result["verified"] is False
    assert "SSID-1" in result["warning"]
    assert "SSID-9" not in result["warning"]
    assert result["filters"]["global"]["entries"]
    assert result["filters"]["wlan"]["entries"] == []


def test_block_when_filters_are_already_on_skips_the_enable_writes():
    client = MacFilterClient()
    client.global_enabled = True
    client.wlan_enabled = True

    result = client.block_device(
        BLOCK_MAC, confirm_filters=True, include_5ghz=True
    )

    assert result["blocked"] is True
    assert [post["path"] for post in client.posts] == [
        HuaweiRouterClient.GLOBAL_FILTER_ADD,
        HuaweiRouterClient.WLAN_FILTER_ADD,
        HuaweiRouterClient.WLAN_FILTER_ADD,
    ]


def test_block_stops_if_the_router_does_not_confirm_filter_enable():
    client = MacFilterClient()
    client.ignore_filter_enable = True

    result = client.block_device(BLOCK_MAC, confirm_filters=True)

    assert result["blocked"] is False
    assert result["verified"] is False
    assert "did not confirm" in result["warning"]
    assert [post["path"] for post in client.posts] == [
        HuaweiRouterClient.GLOBAL_FILTER_SET,
        HuaweiRouterClient.WLAN_FILTER_SET,
    ]
    assert client.global_entries == []
    assert client.wlan_entries == []


def test_block_stops_if_the_global_entry_is_not_verified():
    client = MacFilterClient()
    client.global_enabled = True
    client.wlan_enabled = True
    client.fail_global_add = True

    result = client.block_device(BLOCK_MAC, confirm_filters=True)

    assert result["blocked"] is False
    assert result["verified"] is False
    assert "global" in result["warning"].lower()
    assert [post["path"] for post in client.posts] == [
        HuaweiRouterClient.GLOBAL_FILTER_ADD
    ]
    assert client.wlan_entries == []


def test_block_stops_at_the_per_ssid_limit():
    client = MacFilterClient()
    client.global_enabled = True
    client.wlan_enabled = True
    client.wlan_entries = [
        {
            "domain": f"InternetGatewayDevice.X_HW_Security.WLANMacFilter.{index}",
            "ssid": "SSID-1",
            "mac": f"AA:BB:CC:DD:EE:{index:02X}",
        }
        for index in range(1, 9)
    ]

    with pytest.raises(ValidationError, match="SSID-1"):
        client.block_device(BLOCK_MAC, confirm_filters=True)

    assert client.posts == []


def test_block_2_4_only_ignores_a_full_5ghz_filter():
    client = MacFilterClient()
    client.global_enabled = True
    client.wlan_enabled = True
    client.wlan_entries = [
        {
            "domain": f"InternetGatewayDevice.X_HW_Security.WLANMacFilter.{index}",
            "ssid": "SSID-9",
            "mac": f"AA:BB:CC:DD:EE:{index:02X}",
        }
        for index in range(1, 9)
    ]

    result = client.block_device(BLOCK_MAC, confirm_filters=True)

    assert result["blocked"] is True
    assert result["required_ssids"] == ["SSID-1"]
    assert [entry["ssid"] for entry in client.wlan_entries].count("SSID-1") == 1
    assert [entry["ssid"] for entry in client.wlan_entries].count("SSID-9") == 8


def test_block_rejects_invalid_and_multicast_macs():
    client = MacFilterClient()

    with pytest.raises(ValidationError):
        client.block_device("not-a-mac", confirm_filters=True)
    with pytest.raises(ValidationError):
        client.block_device("01:00:5E:00:00:01", confirm_filters=True)

    assert client.posts == []


def test_unblock_removes_all_entries_and_leaves_filters_enabled():
    client = MacFilterClient()
    client.global_enabled = True
    client.wlan_enabled = True
    client.global_entries = [
        {"domain": "InternetGatewayDevice.X_HW_Security.MacFilter.1", "mac": BLOCK_MAC}
    ]
    client.wlan_entries = [
        {
            "domain": "InternetGatewayDevice.X_HW_Security.WLANMacFilter.1",
            "ssid": "SSID-1",
            "mac": BLOCK_MAC,
        },
        {
            "domain": "InternetGatewayDevice.X_HW_Security.WLANMacFilter.2",
            "ssid": "SSID-9",
            "mac": BLOCK_MAC,
        },
    ]

    result = client.unblock_device(BLOCK_MAC)

    assert result["unblocked"] is True
    assert result["verified"] is True
    assert result["warning"] is None
    assert all(step["ok"] for step in result["steps"])
    assert client.global_entries == []
    assert client.wlan_entries == []
    assert client.global_enabled is True
    assert client.wlan_enabled is True
    assert [post["path"] for post in client.posts] == [
        HuaweiRouterClient.GLOBAL_FILTER_DEL,
        HuaweiRouterClient.WLAN_FILTER_DEL,
        HuaweiRouterClient.WLAN_FILTER_DEL,
    ]
    for post in client.posts:
        assert "x.X_HW_Token" in post["data"]
        assert len(post["data"]) == 2
        assert any(
            key.startswith("InternetGatewayDevice.X_HW_Security.")
            for key in post["data"]
            if key != "x.X_HW_Token"
        )


def test_unblock_refuses_whitelist_mode():
    client = MacFilterClient()
    client.global_mode = "1"
    client.global_entries = [
        {"domain": "InternetGatewayDevice.X_HW_Security.MacFilter.1", "mac": BLOCK_MAC}
    ]

    with pytest.raises(ValidationError, match="whitelist"):
        client.unblock_device(BLOCK_MAC)

    assert client.posts == []
    assert client.global_entries
