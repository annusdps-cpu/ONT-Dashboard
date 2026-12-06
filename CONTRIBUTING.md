# Contributing

Thanks for helping improve ONT Dashboard. The project is deliberately small and
conservative about router writes; changes that make it easier to break a network
will not be accepted.

## Before you start

- Read [`README.md`](README.md), [`SECURITY.md`](SECURITY.md), and
  [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
- Do not include real credentials, MAC addresses, SSIDs, serial numbers, public
  IP addresses, or raw router pages in issues, tests, or commits.
- Use the demo build for UI work. Test router writes only on a router you own or
  are authorized to manage.

## Safety rules

Keep these invariants:

- Blocking is router-side and manual. Do not add schedules, pauses, automatic
  unblocks, or background blocking.
- Do not support whitelist mode.
- Never block the router or the phone running the app.
- Check both filter limits before writing, and read every write back.
- Unblocking must remove all filter rows for the MAC, including 5 GHz rows.
- Repair must only add missing required entries; it must never unblock.
- Do not expose Wi-Fi passwords in the normal list or persist them in logs.
- Keep router credentials in memory unless the user explicitly enables the
  encrypted vault.
- Do not weaken confirmations, CSRF checks, login throttling, or redaction.
- Do not add analytics, telemetry, or third-party requests.

If a change needs to break one of these rules, open an issue first and explain
why. Do not submit the change as a surprise pull request.

## Development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
```

For the Android build, see [`docs/BUILDING.md`](docs/BUILDING.md). The signing
key and passwords must never be committed.

## Code style

- Match the existing style and keep changes focused.
- Prefer small, readable functions over clever abstractions.
- Keep user-facing text plain and specific.
- Add or update tests for parser, API, safety, and write-verification changes.
- Update the README or docs when behavior changes.

## Commit messages

Use a short imperative subject, for example:

```
Fix filter preflight when one SSID is missing
```

Add a body when the reason is not obvious. Avoid committing generated build
output, APKs, local configuration, or logs.

## Pull requests

In the pull request description:

- Explain what changed and why.
- List the tests you ran.
- Note any router model or firmware you tested against.
- Call out any safety-relevant behavior change.

By contributing, you agree that your contribution is licensed under the
project's MIT License.
