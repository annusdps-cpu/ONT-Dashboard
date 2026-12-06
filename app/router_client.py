"""Client for the Huawei EchoLife HS8145C5 web interface.

The ONT does not expose a documented API.  This module speaks to the same
internal endpoints as its own web UI and parses the JavaScript data structures
that those pages embed.

All state lives in a ``requests.Session``.  The Flask layer decides how long a
session lives and never writes router credentials to disk.
"""

from __future__ import annotations

import base64
import html
import ipaddress
import re
import socket
import threading
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlparse

import requests


class RouterError(RuntimeError):
    """The router could not complete a request."""


class AuthError(RouterError):
    """The router rejected the supplied credentials."""


class SessionExpiredError(RouterError):
    """The router-side login session is no longer valid."""


class ValidationError(RouterError):
    """A Wi-Fi value failed validation before it was sent to the router."""


class FilterConfirmationRequired(RouterError):
    """Enabling a disabled MAC filter needs an explicit confirmation."""


@dataclass(frozen=True)
class RouterConfig:
    router_url: str = "http://192.168.100.1"
    timeout: float = 12.0


DEVICE_KEYS = [
    "Domain",
    "IpAddr",
    "MacAddr",
    "Port",
    "IpType",
    "DevType",
    "DevStatus",
    "PortType",
    "Time",
    "HostName",
    "IPv4Enabled",
    "IPv6Enabled",
    "DeviceType",
    "UserDevAlias",
    "UserSpecifiedDeviceType",
    "LeaseTimeRemaining",
]

SYSTEM_KEYS = [
    "domain",
    "SerialNumber",
    "HardwareVersion",
    "SoftwareVersion",
    "ModelName",
    "VendorID",
    "ReleaseTime",
    "Mac",
    "Description",
    "ManufactureInfo",
    "DeviceAlias",
]

WLAN_WIFI_KEYS = [
    "domain",
    "name",
    "enable",
    "ssid",
    "mode",
    "channel",
    "power",
    "country",
    "auto_channel",
    "channel_width",
]

WLAN_KEYS = [
    "domain",
    "name",
    "enable",
    "ssid",
    "wlHide",
    "DeviceNum",
    "wmmEnable",
    "BeaconType",
    "BasicEncryptionModes",
    "BasicAuthenticationMode",
    "KeyIndex",
    "EncryptionLevel",
    "WPAEncryptionModes",
    "WPAAuthenticationMode",
    "IEEE11iEncryptionModes",
    "IEEE11iAuthenticationMode",
    "X_HW_WPAand11iEncryptionModes",
    "X_HW_WPAand11iAuthenticationMode",
    "WPARekey",
    "RadiusServer",
    "RadiusPort",
    "RadiusKey",
    "X_HW_ServiceEnable",
    "LowerLayers",
    "X_HW_WAPIEncryptionModes",
    "X_HW_WAPIAuthenticationMode",
    "X_HW_WAPIServer",
    "X_HW_WAPIPort",
    "X_HW_WPSConfigurated",
    "UAPSDEnable",
    "IsolationEnable",
]


def _clean(value: Any) -> str:
    value = "" if value is None else str(value)
    return "" if value in ("--", "None", "null") else value


def _format_mac(value: Any) -> str:
    cleaned = re.sub(r"[^0-9A-Fa-f]", "", _clean(value)).upper()
    if len(cleaned) == 12:
        return ":".join(cleaned[i : i + 2] for i in range(0, 12, 2))
    return _clean(value)


def _instance_from_domain(domain: str) -> int | None:
    match = re.search(r"WLANConfiguration\.(\d+)", domain or "")
    return int(match.group(1)) if match else None


def _infer_os(dev_type: str, hostname: str) -> str:
    text = f"{dev_type} {hostname}".lower()
    if "android" in text:
        return "Android"
    if any(token in text for token in ("iphone", "ipad", "ios")):
        return "iOS"
    if any(token in text for token in ("msft", "windows", "desktop-")):
        return "Windows"
    if "linux" in text:
        return "Linux"
    if any(token in text for token in ("macbook", "imac", "apple")):
        return "Apple"
    return ""


def _encryption_label(value: str) -> str:
    labels = {
        "TKIPandAESEncryption": "TKIP/AES",
        "AESEncryption": "AES",
        "TKIPEncryption": "TKIP",
        "WEPEncryption": "WEP",
        "None": "None",
    }
    return labels.get(value, value or "")


def _security_label(beacon_type: str, encryption: str) -> str:
    beacon = beacon_type or ""
    if beacon == "WPAand11i":
        base = "WPA/WPA2"
    elif beacon in ("11i", "WPA2"):
        base = "WPA2"
    elif beacon == "WPA":
        base = "WPA"
    elif beacon == "Basic":
        base = "Open" if encryption in ("", "None") else "WEP"
    elif beacon:
        base = beacon
    else:
        base = "Unknown"

    if base == "Open":
        return "Open network"
    if base == "WEP":
        return "WEP (legacy)"
    enc = _encryption_label(encryption)
    return f"{base} · {enc}" if enc and enc != "None" else base


def _wifi_generation(mode: str) -> str:
    mode = (mode or "").lower()
    if "11ax" in mode:
        return "Wi-Fi 6"
    if "11ac" in mode:
        return "Wi-Fi 5"
    if mode in ("11bgn", "11bg", "11gn", "11n"):
        return "Wi-Fi 4"
    if "11a" in mode:
        return "802.11a"
    if "11b" in mode or "11g" in mode:
        return "802.11b/g"
    return ""


def _channel_label(channel: Any) -> str:
    channel = _clean(channel)
    if channel in ("", "0"):
        return "Auto"
    return channel


MAC_PATTERN = re.compile(r"^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$")
MACFILTER_PAGE = "/html/bbsp/macfilter/macfilter.asp"
WLAN_MACFILTER_PAGE = "/html/bbsp/wlanmacfilter/wlanmacfilter.asp"
WLAN_LIST_PAGE = "/html/amp/common/wlan_list.asp"
MACFILTER_LIMIT = 8


def _valid_mac(value: Any) -> str:
    mac = _format_mac(value)
    return mac if MAC_PATTERN.fullmatch(mac) else ""


def _is_multicast_mac(mac: str) -> bool:
    try:
        return bool(int(mac.split(":", 1)[0], 16) & 1)
    except (ValueError, IndexError):
        return True


def _is_5ghz_band(band: Any) -> bool:
    """Return True for the router's 5 GHz band labels.

    The MAC filter page reports the raw ``WlanInfo`` band value (for example
    ``5GHz``), while the Wi-Fi page uses a normalized label.  Treat both the
    same and never infer the band from an SSID name.
    """
    value = re.sub(r"\s+", "", _clean(band)).lower()
    return value.startswith("5")


def _local_ipv4_addresses(host: str = "", port: int = 80) -> set[str]:
    """Best-effort local IPv4 addresses for the device running this client."""
    addresses: set[str] = {"127.0.0.1"}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            candidate = str(info[4][0])
            try:
                if not ipaddress.ip_address(candidate).is_loopback:
                    addresses.add(candidate)
            except ValueError:
                pass
    except OSError:
        pass

    if host:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.settimeout(0.25)
                probe.connect((host, port))
                candidate = str(probe.getsockname()[0])
                if candidate and not candidate.startswith("0."):
                    addresses.add(candidate)
        except OSError:
            pass
    return addresses


class HuaweiRouterClient:
    """A single authenticated conversation with the router."""

    def __init__(self, config: RouterConfig):
        parsed = urlparse(config.router_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("router_url must be an http:// or https:// URL")

        self.config = config
        self.base = config.router_url.rstrip("/")
        self.host = parsed.hostname or ""
        self.session = self._new_session()
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # HTTP plumbing
    # ------------------------------------------------------------------

    def _new_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Connection": "close",
            }
        )
        return session

    def _url(self, path: str) -> str:
        if path.startswith(("http://", "https://")):
            return path
        return f"{self.base}/{path.lstrip('/')}"

    def _set_cookie(self, name: str, value: str) -> None:
        self.session.cookies.set(name, value, domain=self.host, path="/")

    def _has_login_cookie(self) -> bool:
        return any(
            cookie.name == "Cookie" and "sid=" in (cookie.value or "")
            for cookie in self.session.cookies
        )

    @staticmethod
    def _is_session_expired(body: str) -> bool:
        if "Waiting..." not in body or "pageName" not in body:
            return False
        match = re.search(r"var\s+pageName\s*=\s*['\"]([^'\"]*)['\"]", body)
        if match and match.group(1).strip() in ("", "/"):
            return True
        return bool(
            re.search(
                r"(?:location\.href|location\.replace)\s*\(\s*['\"]/?login\.asp['\"]",
                body,
                re.IGNORECASE,
            )
        )

    def _request_page(
        self,
        path: str,
        *,
        method: str = "GET",
        data: dict[str, Any] | None = None,
        referer: str | None = None,
        allow_redirects: bool = True,
        tolerate_connection_loss: bool = False,
        timeout: float | None = None,
    ) -> str:
        headers = {"Referer": referer or self._url("/index.asp")}
        try:
            response = self.session.request(
                method,
                self._url(path),
                data=data,
                headers=headers,
                timeout=timeout or self.config.timeout,
                allow_redirects=allow_redirects,
            )
        except requests.RequestException as exc:
            if tolerate_connection_loss:
                # A reboot drops the connection after the command is sent.
                return ""
            raise RouterError(
                "Could not reach the router. Check that this device is on the "
                "router's network and try again."
            ) from exc

        if response.status_code >= 400:
            raise RouterError(f"The router returned HTTP {response.status_code}.")

        body = response.content.decode("utf-8-sig", errors="replace")
        if self._is_session_expired(body):
            raise SessionExpiredError("The router session expired. Sign in again.")
        return body

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    @staticmethod
    def _login_failure_message(body: str) -> str:
        lock_match = re.search(r"var\s+LockLeftTime\s*=\s*'?(\d+)'?", body)
        lock_left = int(lock_match.group(1)) if lock_match else 0
        times_match = re.search(r"var\s+LoginTimes\s*=\s*'?(\d+)'?", body)
        login_times = int(times_match.group(1)) if times_match else 0

        if lock_left > 0:
            return (
                "Too many failed attempts. The router is locked for about "
                f"{lock_left} seconds."
            )
        if login_times:
            remaining = max(0, 3 - login_times)
            if remaining:
                return (
                    "Incorrect username or password. "
                    f"{remaining} attempt(s) left before the router locks."
                )
            return "The router is temporarily locked after repeated failed attempts."
        return "Login failed. Check your username and password."

    def login(self, username: str, password: str) -> None:
        username = (username or "").strip()
        if not username or not password:
            raise AuthError("Enter your router username and password.")

        with self._lock:
            self.session.cookies.clear()
            try:
                token_response = self.session.get(
                    self._url("/asp/GetRandCount.asp"),
                    headers={"Referer": self._url("/")},
                    timeout=self.config.timeout,
                )
                token_response.raise_for_status()
            except requests.RequestException as exc:
                raise RouterError(
                    f"Could not reach the router at {self.base}. Check the "
                    "connection and try again."
                ) from exc

            token = token_response.content.decode("utf-8-sig", errors="replace").strip()
            if not token or len(token) > 128:
                raise RouterError("The router did not return a login token.")

            # The router's login page sets this cookie before submitting.
            self._set_cookie("Cookie", "body:Language:english:id=-1")

            try:
                response = self.session.post(
                    self._url("/login.cgi"),
                    data={
                        "UserName": username,
                        "PassWord": base64.b64encode(password.encode("utf-8")).decode("ascii"),
                        "Language": "english",
                        "x.X_HW_Token": token,
                    },
                    headers={"Referer": self._url("/"), "Origin": self.base},
                    timeout=self.config.timeout,
                    allow_redirects=True,
                )
            except requests.RequestException as exc:
                raise RouterError(
                    "Lost contact with the router while signing in. Try again."
                ) from exc

            if response.status_code >= 400:
                raise RouterError(f"The router returned HTTP {response.status_code}.")

            body = response.content.decode("utf-8-sig", errors="replace")
            if not self._has_login_cookie():
                raise AuthError(self._login_failure_message(body))

            # A cookie alone is not enough: confirm access to a protected page.
            try:
                self._request_page("/html/ssmp/deviceinfo/deviceinfo.asp")
            except SessionExpiredError as exc:
                raise AuthError(
                    "The router did not accept this login. Check your credentials "
                    "and try again."
                ) from exc

    def close(self) -> None:
        try:
            self.session.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Router control
    # ------------------------------------------------------------------

    RESTART_PAGE = "/html/ssmp/cfgfile/cfgfile.asp"
    RESTART_ACTION = (
        "/html/ssmp/cfgfile/set.cgi?"
        "x=InternetGatewayDevice.X_HW_DEBUG.SSP.DBSave"
        "&y=InternetGatewayDevice.X_HW_DEBUG.SMP.DM.ResetBoard"
        "&RequestFile=html/ssmp/cfgfile/cfgfile.asp"
    )

    def restart(self) -> dict[str, Any]:
        """Save the current configuration and reboot the router.

        The firmware's own "Save and Reboot" button submits this exact form.
        The router normally drops the connection while rebooting, so a
        transport error after the POST is treated as accepted rather than as a
        failed restart.
        """
        with self._lock:
            page = self._request_page(self.RESTART_PAGE)
            token = self._extract_input_value(page, "onttoken")
            if not token:
                raise RouterError(
                    "Could not read the router's restart token. Refresh and try again."
                )

            self._request_page(
                self.RESTART_ACTION,
                method="POST",
                data={"x.X_HW_Token": token},
                referer=self._url(self.RESTART_PAGE),
                allow_redirects=False,
                tolerate_connection_loss=True,
                timeout=min(self.config.timeout, 6.0),
            )

        return {
            "accepted": True,
            "message": (
                "Restart command sent. The router will be offline for about "
                "1–2 minutes. Reconnect to Wi-Fi and sign in again."
            ),
        }

    # ------------------------------------------------------------------
    # MAC filters
    # ------------------------------------------------------------------

    GLOBAL_FILTER_SET = (
        "/html/bbsp/macfilter/set.cgi?"
        "x=InternetGatewayDevice.X_HW_Security"
        "&RequestFile=html/bbsp/macfilter/macfilter.asp"
    )
    GLOBAL_FILTER_ADD = (
        "/html/bbsp/macfilter/add.cgi?"
        "x=InternetGatewayDevice.X_HW_Security.MacFilter"
        "&RequestFile=html/bbsp/macfilter/macfilter.asp"
    )
    GLOBAL_FILTER_DEL = (
        "/html/bbsp/macfilter/del.cgi?"
        "x=InternetGatewayDevice.X_HW_Security.MacFilter"
        "&RequestFile=html/bbsp/macfilter/macfilter.asp"
    )
    WLAN_FILTER_SET = (
        "/html/bbsp/wlanmacfilter/set.cgi?"
        "x=InternetGatewayDevice.X_HW_Security"
        "&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp"
    )
    WLAN_FILTER_ADD = (
        "/html/bbsp/wlanmacfilter/add.cgi?"
        "x=InternetGatewayDevice.X_HW_Security.WLANMacFilter"
        "&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp"
    )
    WLAN_FILTER_DEL = (
        "/html/bbsp/wlanmacfilter/del.cgi?"
        "x=InternetGatewayDevice.X_HW_Security.WLANMacFilter"
        "&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp"
    )

    @staticmethod
    def _parse_mac_filter_page(page: str) -> dict[str, Any]:
        entries: list[dict[str, str]] = []
        array = HuaweiRouterClient._extract_js_array(page, "MacFilter") or ""
        for obj in HuaweiRouterClient._parse_js_new_objects(array, "stMacFilter"):
            if len(obj) < 2:
                continue
            mac = _valid_mac(obj[1])
            if not mac:
                continue
            entries.append({"domain": _clean(obj[0]), "mac": mac})

        raw_mode = HuaweiRouterClient._extract_js_string(page, "Mode", "")
        mode = (
            "whitelist"
            if raw_mode == "1"
            else "blacklist"
            if raw_mode == "0"
            else "unknown"
        )
        return {
            "present": "enableFilter" in page,
            "enabled": HuaweiRouterClient._extract_js_string(
                page, "enableFilter", "0"
            )
            == "1",
            "mode": mode,
            "entries": entries,
            "token": HuaweiRouterClient._extract_input_value(page, "onttoken"),
            "limit": MACFILTER_LIMIT,
        }

    @staticmethod
    def _parse_wlan_mac_filter_page(page: str) -> dict[str, Any]:
        entries: list[dict[str, str]] = []
        array = HuaweiRouterClient._extract_js_array(page, "MacFilterSrc") or ""
        for obj in HuaweiRouterClient._parse_js_new_objects(array, "stMacFilter"):
            if len(obj) < 3:
                continue
            mac = _valid_mac(obj[2])
            if not mac:
                continue
            entries.append(
                {
                    "domain": _clean(obj[0]),
                    "ssid": _clean(obj[1]),
                    "mac": mac,
                }
            )

        raw_mode = HuaweiRouterClient._extract_js_string(page, "Mode", "")
        mode = (
            "whitelist"
            if raw_mode == "1"
            else "blacklist"
            if raw_mode == "0"
            else "unknown"
        )
        return {
            "present": "enableFilter" in page,
            "enabled": HuaweiRouterClient._extract_js_string(
                page, "enableFilter", "0"
            )
            == "1",
            "mode": mode,
            "entries": entries,
            "token": HuaweiRouterClient._extract_input_value(page, "onttoken"),
            "limit": MACFILTER_LIMIT,
            "ssids": [],
        }

    @staticmethod
    def _parse_wlan_list_page(page: str) -> list[dict[str, str]]:
        ssids: list[dict[str, str]] = []
        seen: set[str] = set()
        array = HuaweiRouterClient._extract_js_array(page, "WlanInfo") or ""
        for obj in HuaweiRouterClient._parse_js_new_objects(array, "stWlanInfo"):
            if len(obj) < 6:
                continue
            domain, _name, ssid, service_enable, enabled, band = obj[:6]
            instance = _instance_from_domain(domain)
            if instance is None:
                continue
            if _clean(service_enable) != "1" or _clean(enabled) != "1":
                continue
            name = f"SSID-{instance}"
            if name in seen:
                continue
            seen.add(name)
            ssids.append(
                {
                    "name": name,
                    "ssid": _clean(ssid),
                    "band": _clean(band),
                    "domain": _clean(domain),
                }
            )
        ssids.sort(key=lambda item: item["name"])
        return ssids

    def _read_global_filter(self) -> dict[str, Any]:
        return self._parse_mac_filter_page(self._request_page(MACFILTER_PAGE))

    def _read_wlan_filter(self) -> dict[str, Any]:
        return self._parse_wlan_mac_filter_page(
            self._request_page(WLAN_MACFILTER_PAGE)
        )

    def _read_mac_filters(self) -> dict[str, Any]:
        global_filter = self._read_global_filter()
        wlan_filter = self._read_wlan_filter()
        wlan_filter["ssids"] = self._parse_wlan_list_page(
            self._request_page(WLAN_LIST_PAGE)
        )
        return {"global": global_filter, "wlan": wlan_filter}

    @staticmethod
    def _public_mac_filters(snapshot: dict[str, Any]) -> dict[str, Any]:
        public: dict[str, Any] = {}
        for key in ("global", "wlan"):
            state = snapshot[key]
            public[key] = {
                field: value
                for field, value in state.items()
                if field not in ("token",)
            }
        return public

    def get_mac_filters(self) -> dict[str, Any]:
        """Read both MAC filters and the active SSID list without writing."""
        with self._lock:
            return self._public_mac_filters(self._read_mac_filters())

    @staticmethod
    def _require_blacklist(snapshot: dict[str, Any]) -> None:
        global_filter = snapshot["global"]
        wlan_filter = snapshot["wlan"]
        if not global_filter["present"] or not wlan_filter["present"]:
            raise ValidationError(
                "This router did not expose its MAC filter pages, so device "
                "blocking is not available."
            )
        if (
            global_filter["mode"] != "blacklist"
            or wlan_filter["mode"] != "blacklist"
        ):
            raise ValidationError(
                "MAC filtering is set to whitelist mode. This dashboard will "
                "not add or remove entries there, because that would block "
                "every other device. Change both filters to blacklist mode in "
                "the router's own settings first."
            )

    def _assert_safe_block_target(
        self,
        mac: str,
        extra_self_ips: set[str] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        if not mac:
            raise ValidationError("Choose a device with a valid MAC address.")
        if mac == "00:00:00:00:00:00" or _is_multicast_mac(mac):
            raise ValidationError(
                "That is not a valid device MAC address, so it cannot be blocked."
            )

        system = self.get_system_info()
        router_mac = _valid_mac(system.get("device", {}).get("mac", ""))
        if not router_mac:
            raise RouterError(
                "Could not read the router's own MAC address. To avoid "
                "disconnecting the router, blocking is unavailable until the "
                "router reports it."
            )
        if mac == router_mac:
            raise ValidationError(
                "The router's own MAC address cannot be blocked."
            )

        devices = self.get_devices()
        local_ips = _local_ipv4_addresses(
            self.host, 443 if self.base.startswith("https://") else 80
        )
        for value in extra_self_ips or set():
            candidate = str(value or "").strip()
            try:
                if candidate and not ipaddress.ip_address(candidate).is_loopback:
                    local_ips.add(candidate)
            except ValueError:
                pass
        own_macs = {
            device["mac"]
            for device in devices
            if device.get("mac") and device.get("ip") in local_ips
        }
        if mac in own_macs:
            raise ValidationError(
                "That is the device running this dashboard. It cannot block "
                "itself."
            )

        target = next(
            (device for device in devices if device.get("mac") == mac),
            None,
        )
        return system, target

    def _post_filter(self, path: str, page: str, data: dict[str, Any]) -> None:
        self._request_page(
            path,
            method="POST",
            data=data,
            referer=self._url(page),
            allow_redirects=True,
        )

    def _set_filter_enabled(
        self,
        page: str,
        state: dict[str, Any],
        right_field: str,
        policy_field: str,
        set_path: str,
    ) -> None:
        token = str(state.get("token") or "")
        if not token:
            raise RouterError(
                "Could not read the router's MAC filter token. Refresh and try again."
            )
        self._post_filter(
            set_path,
            page,
            {
                right_field: "1",
                policy_field: "0",
                "x.X_HW_Token": token,
            },
        )

    @staticmethod
    def _has_global_entry(snapshot: dict[str, Any], mac: str) -> bool:
        return any(
            entry["mac"] == mac for entry in snapshot["global"]["entries"]
        )

    @staticmethod
    def _wlan_has_entry(
        snapshot: dict[str, Any], mac: str, ssid_name: str
    ) -> bool:
        return any(
            entry["mac"] == mac and entry["ssid"] == ssid_name
            for entry in snapshot["wlan"]["entries"]
        )

    @staticmethod
    def _required_ssids(
        snapshot: dict[str, Any], include_5ghz: bool
    ) -> list[str]:
        """List the SSIDs a block must cover for the selected band mode.

        The HS8145C5 is a 2.4 GHz-only router.  Its firmware can still report
        a phantom 5 GHz SSID, so the default mode verifies and writes only the
        2.4 GHz SSIDs.  Unblocking always removes entries for every SSID.
        """
        ssids = [
            item
            for item in snapshot["wlan"]["ssids"]
            if isinstance(item, dict) and item.get("name")
        ]
        if include_5ghz:
            return [str(item["name"]) for item in ssids]
        return [
            str(item["name"])
            for item in ssids
            if not _is_5ghz_band(item.get("band"))
        ]

    @classmethod
    def _block_result(
        cls,
        mac: str,
        name: str,
        snapshot: dict[str, Any],
        steps: list[dict[str, Any]],
        *,
        include_5ghz: bool = False,
        warning: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        global_filter = snapshot["global"]
        wlan_filter = snapshot["wlan"]
        active_ssids = cls._required_ssids(snapshot, include_5ghz)

        global_active = (
            global_filter["enabled"]
            and global_filter["mode"] == "blacklist"
            and cls._has_global_entry(snapshot, mac)
        )
        wifi_complete = all(
            cls._wlan_has_entry(snapshot, mac, ssid) for ssid in active_ssids
        )
        wifi_active = (
            wlan_filter["enabled"]
            and wlan_filter["mode"] == "blacklist"
            and wifi_complete
        )
        blocked = bool(global_active and wifi_active)
        if not blocked and not warning:
            warning = (
                "The router did not confirm the block on both filters. "
                "Refresh to check the current state before assuming the device "
                "is blocked."
            )
        return {
            "mac": mac,
            "name": name,
            "blocked": blocked,
            "verified": blocked,
            "warning": warning,
            "error": error,
            "include_5ghz": include_5ghz,
            "required_ssids": active_ssids,
            "steps": steps,
            "filters": cls._public_mac_filters(snapshot),
        }

    def block_device(
        self,
        mac: str,
        *,
        confirm_filters: bool = False,
        self_ips: set[str] | None = None,
        include_5ghz: bool = False,
    ) -> dict[str, Any]:
        """Add a device to both blacklist filters and verify the result.

        Enabling disabled filters is a separate, confirmed step. The caller
        must pass ``confirm_filters=True`` after showing the user what will
        change. No write is attempted in whitelist mode.

        ``include_5ghz`` controls whether 5 GHz SSIDs are written and verified.
        It defaults to False to match the HS8145C5's real 2.4 GHz-only radio.
        Unblocking always removes every entry for the MAC regardless of this
        setting.
        """
        target_mac = _valid_mac(mac)
        if not target_mac:
            raise ValidationError("Choose a device with a valid MAC address.")

        with self._lock:
            snapshot = self._read_mac_filters()
            self._require_blacklist(snapshot)

            global_filter = snapshot["global"]
            wlan_filter = snapshot["wlan"]
            if not global_filter["token"] or not wlan_filter["token"]:
                raise RouterError(
                    "Could not read the router's MAC filter token. Refresh and try again."
                )

            _system, target = self._assert_safe_block_target(
                target_mac, self_ips
            )
            name = str((target or {}).get("name") or "")

            active_ssids = self._required_ssids(snapshot, include_5ghz)
            if wlan_filter["ssids"] and not active_ssids:
                raise ValidationError(
                    "The router only reported 5 GHz Wi-Fi networks, so a "
                    "2.4 GHz-only block would not cover Wi-Fi. Turn on 5 GHz "
                    "features in Dashboard settings and try again."
                )
            global_has = self._has_global_entry(snapshot, target_mac)
            wlan_has = {
                ssid: self._wlan_has_entry(snapshot, target_mac, ssid)
                for ssid in active_ssids
            }

            if not global_has and len(global_filter["entries"]) >= MACFILTER_LIMIT:
                raise ValidationError(
                    "The global MAC filter is full (8 entries). Unblock a "
                    "device before adding another one."
                )
            for ssid in active_ssids:
                count = sum(
                    1
                    for entry in wlan_filter["entries"]
                    if entry["ssid"] == ssid
                )
                if not wlan_has[ssid] and count >= MACFILTER_LIMIT:
                    raise ValidationError(
                        f"The Wi-Fi MAC filter for {ssid} is full (8 entries). "
                        "Unblock a device before adding another one."
                    )

            filters_disabled = not (
                global_filter["enabled"] and wlan_filter["enabled"]
            )
            if filters_disabled and not confirm_filters:
                raise FilterConfirmationRequired(
                    "MAC filtering is off. Confirm that you want to turn on "
                    "both the global and Wi-Fi filters in blacklist mode before "
                    "blocking this device."
                )

            steps: list[dict[str, Any]] = []

            if filters_disabled:
                try:
                    if not global_filter["enabled"]:
                        self._set_filter_enabled(
                            MACFILTER_PAGE,
                            global_filter,
                            "x.MacFilterRight",
                            "x.MacFilterPolicy",
                            self.GLOBAL_FILTER_SET,
                        )
                        steps.append(
                            {
                                "filter": "global",
                                "action": "enable",
                                "ok": True,
                            }
                        )
                    if not wlan_filter["enabled"]:
                        self._set_filter_enabled(
                            WLAN_MACFILTER_PAGE,
                            wlan_filter,
                            "x.WlanMacFilterRight",
                            "x.WlanMacFilterPolicy",
                            self.WLAN_FILTER_SET,
                        )
                        steps.append(
                            {
                                "filter": "wifi",
                                "action": "enable",
                                "ok": True,
                            }
                        )
                except RouterError as exc:
                    snapshot = self._read_mac_filters()
                    steps.append(
                        {
                            "filter": "filters",
                            "action": "enable",
                            "ok": False,
                            "message": str(exc),
                        }
                    )
                    return self._block_result(
                        target_mac,
                        name,
                        snapshot,
                        steps,
                        include_5ghz=include_5ghz,
                        warning=(
                            "The router did not confirm that MAC filtering was "
                            f"turned on ({exc}). No device was blocked."
                        ),
                    )

                snapshot = self._read_mac_filters()
                if (
                    not snapshot["global"]["enabled"]
                    or not snapshot["wlan"]["enabled"]
                    or snapshot["global"]["mode"] != "blacklist"
                    or snapshot["wlan"]["mode"] != "blacklist"
                ):
                    steps.append(
                        {
                            "filter": "filters",
                            "action": "verify",
                            "ok": False,
                        }
                    )
                    return self._block_result(
                        target_mac,
                        name,
                        snapshot,
                        steps,
                        include_5ghz=include_5ghz,
                        warning=(
                            "The router did not confirm that both MAC filters "
                            "are on in blacklist mode. No device was blocked."
                        ),
                    )
                steps.append(
                    {"filter": "filters", "action": "verify", "ok": True}
                )

            global_filter = snapshot["global"]
            wlan_filter = snapshot["wlan"]

            if not self._has_global_entry(snapshot, target_mac):
                try:
                    self._post_filter(
                        self.GLOBAL_FILTER_ADD,
                        MACFILTER_PAGE,
                        {
                            "x.SourceMACAddress": target_mac,
                            "x.X_HW_Token": global_filter["token"],
                        },
                    )
                    verified = False
                    for delay in (0.0, 0.35):
                        if delay:
                            time.sleep(delay)
                        snapshot["global"] = self._read_global_filter()
                        if self._has_global_entry(snapshot, target_mac):
                            verified = True
                            break
                    steps.append(
                        {
                            "filter": "global",
                            "action": "add",
                            "ok": verified,
                        }
                    )
                    if not verified:
                        final = self._read_mac_filters()
                        return self._block_result(
                            target_mac,
                            name,
                            final,
                            steps,
                            include_5ghz=include_5ghz,
                            warning=(
                                "The router did not confirm the global MAC "
                                "filter entry. The device is not fully blocked."
                            ),
                            error=(
                                "The global MAC filter entry was not confirmed."
                            ),
                        )
                except RouterError as exc:
                    snapshot["global"] = self._read_global_filter()
                    steps.append(
                        {
                            "filter": "global",
                            "action": "add",
                            "ok": False,
                            "message": str(exc),
                        }
                    )
                    final = self._read_mac_filters()
                    return self._block_result(
                        target_mac,
                        name,
                        final,
                        steps,
                        include_5ghz=include_5ghz,
                        warning=(
                            "The router did not accept the global MAC filter "
                            "entry. The device is not blocked."
                        ),
                        error=str(exc),
                    )
            else:
                steps.append(
                    {"filter": "global", "action": "already", "ok": True}
                )

            wlan_filter = snapshot["wlan"]
            for ssid in active_ssids:
                if self._wlan_has_entry(snapshot, target_mac, ssid):
                    steps.append(
                        {
                            "filter": "wifi",
                            "ssid": ssid,
                            "action": "already",
                            "ok": True,
                        }
                    )
                    continue
                try:
                    if not wlan_filter["token"]:
                        raise RouterError(
                            "Could not read the Wi-Fi MAC filter token."
                        )
                    self._post_filter(
                        self.WLAN_FILTER_ADD,
                        WLAN_MACFILTER_PAGE,
                        {
                            "x.SourceMACAddress": target_mac,
                            "x.SSIDName": ssid,
                            "x.Enable": "1",
                            "x.X_HW_Token": wlan_filter["token"],
                        },
                    )
                    verified = False
                    for delay in (0.0, 0.35):
                        if delay:
                            time.sleep(delay)
                        snapshot["wlan"] = self._read_wlan_filter()
                        wlan_filter = snapshot["wlan"]
                        if self._wlan_has_entry(snapshot, target_mac, ssid):
                            verified = True
                            break
                    steps.append(
                        {
                            "filter": "wifi",
                            "ssid": ssid,
                            "action": "add",
                            "ok": verified,
                        }
                    )
                    if not verified:
                        continue
                except RouterError as exc:
                    snapshot["wlan"] = self._read_wlan_filter()
                    wlan_filter = snapshot["wlan"]
                    steps.append(
                        {
                            "filter": "wifi",
                            "ssid": ssid,
                            "action": "add",
                            "ok": False,
                            "message": str(exc),
                        }
                    )

            final = self._read_mac_filters()
            result = self._block_result(
                target_mac,
                name,
                final,
                steps,
                include_5ghz=include_5ghz,
            )
            if not result["blocked"]:
                missing = [
                    ssid
                    for ssid in active_ssids
                    if not self._wlan_has_entry(final, target_mac, ssid)
                ]
                if missing:
                    result["warning"] = (
                        "The device is only partly blocked. Missing Wi-Fi "
                        f"filter entries: {', '.join(missing)}. Unblock and "
                        "retry, or check the router's filter pages."
                    )
            return result

    def unblock_device(self, mac: str) -> dict[str, Any]:
        """Remove a MAC from both blacklist filters. The filters stay enabled."""
        target_mac = _valid_mac(mac)
        if not target_mac:
            raise ValidationError("Choose a device with a valid MAC address.")

        with self._lock:
            snapshot = self._read_mac_filters()
            self._require_blacklist(snapshot)

            global_matches = [
                entry.copy()
                for entry in snapshot["global"]["entries"]
                if entry["mac"] == target_mac
            ]
            wlan_matches = [
                entry.copy()
                for entry in snapshot["wlan"]["entries"]
                if entry["mac"] == target_mac
            ]
            steps: list[dict[str, Any]] = []

            if not global_matches and not wlan_matches:
                return {
                    "mac": target_mac,
                    "unblocked": True,
                    "verified": True,
                    "warning": (
                        "This device is not in either MAC filter, so nothing "
                        "was changed."
                    ),
                    "steps": steps,
                    "filters": self._public_mac_filters(snapshot),
                }

            for entry in global_matches:
                current = self._read_global_filter()
                if not any(
                    item["domain"] == entry["domain"]
                    for item in current["entries"]
                ):
                    continue
                token = str(current.get("token") or "")
                if not token:
                    steps.append(
                        {
                            "filter": "global",
                            "action": "delete",
                            "ok": False,
                            "message": "Missing router token.",
                        }
                    )
                    continue
                try:
                    self._post_filter(
                        self.GLOBAL_FILTER_DEL,
                        MACFILTER_PAGE,
                        {
                            entry["domain"]: "",
                            "x.X_HW_Token": token,
                        },
                    )
                    for delay in (0.0, 0.35):
                        if delay:
                            time.sleep(delay)
                        snapshot["global"] = self._read_global_filter()
                        if not any(
                            item["mac"] == target_mac
                            for item in snapshot["global"]["entries"]
                        ):
                            break
                    steps.append(
                        {
                            "filter": "global",
                            "action": "delete",
                            "ok": not any(
                                item["mac"] == target_mac
                                for item in snapshot["global"]["entries"]
                            ),
                        }
                    )
                except RouterError as exc:
                    steps.append(
                        {
                            "filter": "global",
                            "action": "delete",
                            "ok": False,
                            "message": str(exc),
                        }
                    )

            for entry in wlan_matches:
                current = self._read_wlan_filter()
                if not any(
                    item["domain"] == entry["domain"]
                    for item in current["entries"]
                ):
                    continue
                token = str(current.get("token") or "")
                if not token:
                    steps.append(
                        {
                            "filter": "wifi",
                            "ssid": entry["ssid"],
                            "action": "delete",
                            "ok": False,
                            "message": "Missing router token.",
                        }
                    )
                    continue
                try:
                    self._post_filter(
                        self.WLAN_FILTER_DEL,
                        WLAN_MACFILTER_PAGE,
                        {
                            entry["domain"]: "",
                            "x.X_HW_Token": token,
                        },
                    )
                    for delay in (0.0, 0.35):
                        if delay:
                            time.sleep(delay)
                        snapshot["wlan"] = self._read_wlan_filter()
                        if not any(
                            item["domain"] == entry["domain"]
                            for item in snapshot["wlan"]["entries"]
                        ):
                            break
                    steps.append(
                        {
                            "filter": "wifi",
                            "ssid": entry["ssid"],
                            "action": "delete",
                            "ok": not any(
                                item["domain"] == entry["domain"]
                                for item in snapshot["wlan"]["entries"]
                            ),
                        }
                    )
                except RouterError as exc:
                    steps.append(
                        {
                            "filter": "wifi",
                            "ssid": entry["ssid"],
                            "action": "delete",
                            "ok": False,
                            "message": str(exc),
                        }
                    )

            final = self._read_mac_filters()
            verified = not any(
                entry["mac"] == target_mac
                for entry in final["global"]["entries"]
            ) and not any(
                entry["mac"] == target_mac
                for entry in final["wlan"]["entries"]
            )
            warning = None
            if not verified:
                warning = (
                    "The router did not confirm that every filter entry was "
                    "removed. Refresh and try again."
                )
            return {
                "mac": target_mac,
                "unblocked": verified,
                "verified": verified,
                "warning": warning,
                "steps": steps,
                "filters": self._public_mac_filters(final),
            }

    # ------------------------------------------------------------------
    # JavaScript parsing helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _js_unescape(value: str) -> str:
        def replace(match: re.Match[str]) -> str:
            escape = match.group(1)
            if escape.startswith("x") and len(escape) == 3:
                return chr(int(escape[1:], 16))
            if escape.startswith("u") and len(escape) == 5:
                return chr(int(escape[1:], 16))
            return {
                "n": "\n",
                "r": "\r",
                "t": "\t",
                "b": "\b",
                "f": "\f",
                "v": "\v",
                "0": "\0",
            }.get(escape, escape)

        value = re.sub(r"\\(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|.)", replace, value, flags=re.DOTALL)
        return html.unescape(value)

    @staticmethod
    def _extract_js_array(text: str, var_name: str) -> str | None:
        match = re.search(
            rf"(?:var\s+)?{re.escape(var_name)}\s*=\s*new\s+Array\s*\(",
            text,
        )
        if not match:
            return None

        start = match.end() - 1
        depth = 0
        in_string = False
        escaped = False
        quote_char = ""

        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote_char:
                    in_string = False
            else:
                if char in ('"', "'"):
                    in_string = True
                    quote_char = char
                elif char == "(":
                    depth += 1
                elif char == ")":
                    depth -= 1
                    if depth == 0:
                        return text[start + 1 : index]
        return None

    @staticmethod
    def _parse_js_new_objects(array_content: str, constructor: str) -> list[list[str]]:
        objects: list[list[str]] = []
        pattern = re.compile(rf"new\s+{re.escape(constructor)}\s*\(", re.IGNORECASE)
        for match in pattern.finditer(array_content):
            index = match.end()
            depth = 1
            in_string = False
            escaped = False
            quote_char = ""
            args_start = index

            while index < len(array_content) and depth > 0:
                char = array_content[index]
                if in_string:
                    if escaped:
                        escaped = False
                    elif char == "\\":
                        escaped = True
                    elif char == quote_char:
                        in_string = False
                else:
                    if char in ('"', "'"):
                        in_string = True
                        quote_char = char
                    elif char == "(":
                        depth += 1
                    elif char == ")":
                        depth -= 1
                index += 1

            objects.append(HuaweiRouterClient._split_js_args(array_content[args_start : index - 1]))
        return objects

    @staticmethod
    def _split_js_args(args: str) -> list[str]:
        values: list[str] = []
        current: list[str] = []
        in_string = False
        escaped = False
        quote_char = ""
        depth = 0

        for char in args:
            if in_string:
                current.append(char)
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote_char:
                    in_string = False
            else:
                if char in ('"', "'"):
                    in_string = True
                    quote_char = char
                    current.append(char)
                elif char in "([{":
                    depth += 1
                    current.append(char)
                elif char in ")]}":
                    depth -= 1
                    current.append(char)
                elif char == "," and depth == 0:
                    values.append("".join(current).strip())
                    current = []
                else:
                    current.append(char)

        if current or args.strip():
            values.append("".join(current).strip())

        cleaned: list[str] = []
        for value in values:
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            cleaned.append(HuaweiRouterClient._js_unescape(value))
        return cleaned

    @staticmethod
    def _extract_js_string(text: str, name: str, default: str = "") -> str:
        match = re.search(
            rf"(?:var\s+)?{re.escape(name)}\s*=\s*(['\"])(.*?)\1\s*;",
            text,
            re.DOTALL,
        )
        if not match:
            return default
        return HuaweiRouterClient._js_unescape(match.group(2))

    @staticmethod
    def _extract_input_value(text: str, name: str) -> str:
        tag_match = re.search(
            rf"<input[^>]*\bname\s*=\s*['\"]{re.escape(name)}['\"][^>]*>",
            text,
            re.IGNORECASE,
        )
        if not tag_match:
            return ""
        value_match = re.search(
            r"\bvalue\s*=\s*(['\"])(.*?)\1",
            tag_match.group(0),
            re.IGNORECASE | re.DOTALL,
        )
        return html.unescape(value_match.group(2)) if value_match else ""

    # ------------------------------------------------------------------
    # System information
    # ------------------------------------------------------------------

    def get_system_info(self) -> dict[str, Any]:
        page = self._request_page("/html/ssmp/deviceinfo/deviceinfo.asp")

        device: dict[str, str] = {}
        array = self._extract_js_array(page, "deviceInfos")
        if array:
            objects = self._parse_js_new_objects(array, "stDeviceInfo")
            if objects:
                device = dict(zip(SYSTEM_KEYS, objects[0] + [""] * len(SYSTEM_KEYS)))

        ont_status = ""
        ont_id = ""
        for array_name in ("ontEPONInfos", "ontInfos"):
            array = self._extract_js_array(page, array_name)
            if not array:
                continue
            objects = self._parse_js_new_objects(array, "ONTInfo")
            if objects:
                ont_id = _clean(objects[0][1]) if len(objects[0]) > 1 else ""
                ont_status = _clean(objects[0][2]) if len(objects[0]) > 2 else ""
                break

        return {
            "device": {
                "model": _clean(device.get("ModelName")),
                "vendor": _clean(device.get("VendorID")),
                "hardware": _clean(device.get("HardwareVersion")),
                "software": _clean(device.get("SoftwareVersion")),
                "serial": _clean(device.get("SerialNumber")),
                "mac": _format_mac(device.get("Mac")),
                "description": _clean(device.get("Description")),
                "release_time": _clean(device.get("ReleaseTime")),
                "manufacture_info": _clean(device.get("ManufactureInfo")),
                "alias": _clean(device.get("DeviceAlias")),
            },
            "ont": {
                "status": ont_status or "Unknown",
                "id": ont_id,
                "pon_mode": _clean(self._extract_js_string(page, "ontPonMode")).upper(),
            },
            "usage": {
                "cpu": _clean(self._extract_js_string(page, "cpuUsed")),
                "memory": _clean(self._extract_js_string(page, "memUsed")),
            },
            "optical_power": _clean(self._extract_js_string(page, "opticInfo")),
            "router_time": _clean(self._extract_js_string(page, "systemdsttime")),
            "default_password": self._extract_js_string(page, "IsDefaultPwd") == "1",
        }

    # ------------------------------------------------------------------
    # Connected devices
    # ------------------------------------------------------------------

    def get_devices(self) -> list[dict[str, Any]]:
        page = self._request_page("/html/bbsp/common/GetLanUserDevInfo.asp")

        wifi_modes: dict[str, str] = {}
        wifi_array = self._extract_js_array(page, "WifiWorkingModes")
        if wifi_array:
            for obj in self._parse_js_new_objects(wifi_array, "stWifiWorkingMode"):
                if len(obj) >= 4:
                    wifi_modes[_format_mac(obj[3]).upper()] = _clean(obj[1])

        devices: list[dict[str, Any]] = []
        array = self._extract_js_array(page, "UserDevinfo")
        if not array:
            return devices
        local_ips = _local_ipv4_addresses(
            self.host, 443 if self.base.startswith("https://") else 80
        )

        for obj in self._parse_js_new_objects(array, "USERDevice"):
            raw = dict(zip(DEVICE_KEYS, obj + [""] * len(DEVICE_KEYS)))
            mac = _format_mac(raw.get("MacAddr"))
            hostname = _clean(raw.get("HostName"))
            alias = _clean(raw.get("UserDevAlias"))
            name = alias or hostname or "Unknown device"
            port_type = _clean(raw.get("PortType")).upper()
            online = _clean(raw.get("DevStatus")).lower() == "online"
            connection = (
                "Wi-Fi"
                if port_type == "WIFI"
                else "Ethernet"
                if "ETH" in port_type
                else (_clean(raw.get("PortType")).title() or "Other")
            )
            port = _clean(raw.get("Port"))
            if port in ("LAN0", "SSID0"):
                port = ""
            ip = _clean(raw.get("IpAddr"))

            devices.append(
                {
                    "domain": _clean(raw.get("Domain")),
                    "name": name,
                    "hostname": hostname,
                    "alias": alias,
                    "ip": ip,
                    "mac": mac,
                    "online": online,
                    "status": _clean(raw.get("DevStatus")) or "Unknown",
                    "connection": connection,
                    "port": port,
                    "ip_type": _clean(raw.get("IpType")),
                    "device_type": _clean(raw.get("DevType")),
                    "os": _infer_os(_clean(raw.get("DevType")), hostname),
                    "wifi_mode": wifi_modes.get(mac.upper(), ""),
                    "ipv4": _clean(raw.get("IPv4Enabled")) == "1",
                    "ipv6": _clean(raw.get("IPv6Enabled")) == "1",
                    "lease_remaining": _clean(raw.get("LeaseTimeRemaining")),
                    "is_self": bool(ip) and ip in local_ips,
                }
            )

        devices.sort(
            key=lambda item: (
                not item["online"],
                item["name"].casefold(),
                item["ip"],
            )
        )
        return devices

    # ------------------------------------------------------------------
    # Wi-Fi
    # ------------------------------------------------------------------

    def _parse_wifi_page(self, page: str) -> dict[str, Any]:
        wifi_objects = self._parse_js_new_objects(
            self._extract_js_array(page, "WlanWifiArr") or "",
            "stWlanWifi",
        )
        wlan_objects = self._parse_js_new_objects(
            self._extract_js_array(page, "WlanArr") or "",
            "stWlan",
        )
        psk_objects = self._parse_js_new_objects(
            self._extract_js_array(page, "wpaPskKey") or "",
            "stPreSharedKey",
        )

        wlan_by_instance: dict[int, dict[str, str]] = {}
        for obj in wlan_objects:
            raw = dict(zip(WLAN_KEYS, obj + [""] * len(WLAN_KEYS)))
            instance = _instance_from_domain(raw.get("domain", ""))
            if instance is not None:
                wlan_by_instance[instance] = raw

        psk_by_instance: dict[int, dict[str, str]] = {}
        for obj in psk_objects:
            raw = {
                "domain": obj[0] if len(obj) > 0 else "",
                "value": obj[1] if len(obj) > 1 else "",
                "kpp": obj[2] if len(obj) > 2 else "",
            }
            instance = _instance_from_domain(raw["domain"])
            if instance is not None:
                psk_by_instance[instance] = raw

        password_mask = self._extract_js_string(page, "wifiPasswordMask", "0")
        hi_link_roll = self._extract_js_string(page, "HiLinkRoll", "0")
        kpp_used = self._extract_js_string(page, "kppUsedFlag", "")
        token = self._extract_input_value(page, "onttoken")

        networks: list[dict[str, Any]] = []
        raw_by_domain: dict[str, dict[str, Any]] = {}

        for obj in wifi_objects:
            raw = dict(zip(WLAN_WIFI_KEYS, obj + [""] * len(WLAN_WIFI_KEYS)))
            domain = _clean(raw.get("domain"))
            instance = _instance_from_domain(domain)
            security = wlan_by_instance.get(instance, {})
            psk = psk_by_instance.get(instance, {})

            beacon_type = _clean(security.get("BeaconType"))
            if beacon_type == "WPAand11i":
                encryption = _clean(security.get("X_HW_WPAand11iEncryptionModes"))
                auth_mode = _clean(security.get("X_HW_WPAand11iAuthenticationMode"))
            elif beacon_type in ("11i", "WPA2"):
                encryption = _clean(security.get("IEEE11iEncryptionModes"))
                auth_mode = _clean(security.get("IEEE11iAuthenticationMode"))
            elif beacon_type == "WPA":
                encryption = _clean(security.get("WPAEncryptionModes"))
                auth_mode = _clean(security.get("WPAAuthenticationMode"))
            else:
                encryption = _clean(security.get("BasicEncryptionModes"))
                auth_mode = _clean(security.get("BasicAuthenticationMode"))

            lower_layers = _clean(security.get("LowerLayers"))
            radio_match = re.search(r"Radio\.(\d+)", lower_layers)
            mode = _clean(raw.get("mode"))
            if radio_match:
                radio = int(radio_match.group(1))
                band, band_key = (
                    ("2.4 GHz", "2.4g")
                    if radio == 1
                    else ("5 GHz", "5g")
                    if radio == 2
                    else ("6 GHz", "6g")
                    if radio == 3
                    else ("Wi-Fi", "other")
                )
            elif "11ac" in mode.lower() or mode.lower() in ("11a", "11ax"):
                band, band_key = "5 GHz", "5g"
            elif any(token in mode.lower() for token in ("11b", "11g", "11n")):
                band, band_key = "2.4 GHz", "2.4g"
            elif instance is not None and instance >= 5:
                band, band_key = "5 GHz", "5g"
            else:
                band, band_key = "Wi-Fi", "other"

            psk_value = _clean(psk.get("value"))
            password_masked = psk_value == "********" or password_mask == "1"
            password = None if password_masked or not psk_value else psk_value
            password_set = bool(psk_value)
            enabled = _clean(raw.get("enable")) == "1" and _clean(security.get("enable", "1")) == "1"

            network = {
                "domain": domain,
                "instance": instance,
                "ssid": _clean(raw.get("ssid")) or "Unnamed network",
                "band": band,
                "band_key": band_key,
                "enabled": enabled,
                "broadcast": _clean(security.get("wlHide", "1")) == "1",
                "security": _security_label(beacon_type, encryption),
                "beacon_type": beacon_type,
                "auth_mode": auth_mode,
                "encryption": _encryption_label(encryption),
                "channel": _channel_label(raw.get("channel")),
                "mode": mode,
                "wifi_generation": _wifi_generation(mode),
                "password": password,
                "password_set": password_set,
                "password_masked": password_masked,
            }
            networks.append(network)
            raw_by_domain[domain] = {
                "wifi": raw,
                "security": security,
                "psk": psk,
            }

        band_order = {"2.4g": 0, "5g": 1, "6g": 2, "other": 3}
        networks.sort(
            key=lambda item: (
                band_order.get(item["band_key"], 9),
                item["instance"] if item["instance"] is not None else 99,
            )
        )

        return {
            "networks": networks,
            "raw_by_domain": raw_by_domain,
            "token": token,
            "hi_link_roll": hi_link_roll,
            "kpp_used": kpp_used,
            "password_mask": password_mask,
        }

    @staticmethod
    def _public_networks(networks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Strip secrets before network data leaves the server process.

        The dashboard only needs to know whether a password exists.  Current
        passphrases stay in the router session's private parse result.
        """
        return [
            {key: value for key, value in network.items() if key != "password"}
            for network in networks
        ]

    def get_wifi(self) -> list[dict[str, Any]]:
        page = self._request_page("/html/amp/wlanbasic/WlanBasic.asp")
        return self._public_networks(self._parse_wifi_page(page)["networks"])

    def get_wifi_password(self, domain: str) -> dict[str, Any]:
        """Return the current passphrase only when explicitly requested.

        Some firmware masks the PSK (``********``) or sets
        ``wifiPasswordMask``.  In that case the passphrase cannot be recovered
        and ``available`` is false.
        """
        domain = (domain or "").strip()
        if not domain:
            raise ValidationError("A Wi-Fi network identifier is required.")

        page = self._request_page("/html/amp/wlanbasic/WlanBasic.asp")
        parsed = self._parse_wifi_page(page)
        target = next(
            (network for network in parsed["networks"] if network["domain"] == domain),
            None,
        )
        if target is None:
            raise ValidationError(
                "That Wi-Fi network is no longer available. Refresh and try again."
            )

        available = bool(target["password"]) and not target["password_masked"]
        return {
            "domain": target["domain"],
            "ssid": target["ssid"],
            "password": target["password"] if available else None,
            "available": available,
            "masked": target["password_masked"],
            "password_set": target["password_set"],
        }

    @staticmethod
    def _validate_update(
        update: dict[str, Any],
        networks: list[dict[str, Any]],
    ) -> dict[str, str]:
        if not isinstance(update, dict):
            raise ValidationError("Invalid Wi-Fi update.")
        domain = str(update.get("domain") or "").strip()
        if not domain:
            raise ValidationError("A Wi-Fi network identifier is required.")

        target = next((network for network in networks if network["domain"] == domain), None)
        if target is None:
            raise ValidationError(
                "That Wi-Fi network is no longer available. Refresh and try again."
            )
        if target.get("auth_mode") != "PSKAuthentication":
            raise ValidationError(
                "This dashboard can only change WPA/WPA2 pre-shared-key networks. "
                "Use the router's own settings for this network."
            )

        ssid = update.get("ssid", target["ssid"])
        if not isinstance(ssid, str):
            raise ValidationError("The network name must be text.")
        ssid = ssid.strip()
        if not ssid:
            raise ValidationError("The network name cannot be empty.")
        if len(ssid) > 32:
            raise ValidationError("The network name must be 32 characters or fewer.")
        if any(ord(char) < 32 or ord(char) > 126 for char in ssid):
            raise ValidationError("The network name must use printable ASCII characters.")

        password = update.get("password", "")
        if password is None:
            password = ""
        if not isinstance(password, str):
            raise ValidationError("The Wi-Fi password must be text.")
        if password:
            if len(password) < 8 or len(password) > 63:
                raise ValidationError("The Wi-Fi password must be 8–63 characters.")
            if any(ord(char) < 32 or ord(char) > 126 for char in password):
                raise ValidationError(
                    "The Wi-Fi password must use printable ASCII characters."
                )
            if password != password.strip():
                raise ValidationError(
                    "The Wi-Fi password cannot start or end with a space."
                )

        for network in networks:
            if (
                network["domain"] != domain
                and network["band_key"] == target["band_key"]
                and network["ssid"] == ssid
            ):
                raise ValidationError(
                    f'Another {target["band"]} network already uses that name.'
                )

        return {"domain": domain, "ssid": ssid, "password": password, "target": target}

    @staticmethod
    def _build_wifi_form(
        parsed: dict[str, Any],
        target: dict[str, Any],
        ssid: str,
        password: str,
    ) -> tuple[str, dict[str, Any]]:
        raw = parsed["raw_by_domain"][target["domain"]]
        wifi = raw["wifi"]
        security = raw["security"]
        psk = raw["psk"]

        beacon_type = _clean(security.get("BeaconType"))
        if not beacon_type:
            raise RouterError(
                "This router did not expose its Wi-Fi security mode, so the "
                "settings cannot be changed safely."
            )

        data: dict[str, Any] = {
            "x.X_HW_Token": parsed["token"],
            "y.Enable": _clean(wifi.get("enable")) or "1",
            "y.SSIDAdvertisementEnabled": _clean(security.get("wlHide", "1")) or "1",
            "y.SSID": ssid,
            "y.X_HW_AssociateNum": _clean(security.get("DeviceNum")) or "32",
            "y.BeaconType": beacon_type,
        }
        if _clean(security.get("WPARekey")):
            data["y.X_HW_GroupRekey"] = _clean(security.get("WPARekey"))

        if beacon_type == "WPAand11i":
            data["y.X_HW_WPAand11iAuthenticationMode"] = (
                _clean(security.get("X_HW_WPAand11iAuthenticationMode"))
                or "PSKAuthentication"
            )
            data["y.X_HW_WPAand11iEncryptionModes"] = (
                _clean(security.get("X_HW_WPAand11iEncryptionModes"))
                or "TKIPandAESEncryption"
            )
        elif beacon_type in ("11i", "WPA2"):
            data["y.IEEE11iAuthenticationMode"] = (
                _clean(security.get("IEEE11iAuthenticationMode")) or "PSKAuthentication"
            )
            data["y.IEEE11iEncryptionModes"] = (
                _clean(security.get("IEEE11iEncryptionModes")) or "AESEncryption"
            )
        elif beacon_type == "WPA":
            data["y.WPAAuthenticationMode"] = (
                _clean(security.get("WPAAuthenticationMode")) or "PSKAuthentication"
            )
            data["y.WPAEncryptionModes"] = (
                _clean(security.get("WPAEncryptionModes")) or "TKIPEncryption"
            )
        elif beacon_type == "Basic":
            data["y.BasicAuthenticationMode"] = (
                _clean(security.get("BasicAuthenticationMode")) or "None"
            )
            data["y.BasicEncryptionModes"] = (
                _clean(security.get("BasicEncryptionModes")) or "None"
            )

        auth_mode = target.get("auth_mode", "")
        psk_auth = auth_mode == "PSKAuthentication"
        key_value = ""

        if psk_auth:
            current_psk = _clean(psk.get("value"))
            if password:
                key_value = password
            elif current_psk and current_psk != "********":
                key_value = current_psk
            else:
                raise ValidationError(
                    "The router hides this network's current password. Enter a new "
                    "password to save changes to this network."
                )

            # The router's own form always resubmits the key for PSK networks.
            data["k.PreSharedKey"] = key_value
            if parsed["kpp_used"] == "1":
                data["k.KeyPassphrase"] = key_value
        elif password:
            if beacon_type == "Basic":
                raise ValidationError(
                    "This network is open or uses WEP. Change its security mode in "
                    "the router's own settings before setting a WPA password."
                )
            raise ValidationError(
                "This network does not use a WPA pre-shared key. Change its "
                "security mode in the router's own settings first."
            )

        if psk_auth and parsed["hi_link_roll"] == "1":
            # The router's own page always populates the WifiCover object when
            # HiLinkRoll is active.  Mirror those fields as well as the y.* ones.
            encryption_mode = (
                data.get("y.X_HW_WPAand11iEncryptionModes")
                or data.get("y.IEEE11iEncryptionModes")
                or data.get("y.WPAEncryptionModes")
                or data.get("y.BasicEncryptionModes")
                or "TKIPandAESEncryption"
            )
            cover_beacon = {"WPA2": "11i"}.get(beacon_type, beacon_type)
            data.update(
                {
                    "w.SSID": ssid,
                    "w.Enable": _clean(wifi.get("enable")) or "1",
                    "w.Standard": _clean(wifi.get("mode")),
                    "w.SSIDAdvertisementEnabled": _clean(security.get("wlHide", "1"))
                    or "1",
                    "w.WMMEnable": _clean(security.get("wmmEnable", "1")) or "1",
                    "w.MaxAssociateNum": _clean(security.get("DeviceNum")) or "32",
                    "w.BasicAuthenticationMode": "None",
                    "w.BasicEncryptionModes": encryption_mode,
                    "w.WPAAuthenticationMode": "PSKAuthentication",
                    "w.WPAEncryptionModes": encryption_mode,
                    "w.IEEE11iAuthenticationMode": "PSKAuthentication",
                    "w.IEEE11iEncryptionModes": encryption_mode,
                    "w.MixAuthenticationMode": "PSKAuthentication",
                    "w.MixEncryptionModes": encryption_mode,
                    "w.BeaconType": cover_beacon,
                    "w.WEPEncryptionLevel": _clean(security.get("EncryptionLevel"))
                    or "104-bit",
                    "w.WEPKeyIndex": _clean(security.get("KeyIndex")) or "1",
                    "w.Key": key_value,
                }
            )
            if target.get("instance") is not None:
                data["w.SsidInst"] = str(target["instance"])

        url = "set.cgi?y=" + quote(target["domain"], safe=".")
        if parsed["hi_link_roll"] == "1":
            url = (
                "set.cgi?w=InternetGatewayDevice.X_HW_DEBUG.AMP.WifiCoverSetWlanBasic"
                "&y=" + quote(target["domain"], safe=".")
            )
        if psk_auth:
            url += "&k=" + quote(target["domain"] + ".PreSharedKey.1", safe=".")
        url += "&RequestFile=html/amp/wlanbasic/WlanBasic.asp"
        return url, data

    def set_wifi(self, updates: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(updates, list) or not updates:
            raise ValidationError("No Wi-Fi changes were provided.")
        if len(updates) > 4:
            raise ValidationError("Too many Wi-Fi changes in one request.")

        page = self._request_page("/html/amp/wlanbasic/WlanBasic.asp")
        parsed = self._parse_wifi_page(page)
        if not parsed["token"]:
            raise RouterError(
                "Could not read the router's security token. Refresh and try again."
            )

        validated = [
            self._validate_update(update, parsed["networks"]) for update in updates
        ]

        results: list[dict[str, Any]] = []
        warning: str | None = None
        latest_networks = parsed["networks"]

        for item in validated:
            target = item["target"]
            ssid = item["ssid"]
            password = item["password"]

            current_psk = _clean(
                parsed["raw_by_domain"][target["domain"]]["psk"].get("value")
            )
            password_changed = bool(password) and (
                current_psk == "********"
                or parsed["password_mask"] == "1"
                or password != current_psk
            )
            if ssid == target["ssid"] and not password_changed:
                results.append(
                    {
                        "domain": target["domain"],
                        "band": target["band"],
                        "ssid": target["ssid"],
                        "ok": True,
                        "changed": False,
                        "verified": True,
                        "message": "No changes to save.",
                    }
                )
                continue

            url, data = self._build_wifi_form(parsed, target, ssid, password)

            try:
                self._request_page(
                    "/html/amp/wlanbasic/" + url,
                    method="POST",
                    data=data,
                    referer=self._url("/html/amp/wlanbasic/WlanBasic.asp"),
                )
            except SessionExpiredError:
                raise
            except RouterError as exc:
                if "Could not reach" in str(exc):
                    raise RouterError(
                        "Lost contact with the router while applying the change. It "
                        "may have restarted Wi-Fi; reconnect and refresh to check."
                    ) from exc
                raise

            # The router can take a moment to persist the new values.
            verified = False
            after = parsed
            for delay in (0.45, 1.6):
                time.sleep(delay)
                after_page = self._request_page("/html/amp/wlanbasic/WlanBasic.asp")
                after = self._parse_wifi_page(after_page)
                latest_networks = after["networks"]
                after_target = next(
                    (
                        network
                        for network in after["networks"]
                        if network["domain"] == target["domain"]
                    ),
                    None,
                )
                if after_target is None:
                    continue
                if after_target["ssid"] != ssid:
                    continue
                if password_changed and not after_target["password_masked"]:
                    if after_target["password"] != password:
                        continue
                verified = True
                break

            result = {
                "domain": target["domain"],
                "band": target["band"],
                "ssid": ssid,
                "ok": True,
                "changed": True,
                "verified": verified,
                "password_changed": password_changed,
            }
            if not verified:
                warning = (
                    "The router accepted the change but did not confirm it yet. "
                    "Refresh in a moment to check the current settings."
                )
                result["message"] = warning
            else:
                result["message"] = "Wi-Fi settings updated."
                # Use the fresh page (and token) for any remaining updates.
                parsed = after
            results.append(result)

            if not verified:
                break

        return {
            "results": results,
            "wifi": self._public_networks(latest_networks),
            "warning": warning,
        }
