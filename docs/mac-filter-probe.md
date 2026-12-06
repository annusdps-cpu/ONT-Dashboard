# HS8145C5 MAC filter probe

Date: 2026-12-04

## Method

One authenticated, read-only session with the router administrator account.
Only these GET requests were made:

- `/html/bbsp/macfilter/macfilter.asp`
- `/html/bbsp/wlanmacfilter/wlanmacfilter.asp`
- `/html/amp/common/wlan_list.asp`

No `add.cgi`, `del.cgi`, `set.cgi`, reboot, or other write endpoint was
called. The router configuration was not changed.

Probe script: `scripts/probe_macfilter.py`. Raw pages and `summary.json` were
kept outside the repository with owner-only permissions; they contain no
router password.

## Observed state (test unit)

The test unit reported both filters present, disabled, in blacklist mode, with
no entries. This is an example, not a requirement.

| Filter | Present | Enabled | Mode | Entries | Per-entry alias |
| --- | --- | --- | --- | --- | --- |
| Global MAC filter | Yes | No | Blacklist | 0 | No (2-argument row) |
| Per-SSID WLAN MAC filter | Yes | No | Blacklist | 0 | No (row is domain, SSID, MAC) |

Active WLANs reported by `wlan_list.asp`:

- `SSID-1` — 2.4 GHz
- `SSID-9` — 5 GHz

`wlanmacfilter.asp` uses the same `enableFilter` and `Mode` state for all
SSIDs. Entries are stored per SSID.

## Write surface discovered

> The probe above was read-only. The dashboard now uses these endpoints when
> the operator explicitly confirms a block or unblock. The write flow is
> documented at the end of this file.

### Global MAC filter

- Enable/mode:
  `POST /html/bbsp/macfilter/set.cgi?x=InternetGatewayDevice.X_HW_Security&RequestFile=html/bbsp/macfilter/macfilter.asp`
  - `x.MacFilterRight` — `1` enabled, `0` disabled
  - `x.MacFilterPolicy` — `0` blacklist, `1` whitelist
  - `x.X_HW_Token`
- Add:
  `POST /html/bbsp/macfilter/add.cgi?x=InternetGatewayDevice.X_HW_Security.MacFilter&RequestFile=html/bbsp/macfilter/macfilter.asp`
  - `x.SourceMACAddress`
  - `x.X_HW_Token`
- Delete:
  `POST /html/bbsp/macfilter/del.cgi?x=InternetGatewayDevice.X_HW_Security.MacFilter&RequestFile=html/bbsp/macfilter/macfilter.asp`
  - entry domain as the field name, empty value
  - `x.X_HW_Token`

There is no alias field on the add form, matching the 2-argument row
constructor.

### Per-SSID WLAN MAC filter

- Enable/mode:
  `POST /html/bbsp/wlanmacfilter/set.cgi?x=InternetGatewayDevice.X_HW_Security&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp`
  - `x.WlanMacFilterRight` — `1` enabled, `0` disabled
  - `x.WlanMacFilterPolicy` — `0` blacklist, `1` whitelist
  - `x.X_HW_Token`
- Add:
  `POST /html/bbsp/wlanmacfilter/add.cgi?x=InternetGatewayDevice.X_HW_Security.WLANMacFilter&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp`
  - `x.SourceMACAddress`
  - `x.SSIDName` — `SSID-1` or `SSID-9`
  - `x.Enable` — the page sends `1`; this is an entry flag, not the filter state
  - `x.X_HW_Token`
- Delete:
  `POST /html/bbsp/wlanmacfilter/del.cgi?x=InternetGatewayDevice.X_HW_Security.WLANMacFilter&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp`
  - entry domain as the field name, empty value
  - `x.X_HW_Token`

The page's own add handler always sends `x.Enable=1`. The app must follow the
page, not the older generic Huawei client convention that sends the current
filter state.

### Limits

- Global filter: maximum 8 entries.
- WLAN filter: maximum 8 entries per SSID.
- With two active SSIDs, adding each blocked MAC to both filters therefore
  caps the practical blocked-device list at 8.

## Safety implications for the app

1. **Never write while either filter is in whitelist mode.** In whitelist
   mode, adding a MAC has the opposite effect: it would allow that MAC and
   block everyone else.
2. **Never block the router's LAN MAC or the phone's own MAC/IP.**
3. **Filter enabling is a separate write.** Adding an entry while the filter
   is disabled is inert. The first block needs an explicit confirmation that
   turns on the blacklist filter(s).
4. **Use both filters for double blocking.** The global filter covers the
   device on every path; the per-SSID filter covers Wi-Fi per SSID. This
   matches the known Huawei ONT behavior.
5. **Verify every write by re-reading.** The router may accept a POST but not
   persist the entry, especially at the 8-entry limit.
6. **Handle partial success.** If the global entry succeeds but a WLAN entry
   fails, report exactly what is active and offer retry or unblock. Do not
   claim a device is blocked until both the entry and the filter state are
   confirmed.
7. **Manual unblock only.** Remove the MAC from both filters. Do not add
   automatic unblock or pause behavior.
8. **Do not switch filter mode.** The current mode is blacklist; preserve it.
9. **Local labels are needed.** The router stores no alias for global filter
   entries and no alias at all for WLAN entries. Show the hostname from the
   device list, or a locally stored alias, instead of relying on the filter.

## Implemented app behavior

- Read both filters and the WLAN list, plus the normal device list.
- Mark a device blocked only when its MAC is in the global filter and in the
  WLAN filter for every active SSID, both filters are enabled, and both are in
  blacklist mode. Partial entries are shown as **Partial**, not **Blocked**.
- Show a **Blocked devices** list sourced from both filter pages, including
  entries for devices that are currently offline.
- Block flow:
  1. Refuse router/phone targets.
  2. Refuse whitelist mode.
  3. If a filter is disabled, require an explicit confirmation checkbox to
     enable both filters in blacklist mode.
  4. Add the MAC to the global filter and to every active SSID.
  5. Re-read both filters and verify. Do not report success on a partial write.
- Unblock flow: remove every global and WLAN row for that MAC, then re-read
  and verify. Leave the filters enabled.
- If the 8-entry limit is reached, stop before writing and explain the limit.
- Surface a warning if either filter is disabled, in whitelist mode, or missing.

## Decisions made

1. Enable both filters automatically on the first block after an explicit
   confirmation.
2. Add each blocked MAC to every active SSID, using both filters.
3. Leave the filters enabled with zero entries after the last unblock.
4. Keep filter management implicit behind the block/unblock flow; there is no
   separate on/off control in the dashboard.
5. Store optional local labels on the phone/browser only. They never change
   the router and are not sent to it.

## Administrator password

If the router still uses its default administrator password, change it in the
router's own web interface. The dashboard never changes the administrator
password and never recovers it.
