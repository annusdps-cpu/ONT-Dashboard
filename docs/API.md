# HTTP API (Python server)

The Android app does not use this HTTP API. It calls a native bridge with the
same operations. This document describes the Flask server in `app/server.py`.

All responses use an envelope:

```json
{"ok": true, "data": {}}
```

or

```json
{"ok": false, "error": "Human-readable message", "code": "machine_code"}
```

Mutating requests need the `X-CSRF-Token` header returned by `GET /api/session`
or by a successful login.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/session` | Current dashboard session and CSRF token |
| `POST` | `/api/login` | Sign in to the router |
| `POST` | `/api/logout` | Clear the dashboard session |
| `GET` | `/api/overview` | System, devices, Wi-Fi, counts, session |
| `GET` | `/api/devices` | Connected-device list |
| `GET` | `/api/wifi` | Wi-Fi networks (no passwords) |
| `POST` | `/api/wifi/reveal` | Show one network's current password, if exposed |
| `POST` | `/api/wifi` | Update one or more Wi-Fi networks |
| `GET` | `/api/system` | Router identity and status |
| `GET` | `/api/mac-filters` | Global and per-SSID MAC-filter state |
| `POST` | `/api/block` | Block one MAC address (requires confirmation) |
| `POST` | `/api/unblock` | Unblock one MAC address (requires confirmation) |
| `GET` | `/api/network/suggest-router-url` | Suggest the detected Wi-Fi gateway |
| `POST` | `/api/router-url` | Change the router address and sign out |
| `POST` | `/api/restart` | Save configuration and reboot the router |
| `GET` | `/healthz` | Version and health check |

The router-address suggestion works before sign-in. Changing the address also
requires the CSRF token and signs out the current session.

## Wi-Fi update

```json
{
  "updates": [
    {
      "domain": "InternetGatewayDevice.LANDevice.1.WLANConfiguration.1",
      "ssid": "My Network",
      "password": "new-password"
    }
  ]
}
```

Use the `domain` values returned by `GET /api/wifi`. An empty password keeps the
existing one. The server applies the router's own save form and reads the
settings back to verify the change.

## Wi-Fi reveal

```json
{"domain": "InternetGatewayDevice.LANDevice.1.WLANConfiguration.1"}
```

The response contains `available`, `masked`, and `password` (or `null` when the
router does not expose it). The normal Wi-Fi list never includes the password.

## Restart

```json
{"confirm": true}
```

A successful restart returns `accepted: true` and a short message, then clears
the dashboard session. The HTTP connection may drop while the router reboots;
that does not necessarily mean the restart failed.

## Blocking and unblocking

The server exposes the same guarded operations as the Android bridge. Both
requests require the CSRF header and an explicit confirmation body.

Block:

```json
{
  "mac": "AA:BB:CC:DD:EE:FF",
  "confirm": true,
  "confirm_filters": false,
  "include_5ghz": false
}
```

`confirm_filters` is required only when the block would enable filtering for the
first time. `include_5ghz` is false for the HS8145C5's default 2.4 GHz mode.

Unblock:

```json
{
  "mac": "AA:BB:CC:DD:EE:FF",
  "confirm": true
}
```

Unblock removes every filter row for the MAC, including 5 GHz rows. The server
refuses the router itself and the requesting client as block targets, refuses
whitelist mode, preflights the 8-entry limits, and reads every write back before
reporting success. The Android bridge enforces the same rules.

A block response includes whether the global and Wi-Fi filters were written,
whether verification succeeded, and any partial-failure detail. Do not treat a
dropped HTTP connection as success or failure; refresh the filter state.
