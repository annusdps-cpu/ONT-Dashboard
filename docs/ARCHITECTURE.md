# Architecture

ONT Dashboard is a single-page web UI with two possible hosts:

1. **Android app** — a plain Java `WebView` that loads bundled assets and talks
   to the router through a `@JavascriptInterface` bridge.
2. **Python server** — Flask serves the same assets and talks to the router
   through `app/router_client.py`.

The browser UI does not know which host it is running in. `app.js` detects the
native bridge and uses it when present; otherwise it uses the Flask JSON API.

## Android path

```
MainActivity
  └── WebView (file:///android_asset/index.html)
        └── app.js
              └── window.NativeRouter
                    └── RouterBridge.java
                          ├── RouterClient.java  (HTTP + parsing)
                          ├── VaultManager.java  (optional encrypted password)
                          ├── ThemeSupport.java  (system bars + theme)
                          └── RestartNotifier.java (alarm + notification)
```

- `MainActivity` creates the WebView, enables JavaScript and DOM storage, blocks
  file access from file URLs, blocks screenshots, and registers the bridge.
- `RouterBridge` exposes a small JSON-in/JSON-out API to JavaScript. It owns the
  in-memory router session and the native-only features: vault, notifications,
  router address, and reset.
- `RouterClient` logs in to the router's web interface, parses the embedded
  JavaScript data structures, performs Wi-Fi writes, and reads the MAC-filter
  pages back for verification.
- `VaultManager` uses an Android keystore AES-GCM key. The key is non-exportable.
  The vault is opt-in and is cleared when the router address changes or app data
  is cleared.
- `RestartNotifier` schedules one alarm and posts one notification after the
  restart window. The in-app countdown works even if notification permission is
  denied.

The app has `INTERNET` for LAN access to the router. It does not call any other
host. The demo build deliberately omits `INTERNET` and uses `DemoBridge` instead
of `RouterBridge`.

## Python path

```
Flask (app/server.py)
  ├── session cookie (signed, HTTP-only)
  ├── in-memory router sessions (requests.Session)
  ├── CSRF header on mutating requests
  └── HuaweiRouterClient (app/router_client.py)
```

- The browser gets a random dashboard session ID in a signed cookie. The router
  `requests.Session` stays in the Flask process.
- Login attempts are throttled per client address.
- Mutating API calls require `X-CSRF-Token`.
- Responses set a strict Content-Security-Policy, `X-Frame-Options: DENY`, and
  `Cache-Control: no-store`.

## Data flow

1. The user signs in with the router's administrator credentials.
2. The host logs in to the router's web interface and keeps the router session.
3. The UI requests devices, Wi-Fi, system status, and filter state.
4. The host parses the router pages and returns normalized JSON.
5. A confirmed action sends the same form fields the router's own web UI uses.
6. The host reads the relevant page back and reports whether the change is
   actually present.

## Safety boundaries

- The router is the source of truth. The app does not keep a separate block list
  that can drift from the router.
- A block is not reported as successful until the filter pages contain the
  expected rows.
- The router and the phone running the app are refused as block targets.
- Whitelist mode is refused.
- Filter limits are checked before writing.
- Unblock removes every row for the MAC. Repair only adds missing rows.
- Credentials are never included in diagnostics or logs.
- Wi-Fi passphrases are returned only by the explicit reveal endpoint/action and
  are not stored in the normal network list.

## Why the router pages are parsed

The HS8145C5 does not expose a documented API. Its web UI embeds JavaScript
objects and form values in HTML. The client extracts those structures rather than
scraping visible text. Firmware changes can break the parsers; the probe scripts
in `scripts/` are the quickest way to inspect the current page shapes.
