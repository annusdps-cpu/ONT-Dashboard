# ONT Dashboard

An independent, unofficial, local dashboard for the Huawei EchoLife HS8145C5
ONT. It signs in to the router's own web interface and presents devices, Wi-Fi,
router status, and a few carefully guarded controls in a cleaner layout.

> **Not affiliated with, endorsed by, or sponsored by Huawei.** Huawei,
> EchoLife, and HS8145C5 are trademarks of Huawei Technologies Co., Ltd. They
> are used here only to describe compatibility. See [`DISCLAIMER.md`](DISCLAIMER.md)
> and [`TRADEMARKS.md`](TRADEMARKS.md).
>
> **Use at your own risk.** Router changes can disconnect devices, interrupt
> service, or require a factory reset. Use this only on a router you own or are
> authorized to manage. Modified builds and forks are not official and are not
> supported.

## What it is

The HS8145C5 does not publish a documented API. This project talks to the same
internal pages as the router's web UI and parses the JavaScript data structures
those pages embed. It does not bypass authentication, modify firmware, or
include default passwords or exploits.

There are two ways to run it:

- **Standalone Android app** — the main way. The dashboard is bundled into a
  WebView, and a small Java bridge performs router requests directly from the
  phone. No Flask server is needed.
- **Local Python server** — the same web UI served by Flask, for desktop use or
  development. It binds to loopback by default.

The app is designed for a phone on the router's LAN. It does not phone home, use
analytics, or send data to any third party.

## Safety model

The controls are deliberately conservative:

- **Router-side blocking only.** A block writes the device's MAC address to the
  router's global MAC filter and the per-SSID Wi-Fi filter. It stays in place
  until you remove it. There is no schedule, pause, or automatic unblock.
- **Manual unblock only.** Unblocking always removes every filter row for the
  selected MAC, including 5 GHz rows, regardless of the 5 GHz display setting.
- **No whitelist mode.** Adding a device to a whitelist would block every other
  device, so the dashboard refuses to operate in whitelist mode.
- **Protected targets.** The router itself and the phone running the app cannot
  be blocked.
- **Limit checks before writes.** Both filters hold at most 8 entries. The app
  preflights the current counts and refuses a write that would exceed a limit,
  rather than leaving a partial change.
- **Read-back verification.** Every write is read back and verified. Partial
  failures are reported and are not shown as success.
- **Confirmation before enabling filters.** The first block requires an explicit
  confirmation because it may turn on MAC filtering. Normal block confirmations
  are still required when filters are already enabled.
- **Credentials stay in memory.** The router password is never written to disk
  unless you explicitly enable the encrypted biometric vault.
- **Wi-Fi passwords are not listed.** The normal network list only reports
  whether a password is set. Revealing one requires a separate action and, when
  the vault is enabled, biometrics or the phone PIN.
- **No silent Wi-Fi or restart actions.** Wi-Fi changes and router restarts
  require confirmation. The restart card shows a 90-second countdown and can
  post a notification after 60 seconds when Android permission is granted.

The full threat model and reporting process are in [`SECURITY.md`](SECURITY.md).
The privacy summary is in [`PRIVACY.md`](PRIVACY.md).

## Features

- **Four tabs:** **Devices · Wi-Fi · Router · Settings**. The Router tab is
  read-only. All editable preferences live in Settings.
- **Connected devices** with IP address, MAC address, online/offline state,
  Wi-Fi or Ethernet connection, and detected Wi-Fi mode.
- **Blocked-devices view** that keeps entries visible when a device is offline,
  shows filter coverage and the last verification time, and offers an
  idempotent **Repair** action for missing rows. Repair only adds missing
  required entries; it never unblocks a device.
- **Wi-Fi networks** with band, SSID, security mode, channel, broadcast state,
  and whether a password is set. You can change the name or password per
  network; leaving the password blank keeps the current one.
- **2.4 GHz-only default** for the HS8145C5. The firmware exposes a phantom
  5 GHz network, so the 5 GHz UI is hidden unless **Show 5 GHz features** is
  turned on in Settings → Network features. Unblocking is not affected by this
  switch.
- **Router details:** model, hardware, software, serial number, MAC address,
  PON mode/status, optical power, CPU and memory usage, current router address,
  and last refresh time.
- **Appearance:** Auto (follow the system), Dark, or Light. The choice is
  applied before first paint and mirrored to the Android system bars.
- **Optional encrypted biometric vault** on Android 9+ with a phone screen
  lock. The password is encrypted with a non-exportable AES-GCM key in the
  Android keystore. Unlocking uses biometrics or the phone PIN. The vault is
  not cryptographically auth-bound; the user must still unlock the app before
  the key is used.
- **Router address:** defaults to `http://192.168.100.1`. The app can suggest
  the detected Wi-Fi gateway, but you can type a different address. Changing it
  signs out and clears the saved vault.
- **Restart** lives in Settings → Router control, behind an explicit
  confirmation. The app shows a 90-second countdown and can notify after 60
  seconds. Android 13+ asks for `POST_NOTIFICATIONS` the first time; denying it
  does not block the in-app countdown.
- **Data & reset** is the destructive section at the bottom of Settings. It
  explains what is removed, signs out, resets the address to
  `http://192.168.100.1`, and never changes router settings, filters, or Wi-Fi.
- **Login progress** shows three compact steps after **Connect to router**
  (Contacting router, Signing in, Loading dashboard), a slow-router wait state,
  and a normal error on failure. It never displays credentials or raw router
  data.
- **Auto-refresh** every 15 seconds on Devices, 45 on Wi-Fi, and 60 on Router.
  It pauses while the tab is hidden, while Wi-Fi edits are unsaved, during a
  save, while a Wi-Fi password is shown, and when the router stops responding.
- **Responsive UI** with a phone bottom tab bar and a desktop layout.

## Install the Android app

Download the APK from the project's GitHub Releases page. If you received the
maintainer's upload folder, the APK is also in `release-assets/`. The production
package is:

```
io.github.annusdpscpu.ontdashboard
```

The demo package is:

```
io.github.annusdpscpu.ontdashboard.demo
```

The two packages can be installed side by side. The demo has no `INTERNET`
permission and never contacts a router. The production app is signed with the
project's release key; verify the certificate fingerprint published with each
release before installing.

Android asks you to allow installing unknown apps for the app you open the APK
from (Files, Termux, or a browser), then shows the normal install confirmation.

The package name uses `annusdpscpu` rather than the GitHub username
`annusdps-cpu` because Java package segments cannot contain hyphens.

### First run

1. Connect the phone to the router's Wi-Fi.
2. Open **ONT Dashboard**.
3. If the router address is different, tap **Change** next to the address and
   enter it, for example `http://192.168.100.1`.
4. Sign in with the router's administrator account, not the Wi-Fi password.
5. Optionally enable the biometric vault in Settings → Security & privacy.

## Run the Python version

Requirements: Python 3.10 or newer, Flask, and requests.

```bash
python3 -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.server
```

Open <http://127.0.0.1:5000>. The default bind address is loopback only.

To use it from a phone on the same LAN:

```bash
HOST=0.0.0.0 .venv/bin/python -m app.server
```

Then open `http://<this-device-lan-ip>:5000` from the phone. Only do this on a
network you trust. The Flask app is not hardened as a public web service.

Configuration is optional. Copy `config.example.json` to `config.json` if you
want to change defaults. There are no router credentials in the configuration;
you enter them in the dashboard.

| Key | Default | Purpose |
| --- | --- | --- |
| `router_url` | `http://192.168.100.1` | Base URL of the router web UI |
| `host` | `127.0.0.1` | Address the dashboard binds to |
| `port` | `5000` | Dashboard port |
| `request_timeout` | `12` | Router HTTP timeout in seconds |
| `session_idle_minutes` | `30` | Dashboard session idle timeout |
| `max_sessions` | `20` | Maximum concurrent router sessions |
| `cookie_secure` | `false` | Mark the dashboard cookie HTTPS-only |

Environment variables override the file: `ROUTER_URL`, `HOST`, `PORT`,
`REQUEST_TIMEOUT`, `SESSION_IDLE_MINUTES`, `MAX_SESSIONS`, `COOKIE_SECURE`,
`SECRET_KEY`, `TRUST_PROXY`, and `DEBUG`.

## Build the Android app

The Android project uses a small manual toolchain (`aapt2`, `javac`, `d8`,
`apksigner`) instead of Gradle. Install a JDK 17+, the Android 34 platform, and
the build tools, then put `android.jar` at:

```
$HOME/android-sdk/platforms/android-34/android.jar
```

The signing key is **not** in this repository. Restore your private
`ont-dashboard.jks` and export the passwords instead of writing them into a
script:

```bash
cd android-native
export ONT_KEYSTORE_PASS='your-keystore-password'
export ONT_KEY_PASS='your-key-password'
sh build.sh
```

The production APK is written to `android-native/build/ONT-Dashboard-4.0.0.apk`
and copied to `Download/ONT-Dashboard/release-assets/` when that folder is
available. The build script requires the signing key and will not create one
with a default password.

To build the demo APK:

```bash
sh build-demo.sh
```

See [`docs/BUILDING.md`](docs/BUILDING.md) for the full release checklist and
[`docs/TESTING.md`](docs/TESTING.md) for the test commands.

## Compatibility

Tested against an HS8145C5 running software `V5R020C00S200`. Other firmware may
use different field names. The router's web interface is HTTP-only on the LAN;
the app allows cleartext traffic for that reason. Do not use it over an
untrusted network.

Known limitations:

- The HS8145C5 is a 2.4 GHz-only model. Its firmware still exposes a phantom
  5 GHz SSID (`SSID-9`). Leave **Show 5 GHz features** off unless your router
  really has a 5 GHz radio.
- Wi-Fi editing supports WPA/WPA2 pre-shared-key networks. Open, WEP, and
  enterprise (RADIUS) networks should be changed in the router's own UI.
- Some firmware masks the saved Wi-Fi passphrase. The dashboard then reports
  that a password is set but cannot reveal it. Set a new passphrase instead.
- The router administrator password cannot be viewed or recovered through this
  dashboard.
- The device list comes from the router's LAN user-device table. Offline
  entries can remain until the router removes them.
- Field names are firmware-specific. If a page changes, parsing may need an
  update. The read-only probe scripts are the quickest way to inspect what is
  currently parsed.

The router locks for about 60 seconds after three failed logins. Verify the
credentials instead of retrying repeatedly.

## Project layout

```
app/
  router_client.py       Router login, parsing, Wi-Fi writes, restart
  server.py              Flask app, sessions, CSRF, API
  templates/index.html   Single-page dashboard shell
  static/style.css       Auto/Dark/Light mobile-first styles
  static/theme-init.js   Applies the saved appearance before first paint
  static/app.js          Login, tabs, devices, Wi-Fi, Router, Settings, vault
scripts/
  probe_router.py        Read-only router inspection
  probe_macfilter.py     Read-only MAC-filter inspection
android-native/          Standalone Android app (plain Java WebView)
  build.sh               Production build and signing
  build-demo.sh          Demo build (no INTERNET permission)
  app/src/main/java/     MainActivity, RouterBridge, ThemeSupport, VaultManager
  app/src/main/assets/   Generated WebView assets (not committed)
  demo-snapshot-4.0.0/   Frozen assets used by the demo APK
  tools/                 Brand, demo, mock-router, and Java checks
tests/                   Python tests and synthetic router fixtures
docs/                    Architecture, API, build, testing, legal, assets
release-assets/          Checksums, certificate, release notes (APKs on the Release page)
```

The older server-backed Kotlin wrapper under `android/` is not part of the
public release. The maintained Android app is `android-native/`.

## Tests

```bash
pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

The tests use synthetic router pages and a fake router client, so they do not
contact a real router. The Android helper checks can be run after a build; see
[`docs/TESTING.md`](docs/TESTING.md).

## Release verification

Each release publishes:

- The production APK and the demo APK.
- A `SHA256SUMS.txt` file.
- The APK signing certificate SHA-256 fingerprint.

Verify a download before installing:

```bash
sha256sum -c SHA256SUMS.txt
apksigner verify --print-certs ONT-Dashboard-4.0.0.apk
```

Do not install a build from an unofficial mirror. Only releases published from
the project's GitHub repository are supported.

## License and legal

The source is released under the MIT License. See [`LICENSE`](LICENSE).

Plain-language warnings are in [`DISCLAIMER.md`](DISCLAIMER.md), trademark notes
are in [`TRADEMARKS.md`](TRADEMARKS.md), and jurisdiction-specific context is in
[`docs/LEGAL.md`](docs/LEGAL.md). Those documents are general information, not
legal advice.

## Contributing

Contributions are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) first. In
particular, do not weaken the blocking safeguards, add credential persistence,
or include real router data, MAC addresses, SSIDs, or passwords in issues or
tests.
