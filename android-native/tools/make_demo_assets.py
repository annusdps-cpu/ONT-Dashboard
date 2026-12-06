#!/usr/bin/env python3
"""Build the DEMO variant of the bundled dashboard HTML.

The real Android build rewrites the Flask template with sed. This script does
the same substitutions plus clearly visible demo-only labels. It is intentionally
strict: if the shared template changes, the demo build fails instead of silently
shipping without a DEMO marker.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def replace_once(text: str, old: str, new: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected exactly one occurrence, found {count}: {old[:80]!r}")
    return text.replace(old, new, 1)


def replace_all(text: str, old: str, new: str, expected: int) -> str:
    count = text.count(old)
    if count != expected:
        raise SystemExit(
            f"expected exactly {expected} occurrences, found {count}: {old[:80]!r}"
        )
    return text.replace(old, new)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("template", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--router-url", required=True)
    args = parser.parse_args()

    text = args.template.read_text(encoding="utf-8")

    text = text.replace("/static/", "./")
    text = text.replace("{{ router_url }}", args.router_url)
    text = text.replace("{{ app_version }}", args.version)

    if "{{" in text or "}}" in text:
        raise SystemExit("unresolved template placeholder remains")

    text = replace_once(
        text,
        "<title>ONT Dashboard</title>",
        "<title>DEMO · ONT Dashboard</title>",
    )
    text = replace_once(
        text,
        '<meta name="description" content="An unofficial, private local dashboard for the Huawei EchoLife HS8145C5 ONT.">',
        '<meta name="description" content="DEMO build: a simulated dashboard for the Huawei EchoLife HS8145C5 ONT. No router is contacted.">',
    )
    text = replace_once(
        text,
        '<meta name="ont-demo" content="false">',
        '<meta name="ont-demo" content="true">',
    )
    text = replace_once(
        text,
        f'<link rel="stylesheet" href="./style.css?v={args.version}">',
        f'<link rel="stylesheet" href="./style.css?v={args.version}">\n'
        '  <link rel="stylesheet" href="./demo.css">',
    )

    text = replace_all(
        text,
        '<p class="eyebrow">ONT Dashboard</p>',
        '<p class="eyebrow">ONT Dashboard <span class="demo-tag">DEMO</span></p>',
        2,
    )

    text = replace_once(
        text,
        '<main id="loginView" class="login-view" hidden>\n'
        '    <div class="login-panel">',
        '<main id="loginView" class="login-view" hidden>\n'
        '    <div class="login-panel">\n'
        '      <div class="demo-ribbon" role="note">\n'
        '        <strong>DEMO</strong>\n'
        '        <span>Simulated dashboard — no router is contacted and nothing here is real.</span>\n'
        '      </div>',
    )

    text = replace_once(
        text,
        '<p class="lede">See who is online and manage your Wi-Fi from a private dashboard that runs on your own device.</p>',
        '<p class="lede">A fully interactive preview of the private dashboard. All devices, IP addresses and Wi-Fi details are simulated on this phone.</p>',
    )
    text = replace_once(
        text,
        '<span>Credentials stay in memory, never on disk</span>',
        '<span>No router connection — safe to explore</span>',
    )

    text = replace_once(
        text,
        '<p class="eyebrow">Router access</p>',
        '<p class="eyebrow">Router access <span class="demo-tag">DEMO</span></p>',
    )
    text = replace_once(
        text,
        '<p class="muted">Use the administrator account for your router.</p>',
        '<p class="muted">Demo mode: use <span class="mono">demo</span> / '
        '<span class="mono">demo</span>. Any non-empty credentials work.</p>',
    )
    text = replace_once(
        text,
        '        <div id="loginNotice" class="alert alert-info" role="status" hidden>',
        '        <div class="alert alert-warning demo-alert" role="note">\n'
        '          <svg class="icon" aria-hidden="true"><use href="#icon-alert"></use></svg>\n'
        '          <p><strong>DEMO MODE.</strong> This build has no Internet permission and '
        'never contacts a router. Sign in with any credentials to explore 20 fictional devices, '
        'simulated device blocking, Wi-Fi settings and router pages.</p>\n'
        '        </div>\n\n'
        '        <div id="loginNotice" class="alert alert-info" role="status" hidden>',
    )

    text = replace_once(
        text,
        'placeholder="Router username" required>',
        'placeholder="Router username" value="demo" required>',
    )
    text = replace_once(
        text,
        'placeholder="Router password" required>',
        'placeholder="Router password" value="demo" required>',
    )
    text = replace_once(
        text,
        '<span class="btn-label">Connect to router</span>',
        '<span class="btn-label">Enter demo dashboard</span>',
    )
    text = replace_once(
        text,
        "<p>Your password is sent directly to the router and held only in memory for this session. It is never saved unless you set up the encrypted biometric vault.</p>",
        "<p>DEMO — any username and password work. Values stay on this phone and are discarded when the demo closes.</p>",
    )
    text = replace_once(
        text,
        '<p class="login-lock-note">Three failed attempts lock the router for 60 seconds.</p>',
        '<p class="login-lock-note">DEMO build: no login is sent and no router setting can be changed.</p>',
    )

    text = replace_once(
        text,
        '<span class="eyebrow">Router <span id="headerModel">HS8145C5</span></span>',
        '<span class="eyebrow">Router <span id="headerModel">HS8145C5</span> '
        '<span class="demo-tag">DEMO</span></span>',
    )

    text = replace_once(
        text,
        '<main class="app-main">',
        '<main class="app-main">\n'
        '      <div class="demo-app-banner" role="note">\n'
        '        DEMO MODE · 20 fictional devices, simulated device blocking, Wi-Fi settings '
        'and a simulated router. Nothing on this screen is real.\n'
        '      </div>',
    )

    text = replace_once(
        text,
        '<p>Changing a network name or password disconnects devices using that network. Reconnect them with the new details.</p>',
        '<p>Changing a network name or password disconnects devices using that network. Reconnect them with the new details. <strong>DEMO:</strong> this only changes simulated data on this phone.</p>',
    )

    text = replace_once(
        text,
        '<p class="muted">Restart the router if it stops responding. This saves its current configuration, disconnects everyone for about 1–2 minutes, and signs you out.</p>',
        '<p class="muted">Restart the router if it stops responding. This saves its current configuration, disconnects everyone for about 1–2 minutes, and signs you out.</p>\n'
        '            <p class="demo-inline-note">Restart is simulated. Your router will not reboot.</p>',
    )

    text = replace_once(
        text,
        '<p class="setting-status muted">Turn the toggle on while signed in to save the router password in an encrypted vault. It is never written to the dashboard logs. After 30 seconds in the background, protected actions ask you to unlock again.</p>',
        '<p class="setting-status muted">DEMO: biometric unlock is shown for layout preview only and is unavailable in this build. No password is stored.</p>',
    )
    text = replace_once(
        text,
        '<p class="muted">Clear this app\'s saved data and sign out. This does not change router settings, MAC filters, or Wi-Fi.</p>',
        '<p class="muted">Reset the simulated devices, filters, and Wi-Fi changes in this demo, then sign out. This does not touch a real router.</p>',
    )
    text = replace_once(
        text,
        '<li>Saved router address (resets to <span class="mono">http://192.168.100.1</span>)</li>',
        '<li>Simulated devices, filters, Wi-Fi changes, and the demo sign-in</li>',
    )
    text = replace_once(
        text,
        '<li>The encrypted biometric vault and saved router password</li>',
        '<li>No encrypted vault is used in the demo; biometric unlock is unavailable</li>',
    )

    text = replace_once(
        text,
        f'<span>Local dashboard <span class="footer-version">v{args.version}</span></span>',
        '<span>Local dashboard <span class="demo-tag">DEMO</span> '
        f'<span class="footer-version">v{args.version}</span></span>',
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(f"wrote {args.output} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
