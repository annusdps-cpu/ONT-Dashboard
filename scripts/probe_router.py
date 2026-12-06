#!/usr/bin/env python3
"""Read-only probe for the Huawei EchoLife HS8145C5 web interface.

This script signs in once, reads the dashboard's data sources, and prints a
summary.  It never changes router settings and never writes credentials to
disk.

Usage:
    ROUTER_PASSWORD='...' python scripts/probe_router.py --username admin

The router locks for 60 seconds after three failed logins.  If authentication
fails, stop and check the credentials instead of retrying repeatedly.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.router_client import (  # noqa: E402
    AuthError,
    HuaweiRouterClient,
    RouterConfig,
    RouterError,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=os.environ.get("ROUTER_URL", "http://192.168.100.1"),
        help="Router base URL (default: %(default)s)",
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("ROUTER_USERNAME", ""),
        help="Router administrator username",
    )
    parser.add_argument(
        "--password-env",
        default="ROUTER_PASSWORD",
        help="Environment variable holding the password (default: %(default)s)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=12.0,
        help="HTTP timeout in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON instead of a text summary",
    )
    return parser.parse_args()


def summary(system: dict, devices: list[dict], wifi: list[dict]) -> dict:
    return {
        "router": system.get("device", {}),
        "ont": system.get("ont", {}),
        "usage": system.get("usage", {}),
        "optical_power_dbm": system.get("optical_power", ""),
        "router_time": system.get("router_time", ""),
        "default_password": system.get("default_password", False),
        "devices": devices,
        "wifi": [
            {
                "band": network.get("band"),
                "ssid": network.get("ssid"),
                "enabled": network.get("enabled"),
                "broadcast": network.get("broadcast"),
                "security": network.get("security"),
                "channel": network.get("channel"),
                "password_set": network.get("password_set"),
                "password_masked": network.get("password_masked"),
            }
            for network in wifi
        ],
    }


def print_text(data: dict) -> None:
    router = data["router"]
    ont = data["ont"]
    usage = data["usage"]

    print("Router")
    print(f"  Model:    {router.get('model') or '—'}")
    print(f"  Vendor:   {router.get('vendor') or '—'}")
    print(f"  Software: {router.get('software') or '—'}")
    print(f"  Serial:   {router.get('serial') or '—'}")
    print(f"  MAC:      {router.get('mac') or '—'}")
    print(f"  PON:      {ont.get('pon_mode') or '—'} ({ont.get('status') or 'unknown'})")
    print(f"  Optical:  {data['optical_power_dbm'] or '—'} dBm")
    print(f"  CPU/Mem:  {usage.get('cpu') or '—'} / {usage.get('memory') or '—'}")
    if data["default_password"]:
        print("  Warning:  the router reports its administrator password is default")

    print()
    print(f"Devices ({len(data['devices'])})")
    for device in data["devices"]:
        state = "online" if device.get("online") else "offline"
        print(
            f"  - {device.get('name') or 'Unknown'} | {device.get('ip') or 'no IP'} | "
            f"{device.get('mac') or 'no MAC'} | {device.get('connection') or 'other'} | {state}"
        )

    print()
    print(f"Wi-Fi networks ({len(data['wifi'])})")
    for network in data["wifi"]:
        print(
            f"  - {network['band']} | {network['ssid']} | {network['security']} | "
            f"channel {network['channel']} | "
            f"broadcast {'on' if network['broadcast'] else 'off'} | "
            f"password {'set' if network['password_set'] else 'not set'}"
        )


def main() -> int:
    args = parse_args()
    username = args.username.strip() or input("Router username: ").strip()
    password = os.environ.get(args.password_env) or getpass.getpass("Router password: ")

    if not username or not password:
        print("A username and password are required.", file=sys.stderr)
        return 2

    client = HuaweiRouterClient(RouterConfig(args.url, args.timeout))
    try:
        client.login(username, password)
        system = client.get_system_info()
        devices = client.get_devices()
        wifi = client.get_wifi()
    except AuthError as exc:
        print(f"Authentication failed: {exc}", file=sys.stderr)
        print(
            "Stop here and verify the credentials. The router locks for 60 seconds "
            "after three failed attempts.",
            file=sys.stderr,
        )
        return 2
    except RouterError as exc:
        print(f"Router error: {exc}", file=sys.stderr)
        return 3
    finally:
        client.close()

    if any("password" in network for network in wifi):
        print(
            "Refusing to print results: a Wi-Fi password field was exposed.",
            file=sys.stderr,
        )
        return 4

    data = summary(system, devices, wifi)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print_text(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
