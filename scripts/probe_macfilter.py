#!/usr/bin/env python3
"""Read-only probe for the Huawei HS8145C5 MAC filter pages.

This script:
  * signs in exactly once (the router locks after 3 failed logins),
  * fetches only the global MAC filter, WLAN MAC filter and WLAN list pages,
  * parses the filter state and entries,
  * saves the raw pages plus a small JSON summary for review.

It never posts to add.cgi / del.cgi / set.cgi and never changes a setting.
The password is prompted for locally and is not written to disk.

Usage:
    .venv/bin/python scripts/probe_macfilter.py --username root

The router username is normally ``root``.  If your account is the ISP
administrator account, pass its name instead.  Do not run this repeatedly
with guessed passwords.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.router_client import (  # noqa: E402
    AuthError,
    HuaweiRouterClient,
    RouterConfig,
    RouterError,
    SessionExpiredError,
)

PAGES = {
    "macfilter": "/html/bbsp/macfilter/macfilter.asp",
    "wlanmacfilter": "/html/bbsp/wlanmacfilter/wlanmacfilter.asp",
    "wlan_list": "/html/amp/common/wlan_list.asp",
}

RE_ENABLED = re.compile(r"var\s+enableFilter\s*=\s*'(\d)'")
RE_MODE = re.compile(r"var\s+Mode\s*=\s*'(\d)'")
RE_MAC_ENTRY = re.compile(r"stMacFilter\(([^)]*)\)")
RE_MAC_CTOR = re.compile(r"function\s+stMacFilter\(([^)]*)\)")
RE_WLAN_INFO = re.compile(r"new\s+stWlanInfo\(([^)]*)\)")
RE_WLAN_CFG = re.compile(r"WLANConfiguration\.(\d+)$")
RE_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def js_args(raw: str) -> list[str]:
    """Split JS constructor arguments, honouring \\xHH escapes."""
    parts = raw.split(",")
    out: list[str] = []
    for part in parts:
        value = part.strip().strip('"').strip("'")
        value = re.sub(
            r"\\x([0-9a-fA-F]{2})",
            lambda m: chr(int(m.group(1), 16)),
            value,
        )
        out.append(value)
    return out


def valid_mac(value: str) -> bool:
    normalized = re.sub(r"[:.-]", "", value.strip().lower())
    return len(normalized) == 12 and all(c in "0123456789abcdef" for c in normalized)


def normalized_mac(value: str) -> str:
    return re.sub(r"[:.-]", "", value.strip().lower())


def parse_filter(body: str, *, per_ssid: bool) -> dict[str, Any]:
    """Parse the global or per-SSID MAC filter page."""
    if not (RE_ENABLED.search(body) or RE_MODE.search(body) or RE_MAC_ENTRY.search(body)):
        return {"found": False, "reason": "MAC filter markers not found"}

    enabled_match = RE_ENABLED.search(body)
    mode_match = RE_MODE.search(body)
    entries: list[dict[str, str]] = []
    for match in RE_MAC_ENTRY.finditer(body):
        args = js_args(match.group(1))
        if per_ssid:
            if len(args) < 3 or not valid_mac(args[2]):
                continue
            entries.append(
                {
                    "domain": args[0],
                    "ssid": args[1],
                    "mac": args[2].lower(),
                }
            )
        else:
            if len(args) < 2 or not valid_mac(args[1]):
                continue
            entry = {"domain": args[0], "mac": args[1].lower()}
            if len(args) > 2 and args[2]:
                entry["alias"] = args[2]
            entries.append(entry)

    ctor = RE_MAC_CTOR.search(body)
    alias_supported = bool(ctor and len(js_args(ctor.group(1))) >= 3)
    return {
        "found": True,
        "enabled": bool(enabled_match and enabled_match.group(1) == "1"),
        "mode": "whitelist" if (mode_match and mode_match.group(1) == "1") else "blacklist",
        "alias_supported": alias_supported,
        "entries": entries,
    }


def parse_ssids(body: str) -> list[str]:
    ssids: list[str] = []
    for match in RE_WLAN_INFO.finditer(body):
        args = js_args(match.group(1))
        if len(args) < 4 or not args[1] or args[3] != "1":
            continue
        found = RE_WLAN_CFG.search(args[0])
        if found:
            ssids.append("SSID-" + found.group(1))
    return ssids


def page_title(body: str) -> str:
    match = RE_TITLE.search(body)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def looks_like_login(body: str) -> bool:
    return (
        "GetRandCnt" in body
        or "txt_Password" in body
        or ("Waiting..." in body and "pageName" in body)
    )


def self_test() -> int:
    global_page = r"""
    var enableFilter = '1';
    var Mode = '0';
    function stMacFilter(domain,MACAddress)
    { this.domain = domain; this.MACAddress = MACAddress; }
    var MacFilter = new Array(
      stMacFilter("InternetGatewayDevice.X_HW_Security.MacFilter.1","aa\x3abb\x3acc\x3add\x3aee\x3aff"),
      stMacFilter("InternetGatewayDevice.X_HW_Security.MacFilter.2","b4\x3aee\x3a12\x3a34\x3a56\x3a78","Smart TV"),
      stMacFilter("InternetGatewayDevice.X_HW_Security.MacFilter.3","","discarded"),null);
    """
    wlan_page = r"""
    var enableFilter = '1';
    var Mode = '0';
    function stMacFilter(domain,SSIDName,MACAddress)
    { this.domain = domain; this.SSIDName = SSIDName; this.MACAddress = MACAddress; }
    var MacFilterSrc = new Array(
      new stMacFilter("InternetGatewayDevice.X_HW_Security.WLANMacFilter.1","SSID\x2d1","02\x3a00\x3a00\x3a00\x3a00\x3a01"),
      new stMacFilter("InternetGatewayDevice.X_HW_Security.WLANMacFilter.2","SSID\x2d5","ce\x3a29\x3adb\x3a42\x3aaf\x3aea"),null);
    """
    wlan_list = r"""
    var WlanInfo = new Array(
      new stWlanInfo("InternetGatewayDevice\x2eLANDevice\x2e1\x2eWLANConfiguration\x2e1","ath0","Annu","1","1","2\x2e4GHz"),
      new stWlanInfo("InternetGatewayDevice\x2eLANDevice\x2e1\x2eWLANConfiguration\x2e5","ath4","Annu 5G","1","1","5GHz"),null);
    """
    parsed_global = parse_filter(global_page, per_ssid=False)
    parsed_wlan = parse_filter(wlan_page, per_ssid=True)
    ssids = parse_ssids(wlan_list)
    assert parsed_global["enabled"] is True
    assert parsed_global["mode"] == "blacklist"
    assert len(parsed_global["entries"]) == 2
    assert parsed_global["entries"][1]["alias"] == "Smart TV"
    assert parsed_wlan["enabled"] is True
    assert len(parsed_wlan["entries"]) == 2
    assert parsed_wlan["entries"][1]["ssid"] == "SSID-5"
    assert ssids == ["SSID-1", "SSID-5"]
    print("self-test: ok")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=os.environ.get("ROUTER_URL", "http://192.168.100.1"),
        help="Router base URL (default: %(default)s)",
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("ROUTER_USERNAME", "root"),
        help="Router administrator username (default: %(default)s)",
    )
    parser.add_argument(
        "--password-env",
        default="ROUTER_PASSWORD",
        help="Environment variable holding the password (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        default=os.path.join(tempfile.gettempdir(), "macfilter-probe"),
        help="Directory for raw pages and summary (default: %(default)s)",
    )
    parser.add_argument("--self-test", action="store_true", help="Run off-line parser tests and exit")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.self_test:
        return self_test()

    username = (args.username or "").strip()
    if not username:
        username = input("Router username: ").strip()
    password = os.environ.get(args.password_env) or getpass.getpass("Router password: ")
    if not username or not password:
        print("A username and password are required.", file=sys.stderr)
        return 2

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    os.chmod(output, 0o700)

    client = HuaweiRouterClient(RouterConfig(args.url))
    summary: dict[str, Any] = {
        "router_url": args.url,
        "read_only": True,
        "pages": {},
        "mac_filter": None,
        "wlan_mac_filter": None,
        "ssids": None,
    }
    try:
        # Exactly one login attempt.  Do not loop or retry on failure.
        client.login(username, password)
        print(f"Signed in as {username!r} (one attempt). Reading pages…")

        bodies: dict[str, str] = {}
        for name, path in PAGES.items():
            try:
                body = client._request_page(path)
            except SessionExpiredError as exc:
                summary["pages"][name] = {"path": path, "error": str(exc)}
                print(f"  {name:14s} {path} -> session expired / login page")
                continue
            except RouterError as exc:
                summary["pages"][name] = {"path": path, "error": str(exc)}
                print(f"  {name:14s} {path} -> {exc}")
                continue
            bodies[name] = body
            raw_path = output / f"{name}.html"
            raw_path.write_text(body, encoding="utf-8")
            os.chmod(raw_path, 0o600)
            summary["pages"][name] = {
                "path": path,
                "bytes": len(body),
                "title": page_title(body),
                "login_page": looks_like_login(body),
                "raw_file": str(raw_path),
            }
            print(
                f"  {name:14s} {path} -> {len(body)} bytes"
                f"{' [LOGIN PAGE]' if looks_like_login(body) else ''}"
            )

        if "macfilter" in bodies:
            summary["mac_filter"] = parse_filter(bodies["macfilter"], per_ssid=False)
        if "wlanmacfilter" in bodies:
            summary["wlan_mac_filter"] = parse_filter(bodies["wlanmacfilter"], per_ssid=True)
        if "wlan_list" in bodies:
            summary["ssids"] = parse_ssids(bodies["wlan_list"])

        summary_path = output / "summary.json"
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        os.chmod(summary_path, 0o600)

        print()
        print(f"Summary written to {summary_path}")
        print(json.dumps(
            {
                "mac_filter": summary["mac_filter"],
                "wlan_mac_filter": summary["wlan_mac_filter"],
                "ssids": summary["ssids"],
            },
            indent=2,
        ))
        print()
        print("No write endpoints were called. The router configuration is unchanged.")
        return 0
    except AuthError as exc:
        print(f"Authentication failed: {exc}", file=sys.stderr)
        print(
            "Stop here and verify the credentials. The router locks for 60 seconds "
            "after three failed attempts. This probe made no retry.",
            file=sys.stderr,
        )
        return 2
    except RouterError as exc:
        print(f"Router error: {exc}", file=sys.stderr)
        return 3
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
