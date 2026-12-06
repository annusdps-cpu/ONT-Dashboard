#!/usr/bin/env python3
"""Exercise the Java router client against a local fake router."""

import base64
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT.parent / "tests" / "fixtures"
WLAN_PAGE = (FIXTURES / "wlanbasic.asp").read_text(encoding="utf-8")
DEVICE_PAGE = (FIXTURES / "lan_devices.asp").read_text(encoding="utf-8")
SYSTEM_PAGE = (FIXTURES / "deviceinfo.asp").read_text(encoding="utf-8")
CFG_PAGE = (FIXTURES / "cfgfile.asp").read_text(encoding="utf-8")
WLAN_LIST = (FIXTURES / "wlan_list.asp").read_text(encoding="utf-8")

COOKIE = "Cookie=sid=deadbeef:Login:id=1; Path=/"
state = {
    "wlan": WLAN_PAGE,
    "ssid": "Home 2.4",
    "psk": "oldpass24",
    "restart_posts": 0,
    "wifi_posts": 0,
    "global_enabled": "0",
    "global_mode": "0",
    "global_entries": [],
    "wlan_enabled": "0",
    "wlan_mode": "0",
    "wlan_entries": [],
    "global_token": "global-token-0",
    "wlan_token": "wlan-token-0",
    "token_seq": 0,
}


def ensure_filter_keys():
    state.setdefault("global_entries", [])
    state.setdefault("wlan_entries", [])


def rotate_token(wlan):
    state["token_seq"] += 1
    if wlan:
        state["wlan_token"] = "wlan-token-%d" % state["token_seq"]
    else:
        state["global_token"] = "global-token-%d" % state["token_seq"]


def global_filter_page():
    ensure_filter_keys()
    rows = ",".join(
        'new stMacFilter("%s","%s")' % (entry["domain"], entry["mac"])
        for entry in state["global_entries"]
    )
    rows = rows + "," if rows else ""
    return (
        "<html><script>"
        "var enableFilter = '%s';"
        "var Mode = '%s';"
        "function stMacFilter(domain, MACAddress) {"
        "this.domain = domain; this.MACAddress = MACAddress;"
        "}"
        "var MacFilter = new Array(%snull);"
        "</script>"
        '<input type="hidden" name="onttoken" value="%s">'
        "</html>"
        % (
            state["global_enabled"],
            state["global_mode"],
            rows,
            state["global_token"],
        )
    )


def wlan_filter_page():
    ensure_filter_keys()
    rows = ",".join(
        'new stMacFilter("%s","%s","%s")'
        % (entry["domain"], entry["ssid"], entry["mac"])
        for entry in state["wlan_entries"]
    )
    rows = rows + "," if rows else ""
    return (
        "<html><script>"
        "var enableFilter = '%s';"
        "var Mode = '%s';"
        "function stMacFilter(domain, SSIDName, MACAddress) {"
        "this.domain = domain; this.SSIDName = SSIDName;"
        "this.MACAddress = MACAddress;"
        "}"
        "var MacFilterSrc = new Array(%snull);"
        "var MacFilter = new Array();"
        "</script>"
        '<input type="hidden" name="onttoken" value="%s">'
        "</html>"
        % (
            state["wlan_enabled"],
            state["wlan_mode"],
            rows,
            state["wlan_token"],
        )
    )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, headers=None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _cookie_ok(self):
        return "sid=deadbeef" in (self.headers.get("Cookie") or "")

    def _protected(self, body):
        if not self._cookie_ok():
            self._send(200, "<html><script>var pageName = '/';</script>Waiting...</html>")
            return False
        return True

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/asp/GetRandCount.asp":
            self._send(200, "synthetic-token")
        elif path == "/index.asp":
            self._send(200, "index")
        elif path == "/html/ssmp/deviceinfo/deviceinfo.asp":
            if self._protected(SYSTEM_PAGE):
                self._send(200, SYSTEM_PAGE)
        elif path == "/html/bbsp/common/GetLanUserDevInfo.asp":
            if self._protected(DEVICE_PAGE):
                self._send(200, DEVICE_PAGE)
        elif path == "/html/amp/wlanbasic/WlanBasic.asp":
            if self._protected(state["wlan"]):
                self._send(200, state["wlan"])
        elif path == "/html/ssmp/cfgfile/cfgfile.asp":
            if self._protected(CFG_PAGE):
                self._send(200, CFG_PAGE)
        elif path == "/html/bbsp/macfilter/macfilter.asp":
            if self._protected(global_filter_page()):
                self._send(200, global_filter_page())
        elif path == "/html/bbsp/wlanmacfilter/wlanmacfilter.asp":
            if self._protected(wlan_filter_page()):
                self._send(200, wlan_filter_page())
        elif path == "/html/amp/common/wlan_list.asp":
            if self._protected(WLAN_LIST):
                self._send(200, WLAN_LIST)
        elif path == "/__state__":
            self._send(200, json.dumps({
                "restart_posts": state["restart_posts"],
                "wifi_posts": state["wifi_posts"],
                "global_enabled": state["global_enabled"],
                "wlan_enabled": state["wlan_enabled"],
                "global_entries": state["global_entries"],
                "wlan_entries": state["wlan_entries"],
            }))
        else:
            self._send(404, "not found")

    def do_POST(self):
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8", "replace")
        form = {
            key: values[0]
            for key, values in parse_qs(body, keep_blank_values=True).items()
        }

        if parsed.path == "/login.cgi":
            password = base64.b64decode(form.get("PassWord") or "").decode("utf-8", "replace")
            if form.get("UserName") == "admin" and password == "correct":
                self._send(302, "", {"Location": "/index.asp", "Set-Cookie": COOKIE})
            else:
                self._send(200, "<script>var LoginTimes='1';var LockLeftTime='0';</script>")
            return

        if not self._protected(""):
            return

        if parsed.path == "/html/amp/wlanbasic/set.cgi":
            state["wifi_posts"] += 1
            new_ssid = form.get("y.SSID")
            if new_ssid and new_ssid != state["ssid"]:
                state["wlan"] = state["wlan"].replace(
                    '"%s"' % state["ssid"], '"%s"' % new_ssid
                )
                state["ssid"] = new_ssid
            key = form.get("k.PreSharedKey")
            if key and key not in ("********", ""):
                state["wlan"] = state["wlan"].replace(state["psk"], key)
                state["psk"] = key
            self._send(200, "ok")
            return

        if parsed.path == "/html/ssmp/cfgfile/set.cgi":
            state["restart_posts"] += 1
            self._send(200, "rebooting")
            return

        if parsed.path == "/html/bbsp/macfilter/set.cgi":
            state["global_enabled"] = "1" if form.get("x.MacFilterRight") == "1" else "0"
            state["global_mode"] = form.get("x.MacFilterPolicy", "0")
            rotate_token(False)
            self._send(200, "ok")
            return

        if parsed.path == "/html/bbsp/macfilter/add.cgi":
            ensure_filter_keys()
            state["global_entries"].append(
                {
                    "domain": "InternetGatewayDevice.X_HW_Security.MacFilter.%d"
                    % (len(state["global_entries"]) + 1),
                    "mac": form.get("x.SourceMACAddress", ""),
                }
            )
            rotate_token(False)
            self._send(200, "ok")
            return

        if parsed.path == "/html/bbsp/macfilter/del.cgi":
            domains = {
                key for key in form if key.startswith("InternetGatewayDevice.")
            }
            state["global_entries"] = [
                entry
                for entry in state["global_entries"]
                if entry["domain"] not in domains
            ]
            rotate_token(False)
            self._send(200, "ok")
            return

        if parsed.path == "/html/bbsp/wlanmacfilter/set.cgi":
            state["wlan_enabled"] = "1" if form.get("x.WlanMacFilterRight") == "1" else "0"
            state["wlan_mode"] = form.get("x.WlanMacFilterPolicy", "0")
            rotate_token(True)
            self._send(200, "ok")
            return

        if parsed.path == "/html/bbsp/wlanmacfilter/add.cgi":
            ensure_filter_keys()
            state["wlan_entries"].append(
                {
                    "domain": "InternetGatewayDevice.X_HW_Security.WLANMacFilter.%d"
                    % (len(state["wlan_entries"]) + 1),
                    "ssid": form.get("x.SSIDName", ""),
                    "mac": form.get("x.SourceMACAddress", ""),
                }
            )
            rotate_token(True)
            self._send(200, "ok")
            return

        if parsed.path == "/html/bbsp/wlanmacfilter/del.cgi":
            domains = {
                key for key in form if key.startswith("InternetGatewayDevice.")
            }
            state["wlan_entries"] = [
                entry
                for entry in state["wlan_entries"]
                if entry["domain"] not in domains
            ]
            rotate_token(True)
            self._send(200, "ok")
            return

        self._send(404, "not found")

    def do_HEAD(self):
        self._send(200, "")


class Server(ThreadingHTTPServer):
    daemon_threads = True


def main():
    server = Server(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = subprocess.run(
            [
                "java",
                "-cp",
                str(ROOT / "build" / "classes"),
                "io.github.annusdpscpu.ontdashboard.JavaHttpCheck",
                str(port),
            ],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            timeout=60,
        )
        print(result.stdout)
        if result.returncode != 0:
            print(result.stderr, file=sys.stderr)
            raise SystemExit(result.returncode)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
