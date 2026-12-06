import copy

import pytest

import app.server as server
from app.router_client import (
    AuthError,
    FilterConfirmationRequired,
    SessionExpiredError,
    ValidationError,
)


WIFI_DOMAIN = "InternetGatewayDevice.LANDevice.1.WLANConfiguration.1"


class FakeRouter:
    last = None

    def __init__(self, config):
        self.config = config
        self.expired = False
        self.updates: list[dict] = []
        self.restarts = 0
        self.block_calls: list[dict] = []
        self.unblock_calls: list[str] = []
        self.filters = {
            "global": {
                "present": True,
                "enabled": False,
                "mode": "blacklist",
                "entries": [],
                "limit": 8,
            },
            "wlan": {
                "present": True,
                "enabled": False,
                "mode": "blacklist",
                "entries": [],
                "limit": 8,
                "ssids": [
                    {
                        "name": "SSID-1",
                        "ssid": "Home 2.4",
                        "band": "2.4GHz",
                        "domain": WIFI_DOMAIN,
                    }
                ],
            },
        }
        self.networks = [
            {
                "domain": WIFI_DOMAIN,
                "instance": 1,
                "ssid": "Home 2.4",
                "band": "2.4 GHz",
                "band_key": "2.4g",
                "enabled": True,
                "broadcast": True,
                "security": "WPA/WPA2 · TKIP/AES",
                "channel": "Auto",
                "wifi_generation": "Wi-Fi 4",
                "password_set": True,
                "password_masked": False,
                "password": "should-never-leak",
            }
        ]
        FakeRouter.last = self

    def login(self, username, password):
        if (username, password) != ("admin", "correct"):
            raise AuthError(
                "Incorrect username or password. 2 attempt(s) left before the router locks."
            )

    def _check_session(self):
        if self.expired:
            raise SessionExpiredError("The router session expired. Sign in again.")

    def get_system_info(self):
        self._check_session()
        return {
            "device": {
                "model": "HS8145C5",
                "vendor": "HWTC",
                "hardware": "180F.A",
                "software": "V5R020C00S200",
                "serial": "48575443AABBCCDD",
                "mac": "02:00:00:00:00:04",
                "release_time": "2020-08-29_23:21:27 ",
                "manufacture_info": "",
                "description": "",
                "alias": "",
            },
            "ont": {"status": "ONLINE", "id": "0", "pon_mode": "EPON"},
            "usage": {"cpu": "10%", "memory": "31%"},
            "optical_power": "-15.50",
            "router_time": "2026-01-02 11:11:46+00:00",
            "default_password": True,
        }

    def get_devices(self):
        self._check_session()
        return [
            {
                "name": "Pixel",
                "hostname": "pixel",
                "alias": "",
                "ip": "192.168.100.11",
                "mac": "02:00:00:00:00:05",
                "online": True,
                "status": "Online",
                "connection": "Wi-Fi",
                "port": "SSID1",
                "ip_type": "DHCP",
                "device_type": "android",
                "os": "Android",
                "wifi_mode": "11bgn",
                "ipv4": True,
                "ipv6": False,
                "lease_remaining": "0",
            },
            {
                "name": "Desk",
                "hostname": "desk",
                "alias": "",
                "ip": "192.168.100.20",
                "mac": "AA:BB:CC:DD:EE:FF",
                "online": False,
                "status": "Offline",
                "connection": "Ethernet",
                "port": "LAN1",
                "ip_type": "DHCP",
                "device_type": "MSFT 5.0",
                "os": "Windows",
                "wifi_mode": "",
                "ipv4": True,
                "ipv6": False,
                "lease_remaining": "0",
            },
        ]

    def get_wifi(self):
        self._check_session()
        return self.networks

    def get_wifi_password(self, domain):
        self._check_session()
        network = next(
            (item for item in self.networks if item["domain"] == domain),
            None,
        )
        if network is None:
            raise ValidationError(
                "That Wi-Fi network is no longer available. Refresh and try again."
            )
        password = network.get("password") or ""
        available = bool(password) and not network.get("password_masked")
        return {
            "domain": network["domain"],
            "ssid": network["ssid"],
            "password": password if available else None,
            "available": available,
            "masked": bool(network.get("password_masked")),
            "password_set": bool(network.get("password_set")),
        }

    def set_wifi(self, updates):
        self._check_session()
        self.updates.extend(updates)
        for update in updates:
            for network in self.networks:
                if network["domain"] == update["domain"]:
                    network["ssid"] = update["ssid"]
        return {
            "results": [
                {
                    "domain": update["domain"],
                    "band": "2.4 GHz",
                    "ssid": update["ssid"],
                    "ok": True,
                    "changed": True,
                    "verified": True,
                    "password_changed": bool(update.get("password")),
                }
                for update in updates
            ],
            "wifi": self.networks,
            "warning": None,
        }

    def get_mac_filters(self):
        self._check_session()
        return copy.deepcopy(self.filters)

    def block_device(
        self,
        mac,
        *,
        confirm_filters=False,
        self_ips=None,
        include_5ghz=False,
    ):
        self._check_session()
        self.block_calls.append(
            {
                "mac": mac,
                "confirm_filters": confirm_filters,
                "self_ips": self_ips,
                "include_5ghz": include_5ghz,
            }
        )
        if mac == "02:00:00:00:00:04":
            raise ValidationError("The router's own MAC address cannot be blocked.")
        if (
            self.filters["global"]["mode"] != "blacklist"
            or self.filters["wlan"]["mode"] != "blacklist"
        ):
            raise ValidationError("MAC filtering is set to whitelist mode.")
        disabled = not (
            self.filters["global"]["enabled"]
            and self.filters["wlan"]["enabled"]
        )
        if disabled and not confirm_filters:
            raise FilterConfirmationRequired(
                "MAC filtering is off. Confirm that you want to turn it on."
            )
        self.filters["global"]["enabled"] = True
        self.filters["wlan"]["enabled"] = True
        if not any(
            entry["mac"] == mac for entry in self.filters["global"]["entries"]
        ):
            self.filters["global"]["entries"].append(
                {"domain": "InternetGatewayDevice.X_HW_Security.MacFilter.1", "mac": mac}
            )
        required_ssids = []
        for ssid in self.filters["wlan"]["ssids"]:
            band = str(ssid.get("band") or "").replace(" ", "").lower()
            if not include_5ghz and band.startswith("5"):
                continue
            required_ssids.append(ssid["name"])
            if not any(
                entry["mac"] == mac and entry["ssid"] == ssid["name"]
                for entry in self.filters["wlan"]["entries"]
            ):
                self.filters["wlan"]["entries"].append(
                    {
                        "domain": "InternetGatewayDevice.X_HW_Security.WLANMacFilter.1",
                        "ssid": ssid["name"],
                        "mac": mac,
                    }
                )
        return {
            "mac": mac,
            "name": "Pixel",
            "blocked": True,
            "verified": True,
            "include_5ghz": include_5ghz,
            "required_ssids": required_ssids,
            "warning": None,
            "steps": [],
            "filters": copy.deepcopy(self.filters),
        }

    def unblock_device(self, mac):
        self._check_session()
        self.unblock_calls.append(mac)
        self.filters["global"]["entries"] = [
            entry
            for entry in self.filters["global"]["entries"]
            if entry["mac"] != mac
        ]
        self.filters["wlan"]["entries"] = [
            entry
            for entry in self.filters["wlan"]["entries"]
            if entry["mac"] != mac
        ]
        return {
            "mac": mac,
            "unblocked": True,
            "verified": True,
            "warning": None,
            "steps": [],
            "filters": copy.deepcopy(self.filters),
        }

    def restart(self):
        self._check_session()
        self.restarts += 1
        return {
            "accepted": True,
            "message": (
                "Restart command sent. The router will be offline for about "
                "1–2 minutes. Reconnect to Wi-Fi and sign in again."
            ),
        }

    def close(self):
        pass


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(server, "HuaweiRouterClient", FakeRouter)
    application = server.create_app(
        {
            "router_url": "http://192.168.100.1",
            "session_idle_minutes": 30,
            "max_sessions": 5,
        }
    )
    application.config.update(TESTING=True)
    yield application
    application.extensions["ont_store"].close_all()


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, password="correct"):
    return client.post(
        "/api/login",
        json={"username": "admin", "password": password},
    )


def csrf_of(response):
    return response.get_json()["data"]["csrf"]


def test_index_serves_dashboard_with_security_headers(client):
    response = client.get("/")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "ONT Dashboard" in body
    assert "Content-Security-Policy" in response.headers
    assert "script-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Frame-Options"] == "DENY"

    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/theme-init.js").status_code == 200
    assert client.get("/static/favicon.svg").status_code == 200
    assert client.get("/static/favicon.png").status_code == 200
    assert client.get("/static/logo.png").status_code == 200
    assert client.get("/static/apple-touch-icon.png").status_code == 200


def test_session_endpoint_is_anonymous_and_returns_csrf(client):
    response = client.get("/api/session")

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["authenticated"] is False
    assert data["csrf"]
    assert data["router_url"] == "http://192.168.100.1"


def test_protected_api_requires_login(client):
    response = client.get("/api/overview")

    assert response.status_code == 401
    assert response.get_json()["code"] == "not_authenticated"


def test_router_address_can_be_corrected_before_login(client):
    session = client.get("/api/session").get_json()["data"]
    csrf = session["csrf"]

    response = client.post(
        "/api/router-url",
        json={"router_url": "http://192.168.1.1/"},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data == {"router_url": "http://192.168.1.1", "signed_out": True}
    assert client.get("/api/session").get_json()["data"]["router_url"] == (
        "http://192.168.1.1"
    )


def test_router_address_change_still_requires_csrf(client):
    response = client.post(
        "/api/router-url",
        json={"router_url": "http://192.168.1.1"},
    )

    assert response.status_code == 403
    assert response.get_json()["code"] == "csrf_failed"


def test_router_address_change_signs_out_an_active_session(client):
    login_response = login(client)
    csrf = csrf_of(login_response)

    response = client.post(
        "/api/router-url",
        json={"router_url": "http://192.168.1.1"},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/session").get_json()["data"]["authenticated"] is False


def test_router_address_change_signs_out_every_session(app, client):
    login_response = login(client)
    csrf = csrf_of(login_response)

    other = app.test_client()
    other_login = login(other)
    assert other_login.status_code == 200
    assert other.get("/api/overview").status_code == 200

    response = client.post(
        "/api/router-url",
        json={"router_url": "http://192.168.1.1"},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200
    assert other.get("/api/overview").status_code == 401
    assert other.get("/api/session").get_json()["data"]["authenticated"] is False


def test_gateway_suggestion_is_available_before_login(client):
    response = client.get("/api/network/suggest-router-url")

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert "router_url" in data
    assert data["current"] == "http://192.168.100.1"


def test_login_and_overview_never_expose_wifi_passwords(client):
    response = login(client)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["authenticated"] is True
    assert data["username"] == "admin"
    csrf = data["csrf"]

    session = client.get("/api/session").get_json()["data"]
    assert session["authenticated"] is True
    assert session["csrf"] == csrf

    response = client.get("/api/overview")
    assert response.status_code == 200
    overview = response.get_json()["data"]

    assert overview["counts"] == {
        "total": 2,
        "online": 1,
        "offline": 1,
        "wifi": 1,
        "ethernet": 0,
    }
    assert overview["system"]["device"]["model"] == "HS8145C5"
    assert len(overview["devices"]) == 2
    assert all("password" not in network for network in overview["wifi"])
    assert overview["wifi"][0]["password_set"] is True
    assert overview["session"]["username"] == "admin"
    assert overview["filters"]["global"]["mode"] == "blacklist"
    assert overview["filters"]["wlan"]["ssids"][0]["name"] == "SSID-1"
    assert "token" not in overview["filters"]["global"]
    assert "token" not in overview["filters"]["wlan"]


def test_bad_login_is_rejected_without_starting_a_session(client):
    response = login(client, "wrong")

    assert response.status_code == 401
    assert response.get_json()["code"] == "auth_failed"
    assert client.get("/api/overview").status_code == 401


def test_login_guard_blocks_a_fourth_attempt(client):
    for _ in range(3):
        response = login(client, "wrong")
        assert response.status_code == 401

    response = login(client, "wrong")

    assert response.status_code == 429
    assert response.get_json()["code"] == "login_throttled"


def test_login_rejects_missing_fields_and_non_json(client):
    response = client.post("/api/login", json={"username": "admin"})
    assert response.status_code == 400

    response = client.post("/api/login", data="not json", content_type="text/plain")
    assert response.status_code == 400


def test_wifi_write_requires_csrf_and_strips_passwords(client):
    login_response = login(client)
    csrf = csrf_of(login_response)
    payload = {
        "updates": [
            {
                "domain": WIFI_DOMAIN,
                "ssid": "Home 2.4 New",
                "password": "newpass123",
            }
        ]
    }

    response = client.post("/api/wifi", json=payload)
    assert response.status_code == 403
    assert response.get_json()["code"] == "csrf_failed"
    assert FakeRouter.last.updates == []

    response = client.post(
        "/api/wifi",
        json=payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert FakeRouter.last.updates == payload["updates"]
    assert data["results"][0]["changed"] is True
    assert all("password" not in network for network in data["wifi"])
    assert data["wifi"][0]["ssid"] == "Home 2.4 New"


def test_wifi_password_reveal_is_on_demand_and_requires_csrf(client):
    login_response = login(client)
    csrf = csrf_of(login_response)

    # The regular listing never contains passphrases.
    listed = client.get("/api/wifi").get_json()["data"]["wifi"]
    assert all("password" not in network for network in listed)

    response = client.post("/api/wifi/reveal", json={"domain": WIFI_DOMAIN})
    assert response.status_code == 403
    assert response.get_json()["code"] == "csrf_failed"

    response = client.post(
        "/api/wifi/reveal",
        json={"domain": WIFI_DOMAIN},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    revealed = response.get_json()["data"]
    assert revealed["available"] is True
    assert revealed["password"] == "should-never-leak"
    assert revealed["masked"] is False

    response = client.post(
        "/api/wifi/reveal",
        json={"domain": "missing-domain"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "validation_error"


def test_wifi_password_reveal_reports_masked_networks(client):
    login_response = login(client)
    csrf = csrf_of(login_response)
    FakeRouter.last.networks[0]["password_masked"] = True
    FakeRouter.last.networks[0]["password"] = None

    response = client.post(
        "/api/wifi/reveal",
        json={"domain": WIFI_DOMAIN},
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200
    revealed = response.get_json()["data"]
    assert revealed["available"] is False
    assert revealed["password"] is None
    assert revealed["masked"] is True


def test_wifi_write_validates_payload_shape(client):
    login_response = login(client)
    csrf = csrf_of(login_response)

    response = client.post(
        "/api/wifi",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400

    response = client.post(
        "/api/wifi",
        json={"updates": []},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400


def test_mac_filter_read_requires_login(client):
    assert client.get("/api/mac-filters").status_code == 401

    login(client)
    response = client.get("/api/mac-filters")
    assert response.status_code == 200
    filters = response.get_json()["data"]["filters"]
    assert filters["global"]["enabled"] is False
    assert filters["wlan"]["ssids"][0]["ssid"] == "Home 2.4"


def test_block_requires_csrf_confirmation_and_filter_confirmation(client):
    login_response = login(client)
    csrf = csrf_of(login_response)
    mac = "02:00:00:00:00:05"

    response = client.post("/api/block", json={"mac": mac, "confirm": True})
    assert response.status_code == 403
    assert response.get_json()["code"] == "csrf_failed"
    assert FakeRouter.last.filters["global"]["enabled"] is False

    response = client.post(
        "/api/block",
        json={"mac": mac},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "confirmation_required"
    assert FakeRouter.last.filters["global"]["enabled"] is False

    response = client.post(
        "/api/block",
        json={"mac": mac, "confirm": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 409
    assert response.get_json()["code"] == "filter_confirmation_required"
    assert FakeRouter.last.filters["global"]["enabled"] is False

    response = client.post(
        "/api/block",
        json={"mac": mac, "confirm": True, "confirm_filters": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["verified"] is True
    assert data["blocked"] is True
    assert data["filters"]["global"]["enabled"] is True
    assert data["filters"]["wlan"]["enabled"] is True
    assert any(
        entry["mac"] == mac
        for entry in data["filters"]["global"]["entries"]
    )
    assert any(
        entry["mac"] == mac and entry["ssid"] == "SSID-1"
        for entry in data["filters"]["wlan"]["entries"]
    )
    assert data["fetched_at"]
    assert FakeRouter.last.block_calls[0]["self_ips"] == {"127.0.0.1"}


def test_block_passes_the_5ghz_setting_and_defaults_to_2_4_only(client):
    login_response = login(client)
    csrf = csrf_of(login_response)
    mac = "02:00:00:00:00:05"
    FakeRouter.last.filters["wlan"]["ssids"].append(
        {
            "name": "SSID-9",
            "ssid": "Home 5",
            "band": "5GHz",
            "domain": "InternetGatewayDevice.LANDevice.1.WLANConfiguration.9",
        }
    )

    response = client.post(
        "/api/block",
        json={"mac": mac, "confirm": True, "confirm_filters": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["include_5ghz"] is False
    assert FakeRouter.last.block_calls[-1]["include_5ghz"] is False
    assert [entry["ssid"] for entry in data["filters"]["wlan"]["entries"]] == [
        "SSID-1"
    ]

    response = client.post(
        "/api/block",
        json={
            "mac": mac,
            "confirm": True,
            "include_5ghz": True,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["include_5ghz"] is True
    assert FakeRouter.last.block_calls[-1]["include_5ghz"] is True
    assert [entry["ssid"] for entry in data["filters"]["wlan"]["entries"]] == [
        "SSID-1",
        "SSID-9",
    ]


def test_block_refuses_the_router_and_whitelist_mode(client):
    login_response = login(client)
    csrf = csrf_of(login_response)

    response = client.post(
        "/api/block",
        json={
            "mac": "02:00:00:00:00:04",
            "confirm": True,
            "confirm_filters": True,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "validation_error"

    FakeRouter.last.filters["global"]["mode"] = "whitelist"
    response = client.post(
        "/api/block",
        json={
            "mac": "02:00:00:00:00:05",
            "confirm": True,
            "confirm_filters": True,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    assert "whitelist" in response.get_json()["error"].lower()


def test_unblock_requires_csrf_and_confirmation(client):
    login_response = login(client)
    csrf = csrf_of(login_response)
    mac = "02:00:00:00:00:05"

    client.post(
        "/api/block",
        json={"mac": mac, "confirm": True, "confirm_filters": True},
        headers={"X-CSRF-Token": csrf},
    )

    response = client.post(
        "/api/unblock",
        json={"mac": mac},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "confirmation_required"

    response = client.post(
        "/api/unblock",
        json={"mac": mac, "confirm": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["verified"] is True
    assert data["filters"]["global"]["enabled"] is True
    assert data["filters"]["wlan"]["enabled"] is True
    assert not data["filters"]["global"]["entries"]
    assert not data["filters"]["wlan"]["entries"]
    assert FakeRouter.last.unblock_calls == [mac]


def test_devices_refresh_includes_filter_state(client):
    login(client)

    response = client.get("/api/devices")

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert len(data["devices"]) == 2
    assert data["filters"]["global"]["limit"] == 8


def test_restart_requires_csrf_and_explicit_confirmation(client):
    login_response = login(client)
    csrf = csrf_of(login_response)

    response = client.post("/api/restart", json={"confirm": True})
    assert response.status_code == 403
    assert response.get_json()["code"] == "csrf_failed"
    assert FakeRouter.last.restarts == 0

    response = client.post("/api/restart", json={}, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 400
    assert response.get_json()["code"] == "confirmation_required"
    assert FakeRouter.last.restarts == 0

    response = client.post(
        "/api/restart",
        json={"confirm": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["accepted"] is True
    assert FakeRouter.last.restarts == 1

    # The dashboard signs the user out because the router-side session dies
    # with the reboot.
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/session").get_json()["data"]["authenticated"] is False


def test_failed_restart_keeps_the_dashboard_session(client, monkeypatch):
    login_response = login(client)
    csrf = csrf_of(login_response)

    def fail_restart():
        raise server.RouterError("The router did not accept the restart command.")

    monkeypatch.setattr(FakeRouter, "restart", lambda self: fail_restart())

    response = client.post(
        "/api/restart",
        json={"confirm": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 502
    assert response.get_json()["code"] == "router_error"

    # Nothing changed, so the user can keep using the dashboard.
    assert client.get("/api/overview").status_code == 200


def test_router_session_expiry_is_reported_and_cleared(client):
    login(client)
    FakeRouter.last.expired = True

    response = client.get("/api/overview")
    assert response.status_code == 401
    assert response.get_json()["code"] == "session_expired"

    response = client.get("/api/overview")
    assert response.status_code == 401
    assert response.get_json()["code"] == "not_authenticated"


def test_logout_invalidates_the_session(client):
    login_response = login(client)
    csrf = csrf_of(login_response)

    response = client.post("/api/logout", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    assert response.get_json()["data"]["authenticated"] is False

    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/session").get_json()["data"]["authenticated"] is False


def test_unknown_api_route_returns_json_404(client):
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.get_json()["code"] == "not_found"
