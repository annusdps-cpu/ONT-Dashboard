"""Flask server for the local Huawei ONT dashboard.

Design notes
------------
* Router credentials are accepted by ``POST /api/login`` and used once to
  create a router-side session.  The password is never stored.
* The router ``requests.Session`` lives in this process, keyed by an opaque
  token in Flask's signed session cookie.  Restarting the app logs everyone
  out.
* The app binds to 127.0.0.1 by default.  It is a local dashboard, not a
  replacement for the router's own remote-access controls.
"""

from __future__ import annotations

import atexit
import hmac
import json
import os
import secrets
import struct
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from flask import (
    Flask,
    after_this_request,
    jsonify,
    render_template,
    request,
    session,
)

from .router_client import (
    AuthError,
    FilterConfirmationRequired,
    HuaweiRouterClient,
    RouterConfig,
    RouterError,
    SessionExpiredError,
    ValidationError,
)

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
EXAMPLE_PATH = BASE_DIR / "config.example.json"
APP_VERSION = "4.0.0"
DEFAULT_ROUTER_URL = "http://192.168.100.1"

DEFAULT_CONFIG: dict[str, Any] = {
    "router_url": DEFAULT_ROUTER_URL,
    "host": "127.0.0.1",
    "port": 5000,
    "request_timeout": 12,
    "session_idle_minutes": 30,
    "max_sessions": 20,
    "cookie_secure": False,
}


def _as_bool(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def normalize_router_url(value: Any) -> str:
    """Validate and normalize the base URL of the router web interface."""
    text = str(value if value is not None else "").strip()
    if not text:
        raise ValueError("Enter the router address.")
    if len(text) > 255:
        raise ValueError("The router address is too long.")
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            "Use an http:// or https:// address, for example "
            "http://192.168.100.1"
        )
    if parsed.username or parsed.password:
        raise ValueError("Do not include a username or password in the address.")
    if parsed.query or parsed.fragment:
        raise ValueError("The router address cannot include a query or fragment.")
    return text.rstrip("/")


def detect_default_gateway() -> str:
    """Best-effort default gateway lookup for the browser version.

    The Android app uses ConnectivityManager instead.  On Linux/Android the
    procfs route table is a dependency-free source for the IPv4 gateway.
    """
    try:
        with open("/proc/net/route", "r", encoding="utf-8") as route_file:
            next(route_file, None)
            for line in route_file:
                fields = line.split()
                if len(fields) < 4:
                    continue
                destination, gateway, flags = fields[1], fields[2], fields[3]
                if destination != "00000000":
                    continue
                try:
                    if not int(flags, 16) & 0x2:
                        continue
                    address = ".".join(
                        str(part)
                        for part in struct.pack("<L", int(gateway, 16))
                    )
                except (ValueError, struct.error):
                    continue
                if address not in ("0.0.0.0", "127.0.0.1"):
                    return f"http://{address}"
    except (OSError, StopIteration):
        pass
    return ""


def normalize_config(config: dict[str, Any] | None = None) -> dict[str, Any]:
    merged = dict(DEFAULT_CONFIG)
    if config:
        for key in DEFAULT_CONFIG:
            if key in config and config[key] is not None:
                merged[key] = config[key]

    try:
        merged["router_url"] = normalize_router_url(merged["router_url"])
    except ValueError as exc:
        raise RuntimeError(
            "router_url must be an http:// or https:// URL, for example "
            "http://192.168.100.1"
        ) from exc

    try:
        merged["port"] = int(merged["port"])
        merged["request_timeout"] = max(1.0, float(merged["request_timeout"]))
        merged["session_idle_minutes"] = max(1, int(merged["session_idle_minutes"]))
        merged["max_sessions"] = max(1, int(merged["max_sessions"]))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("One of the numeric settings in config.json is invalid.") from exc

    merged["cookie_secure"] = _as_bool(merged["cookie_secure"])
    return merged


def load_config() -> dict[str, Any]:
    config: dict[str, Any] = {}
    path = CONFIG_PATH if CONFIG_PATH.exists() else EXAMPLE_PATH
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Could not read {path.name}: {exc}") from exc
        if isinstance(loaded, dict):
            config = loaded

    # Environment variables take precedence over the JSON file.
    env_map = {
        "ROUTER_URL": "router_url",
        "HOST": "host",
        "PORT": "port",
        "REQUEST_TIMEOUT": "request_timeout",
        "SESSION_IDLE_MINUTES": "session_idle_minutes",
        "MAX_SESSIONS": "max_sessions",
        "COOKIE_SECURE": "cookie_secure",
    }
    for env_name, config_name in env_map.items():
        value = os.environ.get(env_name)
        if value not in (None, ""):
            config[config_name] = value

    return normalize_config(config)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def api_ok(data: Any):
    return jsonify({"ok": True, "data": data})


def api_error(
    message: str,
    status: int = 400,
    code: str = "error",
    data: Any | None = None,
):
    payload: dict[str, Any] = {"ok": False, "error": message, "code": code}
    if data is not None:
        payload["data"] = data
    return jsonify(payload), status


def public_wifi(networks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Defence in depth: never let a Wi-Fi passphrase leave the process."""
    return [
        {key: value for key, value in network.items() if key != "password"}
        for network in networks
        if isinstance(network, dict)
    ]


def counts_for(devices: list[dict[str, Any]]) -> dict[str, int]:
    online = [device for device in devices if device.get("online")]
    return {
        "total": len(devices),
        "online": len(online),
        "offline": len(devices) - len(online),
        "wifi": sum(1 for device in online if device.get("connection") == "Wi-Fi"),
        "ethernet": sum(
            1 for device in online if device.get("connection") == "Ethernet"
        ),
    }


@dataclass
class RouterSession:
    sid: str
    client: HuaweiRouterClient
    username: str
    created_at: float
    last_used: float
    lock: threading.RLock = field(default_factory=threading.RLock)
    cache: dict[str, Any] = field(default_factory=dict)
    cache_at: float = 0.0

    def close(self) -> None:
        self.client.close()


class SessionStore:
    """Thread-safe, in-memory router session store."""

    def __init__(self, ttl_seconds: int, max_sessions: int):
        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self._sessions: dict[str, RouterSession] = {}
        self._lock = threading.Lock()

    def create(self, client: HuaweiRouterClient, username: str) -> str:
        now = time.time()
        sid = secrets.token_urlsafe(32)
        evicted: list[RouterSession] = []

        with self._lock:
            evicted.extend(self._pop_expired_locked(now))
            while len(self._sessions) >= self.max_sessions:
                oldest_sid = min(
                    self._sessions,
                    key=lambda key: self._sessions[key].last_used,
                )
                evicted.append(self._sessions.pop(oldest_sid))
            self._sessions[sid] = RouterSession(
                sid=sid,
                client=client,
                username=username,
                created_at=now,
                last_used=now,
            )

        for entry in evicted:
            with entry.lock:
                entry.close()
        return sid

    def get(self, sid: str | None) -> RouterSession | None:
        if not sid:
            return None
        now = time.time()
        expired: RouterSession | None = None

        with self._lock:
            entry = self._sessions.get(sid)
            if entry is None:
                return None
            if now - entry.last_used > self.ttl_seconds:
                expired = self._sessions.pop(sid, None)
            else:
                entry.last_used = now
                return entry

        if expired is not None:
            with expired.lock:
                expired.close()
        return None

    def remove(self, sid: str | None) -> None:
        if not sid:
            return
        with self._lock:
            entry = self._sessions.pop(sid, None)
        if entry is not None:
            with entry.lock:
                entry.close()

    def close_all(self) -> None:
        with self._lock:
            entries = list(self._sessions.values())
            self._sessions.clear()
        for entry in entries:
            with entry.lock:
                entry.close()

    def _pop_expired_locked(self, now: float) -> list[RouterSession]:
        expired = [
            entry
            for entry in self._sessions.values()
            if now - entry.last_used > self.ttl_seconds
        ]
        for entry in expired:
            self._sessions.pop(entry.sid, None)
        return expired


class LoginThrottled(Exception):
    def __init__(self, wait_seconds: int):
        self.wait_seconds = wait_seconds


class LoginGuard:
    """Mirror the router's 3-attempt / 60-second login lock locally."""

    def __init__(self, max_failures: int = 3, window_seconds: int = 60):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.time()
        with self._lock:
            locked_until = self._locked_until.get(key, 0.0)
            if locked_until > now:
                raise LoginThrottled(max(1, int(locked_until - now) + 1))
            self._locked_until.pop(key, None)

            attempts = [
                stamp
                for stamp in self._failures.get(key, [])
                if now - stamp < self.window_seconds
            ]
            self._failures[key] = attempts
            if len(attempts) >= self.max_failures:
                # A previous third failure may have been recorded just before
                # this code learned about it.
                locked_until = attempts[-1] + self.window_seconds
                self._locked_until[key] = locked_until
                raise LoginThrottled(max(1, int(locked_until - now) + 1))

    def fail(self, key: str) -> None:
        now = time.time()
        with self._lock:
            attempts = [
                stamp
                for stamp in self._failures.get(key, [])
                if now - stamp < self.window_seconds
            ]
            attempts.append(now)
            self._failures[key] = attempts
            if len(attempts) >= self.max_failures:
                self._locked_until[key] = now + self.window_seconds

    def success(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)


def create_app(config: dict[str, Any] | None = None) -> Flask:
    cfg = normalize_config(config) if config is not None else load_config()

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_NAME="ont_dashboard",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=bool(cfg["cookie_secure"]),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    app.json.sort_keys = False
    app.json.ensure_ascii = False

    if _as_bool(os.environ.get("TRUST_PROXY", "")):
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    store = SessionStore(
        ttl_seconds=int(cfg["session_idle_minutes"]) * 60,
        max_sessions=int(cfg["max_sessions"]),
    )
    guard = LoginGuard(max_failures=3, window_seconds=60)
    login_lock = threading.Lock()

    app.extensions["ont_store"] = store
    app.extensions["ont_config"] = cfg
    app.extensions["ont_version"] = APP_VERSION
    atexit.register(store.close_all)

    # ------------------------------------------------------------------
    # Session helpers
    # ------------------------------------------------------------------

    def csrf_token() -> str:
        token = session.get("csrf")
        if not token:
            token = secrets.token_urlsafe(32)
            session["csrf"] = token
        return token

    def csrf_valid() -> bool:
        expected = session.get("csrf", "")
        supplied = request.headers.get("X-CSRF-Token", "")
        return bool(expected and supplied and hmac.compare_digest(expected, supplied))

    def session_info(entry: RouterSession) -> dict[str, Any]:
        return {
            "username": entry.username,
            "router_url": cfg["router_url"],
            "idle_timeout": store.ttl_seconds,
            "created_at": datetime.fromtimestamp(
                entry.created_at, timezone.utc
            ).isoformat(timespec="seconds"),
        }

    def overview_payload(
        entry: RouterSession,
        system: dict[str, Any],
        devices: list[dict[str, Any]],
        wifi: list[dict[str, Any]],
        filters: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "system": system,
            "devices": devices,
            "wifi": public_wifi(wifi),
            "filters": filters,
            "counts": counts_for(devices),
            "session": session_info(entry),
            "fetched_at": now_iso(),
        }

    def login_required(view: Callable):
        @wraps(view)
        def wrapped(*args, **kwargs):
            sid = session.get("ont_sid")
            if not sid:
                return api_error(
                    "Sign in to your router to continue.",
                    401,
                    "not_authenticated",
                )

            entry = store.get(sid)
            if entry is None:
                session.pop("ont_sid", None)
                return api_error(
                    "Your dashboard session expired. Sign in again.",
                    401,
                    "session_expired",
                )

            try:
                with entry.lock:
                    return view(entry, *args, **kwargs)
            except SessionExpiredError as exc:
                store.remove(sid)
                session.pop("ont_sid", None)
                return api_error(str(exc), 401, "session_expired")
            except FilterConfirmationRequired as exc:
                return api_error(
                    str(exc),
                    409,
                    "filter_confirmation_required",
                )
            except ValidationError as exc:
                return api_error(str(exc), 400, "validation_error")
            except AuthError as exc:
                return api_error(str(exc), 401, "auth_failed")
            except RouterError as exc:
                app.logger.warning("Router request failed: %s", exc)
                return api_error(str(exc), 502, "router_error")
            except Exception:
                app.logger.exception("Unexpected error in %s", request.path)
                return api_error(
                    "Something went wrong. Try again.",
                    500,
                    "internal_error",
                )

        return wrapped

    # ------------------------------------------------------------------
    # Request policy
    # ------------------------------------------------------------------

    @app.before_request
    def protect_mutating_api():
        if (
            request.path.startswith("/api/")
            and request.method in ("POST", "PUT", "PATCH", "DELETE")
            and request.endpoint != "api_login"
        ):
            if not csrf_valid():
                return api_error(
                    "Your security token is missing or expired. Refresh the page "
                    "and try again.",
                    403,
                    "csrf_failed",
                )
        return None

    @app.after_request
    def secure_response(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'none'; "
            "form-action 'self'; "
            "frame-ancestors 'none'",
        )
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if request.path == "/" or request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            router_url=cfg["router_url"],
            app_version=APP_VERSION,
        )

    @app.get("/healthz")
    def healthz():
        return jsonify({"ok": True, "version": APP_VERSION})

    # ------------------------------------------------------------------
    # Authentication API
    # ------------------------------------------------------------------

    @app.get("/api/session")
    def api_session():
        sid = session.get("ont_sid")
        entry = store.get(sid)
        if entry is None:
            if sid:
                session.pop("ont_sid", None)
            return api_ok(
                {
                    "authenticated": False,
                    "csrf": csrf_token(),
                    "router_url": cfg["router_url"],
                    "idle_timeout": store.ttl_seconds,
                }
            )
        return api_ok(
            {
                "authenticated": True,
                "csrf": csrf_token(),
                **session_info(entry),
            }
        )

    @app.post("/api/login")
    def api_login():
        client_ip = request.remote_addr or "unknown"
        try:
            guard.check(client_ip)
        except LoginThrottled as exc:
            return api_error(
                "Too many failed sign-in attempts. Wait about "
                f"{exc.wait_seconds} seconds before trying again.",
                429,
                "login_throttled",
            )

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return api_error(
                "Send a JSON body with username and password.",
                400,
                "validation_error",
            )

        username = body.get("username")
        password = body.get("password")
        if not isinstance(username, str) or not isinstance(password, str):
            return api_error(
                "Enter your router username and password.",
                400,
                "validation_error",
            )
        username = username.strip()
        if not username or not password:
            return api_error(
                "Enter your router username and password.",
                400,
                "validation_error",
            )
        if len(username) > 128 or len(password) > 256:
            return api_error(
                "The username or password is too long.",
                400,
                "validation_error",
            )

        with login_lock:
            client = HuaweiRouterClient(
                RouterConfig(
                    router_url=cfg["router_url"],
                    timeout=float(cfg["request_timeout"]),
                )
            )
            try:
                client.login(username, password)
            except AuthError as exc:
                client.close()
                guard.fail(client_ip)
                return api_error(str(exc), 401, "auth_failed")
            except RouterError as exc:
                client.close()
                app.logger.warning("Router login failed: %s", exc)
                return api_error(str(exc), 502, "router_unreachable")
            except Exception:
                client.close()
                app.logger.exception("Unexpected error while logging in")
                return api_error(
                    "Something went wrong while signing in. Try again.",
                    500,
                    "internal_error",
                )

            guard.success(client_ip)
            old_sid = session.get("ont_sid")
            if old_sid:
                store.remove(old_sid)
            session.clear()

            try:
                sid = store.create(client, username)
            except Exception:
                client.close()
                app.logger.exception("Could not create a router session")
                return api_error(
                    "Could not start a dashboard session. Try again.",
                    500,
                    "internal_error",
                )

            session["ont_sid"] = sid
            session["csrf"] = secrets.token_urlsafe(32)
            session.permanent = True

            entry = store.get(sid)
            if entry is None:
                return api_error(
                    "Could not start a dashboard session. Try again.",
                    500,
                    "internal_error",
                )
            return api_ok(
                {
                    "authenticated": True,
                    "csrf": session["csrf"],
                    **session_info(entry),
                }
            )

    @app.post("/api/logout")
    def api_logout():
        sid = session.get("ont_sid")
        if sid:
            store.remove(sid)
        session.clear()
        return api_ok({"authenticated": False})

    # ------------------------------------------------------------------
    # Data API
    # ------------------------------------------------------------------

    @app.get("/api/overview")
    @login_required
    def api_overview(entry: RouterSession):
        refresh = request.args.get("refresh") == "1"
        cached = entry.cache.get("overview")
        if not refresh and cached and time.time() - entry.cache_at < 4:
            return api_ok(cached)

        system = entry.client.get_system_info()
        devices = entry.client.get_devices()
        wifi = entry.client.get_wifi()
        filters = entry.client.get_mac_filters()
        payload = overview_payload(entry, system, devices, wifi, filters)
        entry.cache["overview"] = payload
        entry.cache_at = time.time()
        return api_ok(payload)

    @app.get("/api/devices")
    @login_required
    def api_devices(entry: RouterSession):
        devices = entry.client.get_devices()
        filters = entry.client.get_mac_filters()
        entry.cache.pop("overview", None)
        return api_ok(
            {
                "devices": devices,
                "filters": filters,
                "counts": counts_for(devices),
                "fetched_at": now_iso(),
            }
        )

    @app.get("/api/wifi")
    @login_required
    def api_wifi(entry: RouterSession):
        wifi = entry.client.get_wifi()
        entry.cache.pop("overview", None)
        return api_ok({"wifi": public_wifi(wifi), "fetched_at": now_iso()})

    @app.post("/api/wifi/reveal")
    @login_required
    def api_wifi_reveal(entry: RouterSession):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return api_error(
                "Send a JSON body with a Wi-Fi network identifier.",
                400,
                "validation_error",
            )
        domain = body.get("domain")
        if not isinstance(domain, str) or not domain.strip():
            return api_error(
                "A Wi-Fi network identifier is required.",
                400,
                "validation_error",
            )

        return api_ok(entry.client.get_wifi_password(domain.strip()))

    @app.post("/api/wifi")
    @login_required
    def api_wifi_set(entry: RouterSession):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return api_error(
                "Send a JSON body with a list of updates.",
                400,
                "validation_error",
            )
        updates = body.get("updates")
        if not isinstance(updates, list) or not updates:
            return api_error(
                "No Wi-Fi changes were provided.",
                400,
                "validation_error",
            )

        result = entry.client.set_wifi(updates)
        entry.cache.pop("overview", None)
        data: dict[str, Any] = {
            "results": result["results"],
            "wifi": public_wifi(result["wifi"]),
            "fetched_at": now_iso(),
        }
        if result.get("warning"):
            data["warning"] = result["warning"]
        return api_ok(data)

    @app.get("/api/mac-filters")
    @login_required
    def api_mac_filters(entry: RouterSession):
        return api_ok(
            {
                "filters": entry.client.get_mac_filters(),
                "fetched_at": now_iso(),
            }
        )

    @app.post("/api/block")
    @login_required
    def api_block(entry: RouterSession):
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("confirm") is not True:
            return api_error(
                "Confirm the block before continuing.",
                400,
                "confirmation_required",
            )
        mac = body.get("mac")
        if not isinstance(mac, str) or not mac.strip():
            return api_error(
                "A device MAC address is required.",
                400,
                "validation_error",
            )

        self_ips = set()
        remote_addr = request.remote_addr or ""
        if remote_addr:
            self_ips.add(remote_addr)

        result = entry.client.block_device(
            mac.strip(),
            confirm_filters=body.get("confirm_filters") is True,
            self_ips=self_ips,
            include_5ghz=body.get("include_5ghz") is True,
        )
        entry.cache.pop("overview", None)
        result["fetched_at"] = now_iso()
        return api_ok(result)

    @app.post("/api/unblock")
    @login_required
    def api_unblock(entry: RouterSession):
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("confirm") is not True:
            return api_error(
                "Confirm the unblock before continuing.",
                400,
                "confirmation_required",
            )
        mac = body.get("mac")
        if not isinstance(mac, str) or not mac.strip():
            return api_error(
                "A device MAC address is required.",
                400,
                "validation_error",
            )

        result = entry.client.unblock_device(mac.strip())
        entry.cache.pop("overview", None)
        result["fetched_at"] = now_iso()
        return api_ok(result)

    @app.get("/api/system")
    @login_required
    def api_system(entry: RouterSession):
        system = entry.client.get_system_info()
        entry.cache.pop("overview", None)
        return api_ok(
            {
                "system": system,
                "session": session_info(entry),
                "fetched_at": now_iso(),
            }
        )

    # These two endpoints deliberately work before sign-in. If the saved
    # address is wrong, the login page still needs a way to correct it. They
    # are still covered by the same-origin CSRF token from /api/session.
    @app.get("/api/network/suggest-router-url")
    def api_suggest_router_url():
        suggestion = detect_default_gateway()
        return api_ok(
            {
                "router_url": suggestion,
                "current": cfg["router_url"],
            }
        )

    @app.post("/api/router-url")
    def api_router_url():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return api_error(
                "Send a JSON body with the new router address.",
                400,
                "validation_error",
            )
        try:
            router_url = normalize_router_url(body.get("router_url"))
        except ValueError as exc:
            return api_error(str(exc), 400, "validation_error")

        cfg["router_url"] = router_url

        @after_this_request
        def finish_address_change(response):
            # Every stored session points at the same router base URL, so a
            # new address invalidates all of them, not just this browser.
            store.close_all()
            session.clear()
            return response

        return api_ok(
            {
                "router_url": router_url,
                "signed_out": True,
            }
        )

    @app.post("/api/restart")
    @login_required
    def api_restart(entry: RouterSession):
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("confirm") is not True:
            return api_error(
                "Confirm the restart before continuing.",
                400,
                "confirmation_required",
            )

        result = entry.client.restart()
        entry.cache.clear()
        sid = session.get("ont_sid")

        @after_this_request
        def finish_restart(response):
            # The router-side session is gone once the reboot begins. Close it
            # after the view releases its lock so cleanup cannot deadlock.
            if sid:
                store.remove(sid)
            session.clear()
            return response

        return api_ok(result)

    # ------------------------------------------------------------------
    # Error handlers
    # ------------------------------------------------------------------

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/"):
            return api_error("Not found.", 404, "not_found")
        return "Not found", 404

    @app.errorhandler(413)
    def request_too_large(_error):
        if request.path.startswith("/api/"):
            return api_error("The request is too large.", 413, "request_too_large")
        return "Request too large", 413

    @app.errorhandler(500)
    def internal_error(_error):
        if request.path.startswith("/api/"):
            return api_error(
                "Something went wrong. Try again.",
                500,
                "internal_error",
            )
        return "Internal server error", 500

    return app


app = create_app()


def main() -> None:
    cfg = app.extensions["ont_config"]
    host = str(cfg["host"])
    port = int(cfg["port"])
    debug = _as_bool(os.environ.get("DEBUG", ""))
    print(f"ONT dashboard {APP_VERSION}")
    print(f"Router: {cfg['router_url']}")
    print(f"Listening on http://{host}:{port}")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("Note: the dashboard is reachable from your local network.")
    app.run(host=host, port=port, debug=debug, use_reloader=debug)


if __name__ == "__main__":
    main()
