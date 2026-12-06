/* ONT Dashboard — no framework, no external requests. */
(() => {
  "use strict";

  const VIEWS = ["devices", "wifi", "router", "settings"];
  const VIEW_ALIASES = { system: "router" };

  const AUTO_REFRESH_SECONDS = { devices: 15, wifi: 45, router: 60, settings: 0 };
  const VIEW_ENDPOINTS = {
    devices: "/api/devices",
    wifi: "/api/wifi",
    router: "/api/system",
  };
  const ALIAS_STORAGE_KEY = "ont-device-aliases";
  const DEVICE_FILTER_STORAGE_KEY = "ont-device-filter";
  const DEVICE_SORT_STORAGE_KEY = "ont-device-sort";
  const FIVE_GHZ_STORAGE_KEY = "ont-show-5ghz";
  const VERIFICATION_STORAGE_KEY = "ont-filter-verification";
  const THEME_STORAGE_KEY = "ont-theme";
  const WIFI_STEP_UP_STORAGE_KEY = "ont-wifi-step-up";
  const ACTION_LOG_STORAGE_KEY = "ont-action-log";
  const RESTART_STORAGE_KEY = "ont-restart-deadline";
  const ACTION_LOG_LIMIT = 20;
  const THEMES = ["auto", "dark", "light"];
  const THEME_COLORS = { dark: "#070b10", light: "#f4f7f9" };
  const RESTART_SECONDS = 90;
  const RESTART_NOTIFY_AFTER = 60;
  const REVEAL_SECONDS = 30;
  const STEP_UP_SECONDS = 30;
  const DEVICE_FILTERS = ["all", "online", "wifi", "ethernet"];
  const DEVICE_SORTS = ["name", "status", "connection"];

  const state = {
    csrf: "",
    authenticated: false,
    session: null,
    overview: null,
    devices: [],
    wifi: [],
    filters: null,
    aliases: {},
    verification: {},
    filter: "all",
    sort: "name",
    query: "",
    activeView: "devices",
    loading: false,
    loginBusy: false,
    loginSlowTimer: 0,
    loginStepTimers: [],
    dialog: null,
    dialogBusy: false,
    updatedAt: null,
    viewUpdatedAt: {},
    autoRefresh: true,
    autoDeadline: 0,
    autoErrorShown: false,
    toastSeq: 0,
    toastHideTimer: 0,
    restartBusy: false,
    restartCountdownTimer: 0,
    restartNotified: false,
    include5ghz: false,
    offline: false,
    offlineMessage: "",
    pullStartY: null,
    pullDistance: 0,
    themePreference: "auto",
    theme: "dark",
    vault: { available: false, enrolled: false, saved: false, label: "" },
    wifiStepUp: false,
    wifiUnlockedUntil: 0,
    backgroundRelockTimer: 0,
    revealTimer: 0,
    actionLog: [],
    routerSuggestion: "",
    routerSuggestionLoaded: false,
    notifications: { supported: false, granted: false, canAsk: true },
    diagnostics: null,
    isDemo: false,
    appVersion: "",
    addressDialogBusy: false,
    appDataBusy: false,
    vaultBusy: false,
  };

  const pendingVault = new Map();
  let vaultRequestSeq = 0;

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const els = {
    bootView: $("#bootView"),
    loginView: $("#loginView"),
    appView: $("#appView"),
    loginForm: $("#loginForm"),
    loginUsername: $("#loginUsername"),
    loginPassword: $("#loginPassword"),
    loginError: $("#loginError"),
    loginNotice: $("#loginNotice"),
    loginBtn: $("#loginBtn"),
    loginRouterUrl: $("#loginRouterUrl"),
    routerSettingsBtn: $("#routerSettingsBtn"),
    loginProgress: $("#loginProgress"),
    loginProgressTitle: $("#loginProgressTitle"),
    loginProgressHint: $("#loginProgressHint"),
    biometricLoginBtn: $("#biometricLoginBtn"),
    biometricLoginLabel: $("#biometricLoginLabel"),

    connectionPill: $("#connectionPill"),
    connectionText: $("#connectionText"),
    autoRefreshBtn: $("#autoRefreshBtn"),
    refreshBtn: $("#refreshBtn"),
    logoutBtn: $("#logoutBtn"),
    headerModel: $("#headerModel"),
    devicesTabBadge: $("#devicesTabBadge"),
    offlineBanner: $("#offlineBanner"),
    offlineText: $("#offlineText"),
    offlineRetryBtn: $("#offlineRetryBtn"),
    pullIndicator: $("#pullIndicator"),
    pullLabel: $("#pullLabel"),

    statOnline: $("#statOnline"),
    statWifi: $("#statWifi"),
    statEthernet: $("#statEthernet"),
    devicesSubtitle: $("#devicesSubtitle"),
    deviceSearch: $("#deviceSearch"),
    deviceFilters: $("#deviceFilters"),
    deviceSort: $("#deviceSort"),
    devicesError: $("#devicesError"),
    devicesList: $("#devicesList"),
    devicesEmpty: $("#devicesEmpty"),
    filterNotice: $("#filterNotice"),
    blockedSection: $("#blockedSection"),
    blockedCount: $("#blockedCount"),
    blockedSubtitle: $("#blockedSubtitle"),
    blockedStatePill: $("#blockedStatePill"),
    blockedList: $("#blockedList"),

    deviceDialog: $("#deviceDialog"),
    deviceDialogIcon: $("#deviceDialogIcon"),
    deviceDialogEyebrow: $("#deviceDialogEyebrow"),
    deviceDialogTitle: $("#deviceDialogTitle"),
    deviceDialogBody: $("#deviceDialogBody"),
    deviceDialogTarget: $("#deviceDialogTarget"),
    deviceRenameBox: $("#deviceRenameBox"),
    deviceRenameInput: $("#deviceRenameInput"),
    filterConfirmBox: $("#filterConfirmBox"),
    filterConfirmCheck: $("#filterConfirmCheck"),
    deviceDialogWarning: $("#deviceDialogWarning"),
    deviceDialogError: $("#deviceDialogError"),
    deviceDialogCancel: $("#deviceDialogCancel"),
    deviceDialogConfirm: $("#deviceDialogConfirm"),

    wifiError: $("#wifiError"),
    wifiHiddenNote: $("#wifiHiddenNote"),
    wifiList: $("#wifiList"),

    routerError: $("#routerError"),
    routerStatusPill: $("#routerStatusPill"),
    defaultPasswordWarning: $("#defaultPasswordWarning"),
    ontStatus: $("#ontStatus"),
    routerIdentityDetails: $("#routerIdentityDetails"),
    routerPonDetails: $("#routerPonDetails"),
    routerUsageDetails: $("#routerUsageDetails"),
    routerAddressDetails: $("#routerAddressDetails"),
    openRouterWebBtn: $("#openRouterWebBtn"),

    fiveGhzToggle: $("#fiveGhzToggle"),
    fiveGhzStatus: $("#fiveGhzStatus"),
    themeChoices: $("#themeChoices"),
    themeStatus: $("#themeStatus"),
    routerAddressValue: $("#routerAddressValue"),
    routerAddressSuggestionRow: $("#routerAddressSuggestionRow"),
    routerAddressSuggestionText: $("#routerAddressSuggestionText"),
    routerAddressUseSuggestion: $("#routerAddressUseSuggestion"),
    routerAddressChangeBtn: $("#routerAddressChangeBtn"),
    biometricStatus: $("#biometricStatus"),
    biometricToggle: $("#biometricToggle"),
    vaultRow: $("#vaultRow"),
    vaultStatus: $("#vaultStatus"),
    forgetVaultBtn: $("#forgetVaultBtn"),
    wifiStepUpRow: $("#wifiStepUpRow"),
    wifiStepUpToggle: $("#wifiStepUpToggle"),
    notificationsStatus: $("#notificationsStatus"),
    notificationsEnableBtn: $("#notificationsEnableBtn"),
    notificationsSettingsBtn: $("#notificationsSettingsBtn"),
    notificationsNote: $("#notificationsNote"),
    sessionDetails: $("#sessionDetails"),
    sessionLogoutBtn: $("#sessionLogoutBtn"),
    diagnosticsDetails: $("#diagnosticsDetails"),
    copyDiagnosticsBtn: $("#copyDiagnosticsBtn"),
    copyActionLogBtn: $("#copyActionLogBtn"),
    actionLogList: $("#actionLogList"),
    actionLogEmpty: $("#actionLogEmpty"),
    restartRouterBtn: $("#restartRouterBtn"),
    restartWarning: $("#restartWarning"),
    restartConfirmBtn: $("#restartConfirmBtn"),
    restartCancelBtn: $("#restartCancelBtn"),
    clearAppDataBtn: $("#clearAppDataBtn"),

    routerAddressDialog: $("#routerAddressDialog"),
    routerAddressInput: $("#routerAddressInput"),
    routerAddressError: $("#routerAddressError"),
    routerAddressCancel: $("#routerAddressCancel"),
    routerAddressSave: $("#routerAddressSave"),
    addressDialogSuggestion: $("#addressDialogSuggestion"),
    addressDialogSuggestionText: $("#addressDialogSuggestionText"),
    addressDialogUseSuggestion: $("#addressDialogUseSuggestion"),

    appDataDialog: $("#appDataDialog"),
    appDataCancel: $("#appDataCancel"),
    appDataConfirm: $("#appDataConfirm"),

    restartCountdown: $("#restartCountdown"),
    restartCountdownValue: $("#restartCountdownValue"),
    restartCountdownText: $("#restartCountdownText"),
    restartCountdownBar: $("#restartCountdownBar"),

    lastUpdated: $("#lastUpdated"),
    autoRefreshStatus: $("#autoRefreshStatus"),
    toast: $("#toast"),
  };

  class ApiError extends Error {
    constructor(message, code = "error", status = 0) {
      super(message);
      this.name = "ApiError";
      this.code = code;
      this.status = status;
      this.handled = false;
    }
  }

  /* ------------------------------------------------------------------ */
  /* API                                                                 */
  /* ------------------------------------------------------------------ */

  function nativeBridgeCall(path, method, body) {
    const bridge = window.NativeRouter;
    if (path === "/api/session") return bridge.session();
    if (path === "/api/login") {
      return bridge.login(body.username, body.password);
    }
    if (path === "/api/logout") return bridge.logout();
    if (path === "/api/overview") return bridge.overview();
    if (path === "/api/devices") return bridge.devices();
    if (path === "/api/system") return bridge.system();
    if (path === "/api/mac-filters") return bridge.macFilters();
    if (path === "/api/block") {
      return bridge.block(
        body && body.mac ? String(body.mac) : "",
        body && body.confirm === true ? "true" : "false",
        body && body.confirm_filters === true ? "true" : "false",
        body && body.include_5ghz === true ? "true" : "false",
      );
    }
    if (path === "/api/unblock") {
      return bridge.unblock(
        body && body.mac ? String(body.mac) : "",
        body && body.confirm === true ? "true" : "false",
      );
    }
    if (path === "/api/wifi/reveal") return bridge.revealPassword(body.domain);
    if (path === "/api/wifi" && method === "POST") {
      const update = body && Array.isArray(body.updates) ? body.updates[0] : null;
      if (!update) {
        throw new ApiError(
          "No Wi-Fi changes were provided.",
          "validation_error",
          400,
        );
      }
      return bridge.saveWifi(
        update.domain,
        update.ssid,
        update.password || "",
      );
    }
    if (path === "/api/wifi") return bridge.wifi();
    if (path === "/api/network/suggest-router-url") {
      return bridge.suggestRouterUrl();
    }
    if (path === "/api/router-url") {
      return bridge.setRouterUrl(
        body && body.router_url ? String(body.router_url) : "",
      );
    }
    if (path === "/api/restart") {
      return bridge.restart(body && body.confirm === true ? "true" : "false");
    }
    throw new ApiError(
      "This action is not available in the app.",
      "not_available",
      404,
    );
  }

  async function nativeApi(path, method, body) {
    let payload;
    try {
      payload = JSON.parse(nativeBridgeCall(path, method, body));
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError(
        "The app could not complete this request. Try again.",
        "native_error",
        500,
      );
    }

    if (!payload || payload.ok !== true) {
      const message =
        payload && typeof payload.error === "string"
          ? payload.error
          : "The app returned an invalid response.";
      const code = payload && payload.code ? payload.code : "native_error";
      const status = payload && payload.status ? payload.status : 0;
      const error = new ApiError(message, code, status);

      if (
        status === 401 &&
        (code === "session_expired" || code === "not_authenticated")
      ) {
        error.handled = true;
        if (state.authenticated) showLogin(message);
      }
      throw error;
    }

    return payload.data;
  }

  async function api(path, { method = "GET", body } = {}) {
    if (window.NativeRouter && typeof window.NativeRouter.session === "function") {
      return nativeApi(path, method, body);
    }

    const headers = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET" && method !== "HEAD" && state.csrf) {
      headers["X-CSRF-Token"] = state.csrf;
    }

    let response;
    try {
      response = await fetch(path, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        credentials: "same-origin",
        cache: "no-store",
      });
    } catch (error) {
      throw new ApiError(
        "Cannot reach the dashboard server. Check that it is still running.",
        "network_error",
        0,
      );
    }

    let payload = null;
    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }

    if (!response.ok || !payload || payload.ok !== true) {
      const message =
        payload && typeof payload.error === "string"
          ? payload.error
          : `The dashboard returned HTTP ${response.status}.`;
      const code = payload && payload.code ? payload.code : "http_error";
      const error = new ApiError(message, code, response.status);

      if (
        response.status === 401 &&
        (code === "session_expired" || code === "not_authenticated")
      ) {
        error.handled = true;
        if (state.authenticated) showLogin(message);
      }
      throw error;
    }

    return payload.data;
  }

  /* ------------------------------------------------------------------ */
  /* Formatting helpers                                                  */
  /* ------------------------------------------------------------------ */

  const ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  };

  function escapeHtml(value) {
    return String(value === undefined || value === null ? "" : value).replace(
      /[&<>"']/g,
      (character) => ESCAPES[character],
    );
  }

  function displayValue(value) {
    if (value === undefined || value === null || value === "") return "—";
    return String(value);
  }

  function detailRow(label, value, mono = false) {
    const text = displayValue(value);
    const rendered =
      mono && text !== "—"
        ? `<span class="mono">${escapeHtml(text)}</span>`
        : escapeHtml(text);
    return `<div class="detail-row"><dt>${escapeHtml(label)}</dt><dd>${rendered}</dd></div>`;
  }

  function formatDateTime(value) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  /* ------------------------------------------------------------------ */
  /* Local device labels                                                 */
  /* ------------------------------------------------------------------ */

  function normalizeMac(value) {
    return String(value === undefined || value === null ? "" : value)
      .trim()
      .toUpperCase();
  }

  function loadAliases() {
    try {
      const stored = JSON.parse(
        window.localStorage.getItem(ALIAS_STORAGE_KEY) || "{}",
      );
      if (!stored || typeof stored !== "object" || Array.isArray(stored)) return;
      const aliases = {};
      for (const [mac, name] of Object.entries(stored)) {
        if (typeof name !== "string") continue;
        const trimmed = name.trim().slice(0, 60);
        if (trimmed) aliases[normalizeMac(mac)] = trimmed;
      }
      state.aliases = aliases;
    } catch (error) {
      state.aliases = {};
    }
  }

  function saveAliases() {
    try {
      window.localStorage.setItem(ALIAS_STORAGE_KEY, JSON.stringify(state.aliases));
    } catch (error) {
      /* Storage can be unavailable; labels are optional. */
    }
  }

  function setDeviceAlias(mac, name) {
    const target = normalizeMac(mac);
    if (!target) return;
    const trimmed = String(name || "").trim().slice(0, 60);
    if (trimmed) state.aliases[target] = trimmed;
    else delete state.aliases[target];
    saveAliases();
  }

  function readStoredPreference(key, allowed, fallback) {
    try {
      const stored = window.localStorage.getItem(key);
      return allowed.includes(stored) ? stored : fallback;
    } catch (error) {
      return fallback;
    }
  }

  function saveStoredPreference(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch (error) {
      /* Storage can be unavailable; preferences remain session-only. */
    }
  }

  function removeStoredPreference(key) {
    try {
      window.localStorage.removeItem(key);
    } catch (error) {
      /* Storage can be unavailable. */
    }
  }

  /* ------------------------------------------------------------------ */
  /* Appearance                                                          */
  /* ------------------------------------------------------------------ */

  function prefersDark() {
    try {
      return window.matchMedia("(prefers-color-scheme: dark)").matches;
    } catch (error) {
      return true;
    }
  }

  function resolveTheme(preference) {
    if (preference === "dark" || preference === "light") return preference;
    return prefersDark() ? "dark" : "light";
  }

  function themePreference() {
    return readStoredPreference(THEME_STORAGE_KEY, THEMES, "auto");
  }

  function applyTheme(preference, { persist = true, announce = false } = {}) {
    const pref = THEMES.includes(preference) ? preference : "auto";
    const theme = resolveTheme(pref);
    state.themePreference = pref;
    state.theme = theme;

    const root = document.documentElement;
    root.dataset.theme = theme;
    root.dataset.themePreference = pref;
    root.style.colorScheme = theme;

    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", THEME_COLORS[theme]);

    if (persist) saveStoredPreference(THEME_STORAGE_KEY, pref);
    syncThemeButtons();

    if (
      window.NativeRouter &&
      typeof window.NativeRouter.setTheme === "function"
    ) {
      try {
        window.NativeRouter.setTheme(pref, theme, THEME_COLORS[theme]);
      } catch (error) {
        /* The browser version has no native bars to update. */
      }
    }
    if (state.authenticated) renderDiagnostics();
    if (announce) {
      toast(
        pref === "auto"
          ? `Theme set to Auto (${theme}).`
          : `Theme set to ${theme === "light" ? "Light" : "Dark"}.`,
        "success",
      );
    }
  }

  function syncThemeButtons() {
    if (!els.themeChoices) return;
    $$("[data-theme-choice]", els.themeChoices).forEach((button) => {
      const active = button.dataset.themeChoice === state.themePreference;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (!els.themeStatus) return;
    if (state.themePreference === "auto") {
      els.themeStatus.textContent = `Following your phone's appearance (${state.theme}).`;
    } else {
      els.themeStatus.textContent =
        state.theme === "light"
          ? "Light is on. Soft off-white surfaces with a teal accent."
          : "Dark is on. The original dashboard look.";
    }
  }

  /* ------------------------------------------------------------------ */
  /* Action log                                                          */
  /* ------------------------------------------------------------------ */

  function loadActionLog() {
    try {
      const stored = JSON.parse(
        window.localStorage.getItem(ACTION_LOG_STORAGE_KEY) || "[]",
      );
      if (!Array.isArray(stored)) return;
      state.actionLog = stored
        .filter(
          (entry) =>
            entry &&
            typeof entry.action === "string" &&
            typeof entry.at === "string" &&
            !Number.isNaN(new Date(entry.at).getTime()),
        )
        .slice(0, ACTION_LOG_LIMIT);
    } catch (error) {
      state.actionLog = [];
    }
  }

  function saveActionLog() {
    try {
      window.localStorage.setItem(
        ACTION_LOG_STORAGE_KEY,
        JSON.stringify(state.actionLog.slice(0, ACTION_LOG_LIMIT)),
      );
    } catch (error) {
      /* The log is optional. */
    }
  }

  function logAction(action, detail = "") {
    const text = String(action || "").trim().slice(0, 80);
    if (!text) return;
    state.actionLog.unshift({
      at: new Date().toISOString(),
      action: text,
      detail: String(detail || "").trim().slice(0, 120),
    });
    state.actionLog = state.actionLog.slice(0, ACTION_LOG_LIMIT);
    saveActionLog();
    renderActionLog();
    renderDiagnostics();
  }

  function actionLogText() {
    if (!state.actionLog.length) return "No actions recorded.";
    return state.actionLog
      .map((entry) => {
        const when = new Date(entry.at).toLocaleString();
        return `${when} — ${entry.action}${entry.detail ? `: ${entry.detail}` : ""}`;
      })
      .join("\n");
  }

  function renderActionLog() {
    if (!els.actionLogList) return;
    els.actionLogList.innerHTML = state.actionLog
      .map((entry) => {
        const when = new Date(entry.at);
        const stamp = Number.isNaN(when.getTime())
          ? ""
          : when.toLocaleString(undefined, {
              month: "short",
              day: "numeric",
              hour: "2-digit",
              minute: "2-digit",
            });
        return `<li class="action-log-item">
            <span class="action-log-time">${escapeHtml(stamp)}</span>
            <span class="action-log-copy">
              <strong>${escapeHtml(entry.action)}</strong>
              ${entry.detail ? `<span>${escapeHtml(entry.detail)}</span>` : ""}
            </span>
          </li>`;
      })
      .join("");
    els.actionLogEmpty.hidden = state.actionLog.length > 0;
  }

  /* ------------------------------------------------------------------ */
  /* Diagnostics                                                         */
  /* ------------------------------------------------------------------ */

  function maskMac(value) {
    const text = normalizeMac(value);
    if (!/^([0-9A-F]{2}:){5}[0-9A-F]{2}$/.test(text)) return "—";
    return `${text.slice(0, 5)}:••:••:${text.slice(-2)}`;
  }

  function diagnosticsData() {
    const session = state.session || {};
    const routerUrl =
      session.router_url ||
      (els.routerAddressValue ? els.routerAddressValue.textContent : "") ||
      "";
    return {
      app: state.appVersion || "4.0.0",
      mode: state.isDemo ? "Demo (no router connection)" : "Production",
      platform: navigator.userAgent,
      theme: `${state.themePreference} (${state.theme})`,
      router: routerUrl || "—",
      signed_in: state.authenticated
        ? session.username || "yes"
        : "no",
      session_started: session.created_at
        ? formatDateTime(session.created_at)
        : "—",
      last_updated: state.updatedAt
        ? state.updatedAt.toISOString()
        : "not refreshed yet",
      filters: filtersEnabled() ? "on" : "off",
      filter_scope: state.include5ghz ? "2.4 GHz + 5 GHz" : "2.4 GHz only",
      notifications: state.notifications.granted ? "allowed" : "not allowed",
      biometric_vault: state.vault.saved
        ? "saved"
        : state.vault.available
          ? "available, not saved"
          : "unavailable",
      wifi_step_up: state.wifiStepUp ? "on" : "off",
      last_error: state.offlineMessage || "none",
    };
  }

  function diagnosticsText() {
    const data = diagnosticsData();
    return Object.entries(data)
      .map(([key, value]) => `${key}: ${value}`)
      .join("\n");
  }

  function renderDiagnostics() {
    if (!els.diagnosticsDetails) return;
    const data = diagnosticsData();
    els.diagnosticsDetails.innerHTML = [
      detailRow("App version", data.app),
      detailRow("Build", data.mode),
      detailRow("Theme", data.theme),
      detailRow("Router", data.router, true),
      detailRow("Signed in as", data.signed_in),
      detailRow("Last updated", data.last_updated),
      detailRow("Notifications", data.notifications),
      detailRow("Biometric vault", data.biometric_vault),
      detailRow("Wi-Fi step-up", data.wifi_step_up),
    ].join("");
  }

  /* ------------------------------------------------------------------ */
  /* Native bridge helpers                                               */
  /* ------------------------------------------------------------------ */

  function nativeMethod(name) {
    return Boolean(
      window.NativeRouter && typeof window.NativeRouter[name] === "function",
    );
  }

  function parseNativePayload(payload) {
    if (!payload) return null;
    if (typeof payload === "object") return payload;
    try {
      return JSON.parse(payload);
    } catch (error) {
      return null;
    }
  }

  function wait(ms) {
    return new Promise((resolve) => window.setTimeout(resolve, ms));
  }

  function vaultResult(requestId, payload) {
    const pending = pendingVault.get(String(requestId));
    if (!pending) return;
    pendingVault.delete(String(requestId));
    window.clearTimeout(pending.timer);
    const result = parseNativePayload(payload);
    if (result && result.ok === true) {
      pending.resolve(result.data || {});
    } else {
      const message =
        result && typeof result.error === "string"
          ? result.error
          : "The secure unlock did not complete.";
      pending.reject(new ApiError(message, "vault_error", 0));
    }
  }

  window.__ontVaultResult = vaultResult;

  function vaultCall(method, ...args) {
    return new Promise((resolve, reject) => {
      if (!nativeMethod(method)) {
        reject(
          new ApiError(
            "Biometric unlock is not available in this version of the app.",
            "vault_unavailable",
            0,
          ),
        );
        return;
      }
      const requestId = String(++vaultRequestSeq);
      const timer = window.setTimeout(() => {
        if (!pendingVault.has(requestId)) return;
        pendingVault.delete(requestId);
        reject(
          new ApiError(
            "The secure unlock timed out. Try again or sign in with the router password.",
            "vault_timeout",
            0,
          ),
        );
      }, 120000);
      pendingVault.set(requestId, { resolve, reject, timer });
      try {
        window.NativeRouter[method](requestId, ...args);
      } catch (error) {
        pendingVault.delete(requestId);
        window.clearTimeout(timer);
        reject(
          new ApiError(
            "The secure unlock could not start. Try again.",
            "vault_error",
            0,
          ),
        );
      }
    });
  }

  function refreshVaultStatus() {
    if (!nativeMethod("vaultStatus")) {
      state.vault = { available: false, enrolled: false, saved: false, label: "" };
      renderVaultUi();
      return;
    }
    const payload = parseNativePayload(window.NativeRouter.vaultStatus());
    const data = payload && payload.ok ? payload.data || {} : {};
    state.vault = {
      available: Boolean(data.available),
      enrolled: Boolean(data.enrolled),
      saved: Boolean(data.saved),
      label: String(data.label || ""),
    };
    renderVaultUi();
  }

  function renderVaultUi() {
    if (!els.biometricToggle) return;
    const available = state.vault.available;
    els.biometricToggle.disabled = !available;
    els.biometricToggle.checked = available && state.vault.saved;
    els.biometricStatus.textContent = state.isDemo
      ? "Unavailable in the demo. The production app can save the router password in an encrypted vault."
      : available
        ? state.vault.saved
          ? `Saved on this phone. Unlock with ${state.vault.label || "biometrics or your phone PIN"}.`
          : "Turn this on to save the signed-in router password in an encrypted vault. It unlocks with biometrics or your phone PIN."
        : "Biometric unlock needs Android 9 or newer and a screen lock or enrolled biometrics on this phone.";

    els.vaultRow.hidden = !(available && state.vault.saved);
    if (state.vault.saved) {
      els.vaultStatus.textContent = `Saved for ${state.vault.label || "this phone"}. Signing out keeps it; changing the router address removes it.`;
    }

    const stepUpAvailable = available;
    els.wifiStepUpRow.hidden = !stepUpAvailable;
    els.wifiStepUpToggle.checked = stepUpAvailable && state.wifiStepUp;
    els.wifiStepUpToggle.disabled = !stepUpAvailable;

    if (els.biometricLoginBtn) {
      const show = available && state.vault.saved;
      els.biometricLoginBtn.hidden = !show;
      if (show) {
        els.biometricLoginLabel.textContent = `Unlock with ${
          state.vault.label || "biometrics"
        }`;
      }
    }
  }

  function setWifiStepUp(enabled, { persist = true } = {}) {
    state.wifiStepUp = Boolean(enabled);
    if (persist) {
      saveStoredPreference(
        WIFI_STEP_UP_STORAGE_KEY,
        state.wifiStepUp ? "1" : "0",
      );
    }
    if (!state.wifiStepUp) state.wifiUnlockedUntil = 0;
    renderVaultUi();
  }

  function wifiAccessFresh() {
    return state.wifiUnlockedUntil > Date.now();
  }

  async function ensureWifiAccess(reason) {
    if (!state.wifiStepUp || !state.vault.available) return true;
    if (wifiAccessFresh()) return true;
    try {
      await vaultCall("vaultAuthorize");
      state.wifiUnlockedUntil = Date.now() + STEP_UP_SECONDS * 1000;
      logAction("Wi-Fi access unlocked", reason || "");
      return true;
    } catch (error) {
      if (!error.handled) {
        toast(error.message || "Unlock again to use Wi-Fi passwords.", "error");
      }
      return false;
    }
  }

  function refreshNotificationStatus() {
    if (!nativeMethod("notificationStatus")) {
      state.notifications = { supported: false, granted: false, canAsk: false };
      renderNotificationsUi();
      return;
    }
    const payload = parseNativePayload(window.NativeRouter.notificationStatus());
    const data = payload && payload.ok ? payload.data || {} : {};
    state.notifications = {
      supported: Boolean(data.supported),
      granted: Boolean(data.granted),
      canAsk: Boolean(data.canAsk),
    };
    renderNotificationsUi();
  }

  function renderNotificationsUi() {
    if (!els.notificationsStatus) return;
    const { supported, granted, canAsk } = state.notifications;
    if (!supported) {
      els.notificationsStatus.className = "pill pill-neutral";
      els.notificationsStatus.textContent = "Unavailable";
      els.notificationsEnableBtn.hidden = true;
      els.notificationsSettingsBtn.hidden = true;
      els.notificationsNote.hidden = false;
      els.notificationsNote.textContent = state.isDemo
        ? "Notifications are disabled in the demo. The in-app restart countdown still works."
        : "Notifications are not available on this Android version. The in-app restart countdown still works.";
      return;
    }
    if (granted) {
      els.notificationsStatus.className = "pill pill-good";
      els.notificationsStatus.textContent = "Allowed";
      els.notificationsEnableBtn.hidden = true;
      els.notificationsSettingsBtn.hidden = true;
      els.notificationsNote.hidden = true;
    } else {
      els.notificationsStatus.className = "pill pill-warn";
      els.notificationsStatus.textContent = "Not allowed";
      els.notificationsEnableBtn.hidden = !canAsk;
      // Keep a manual route available even after Android stops showing the
      // permission prompt, for example after a permanent denial.
      els.notificationsSettingsBtn.hidden = false;
      els.notificationsNote.hidden = false;
      els.notificationsNote.textContent =
        "The in-app countdown still works. Allow notifications to get a reminder after 60 seconds.";
    }
  }

  function onNotificationPermission(granted) {
    state.notifications.granted = Boolean(granted);
    state.notifications.canAsk = false;
    renderNotificationsUi();
    renderDiagnostics();
    toast(
      granted
        ? "Notifications allowed."
        : "Notifications were not allowed. The in-app countdown still works.",
      granted ? "success" : "",
    );
  }

  window.__ontNotificationResult = onNotificationPermission;


  function syncDeviceFilterButtons() {
    $$(".segment", els.deviceFilters).forEach((segment) => {
      segment.classList.toggle(
        "is-active",
        segment.dataset.filter === state.filter,
      );
    });
  }

  function loadDisplayPreferences() {
    state.filter = readStoredPreference(
      DEVICE_FILTER_STORAGE_KEY,
      DEVICE_FILTERS,
      "all",
    );
    state.sort = readStoredPreference(DEVICE_SORT_STORAGE_KEY, DEVICE_SORTS, "name");
    try {
      state.include5ghz =
        window.localStorage.getItem(FIVE_GHZ_STORAGE_KEY) === "1";
    } catch (error) {
      state.include5ghz = false;
    }
    state.themePreference = themePreference();
    state.theme = resolveTheme(state.themePreference);
    state.wifiStepUp =
      window.localStorage.getItem(WIFI_STEP_UP_STORAGE_KEY) === "1";
    els.deviceSort.value = state.sort;
    syncDeviceFilterButtons();
  }

  function loadAppMetadata() {
    const meta = document.querySelector('meta[name="app-version"]');
    state.appVersion = meta ? meta.getAttribute("content") || "" : "";
    const demoMeta = document.querySelector('meta[name="ont-demo"]');
    state.isDemo =
      (demoMeta && demoMeta.getAttribute("content") === "true") ||
      (nativeMethod("isDemo") &&
        parseNativePayload(window.NativeRouter.isDemo()) === true);
  }

  function loadVerificationTimes() {
    try {
      const stored = JSON.parse(
        window.localStorage.getItem(VERIFICATION_STORAGE_KEY) || "{}",
      );
      if (!stored || typeof stored !== "object" || Array.isArray(stored)) return;
      const times = {};
      for (const [mac, value] of Object.entries(stored)) {
        if (typeof value !== "string" || Number.isNaN(new Date(value).getTime())) {
          continue;
        }
        times[normalizeMac(mac)] = value;
      }
      state.verification = times;
    } catch (error) {
      state.verification = {};
    }
  }

  function saveVerificationTimes() {
    try {
      window.localStorage.setItem(
        VERIFICATION_STORAGE_KEY,
        JSON.stringify(state.verification),
      );
    } catch (error) {
      /* The timestamps are informational. */
    }
  }

  function markFilterVerified(mac) {
    const target = normalizeMac(mac);
    if (!target) return;
    state.verification[target] = new Date().toISOString();
    saveVerificationTimes();
  }

  function clearFilterVerified(mac) {
    const target = normalizeMac(mac);
    if (!target) return;
    delete state.verification[target];
    saveVerificationTimes();
  }

  function relativeTime(value) {
    const stamp = new Date(value).getTime();
    if (Number.isNaN(stamp)) return "";
    const seconds = Math.max(0, Math.round((Date.now() - stamp) / 1000));
    if (seconds < 45) return "just now";
    if (seconds < 3600) {
      const minutes = Math.max(1, Math.round(seconds / 60));
      return `${minutes} min ago`;
    }
    if (seconds < 86400) {
      const hours = Math.max(1, Math.round(seconds / 3600));
      return `${hours} hr${hours === 1 ? "" : "s"} ago`;
    }
    return formatDateTime(value);
  }

  function updateUpdatedLabel() {
    if (!state.updatedAt) {
      els.lastUpdated.textContent = "Not refreshed yet";
      return;
    }
    const seconds = Math.max(0, Math.round((Date.now() - state.updatedAt.getTime()) / 1000));
    if (seconds < 45) {
      els.lastUpdated.textContent = "Updated just now";
    } else if (seconds < 3600) {
      const minutes = Math.max(1, Math.round(seconds / 60));
      els.lastUpdated.textContent = `Updated ${minutes} min ago`;
    } else {
      els.lastUpdated.textContent = `Updated ${state.updatedAt.toLocaleTimeString(undefined, {
        hour: "2-digit",
        minute: "2-digit",
      })}`;
    }
  }

  function setConnection(kind, text) {
    const classes = {
      ok: "pill pill-good",
      busy: "pill pill-neutral",
      error: "pill pill-bad",
    };
    els.connectionPill.className = classes[kind] || classes.busy;
    els.connectionText.textContent = text;
  }

  function showOffline(message) {
    state.offline = true;
    state.offlineMessage = message || "";
    els.offlineText.textContent =
      message || "Auto-refresh is paused until the router responds again.";
    els.offlineBanner.hidden = false;
    setConnection("error", "Offline");
    updateAutoUi();
  }

  function clearOffline() {
    if (!state.offline) return;
    state.offline = false;
    state.offlineMessage = "";
    els.offlineBanner.hidden = true;
    updateAutoUi();
  }

  function setInclude5ghz(enabled) {
    state.include5ghz = Boolean(enabled);
    saveStoredPreference(FIVE_GHZ_STORAGE_KEY, state.include5ghz ? "1" : "0");
    updateFiveGhzUi();
  }

  function updateFiveGhzUi() {
    if (!els.fiveGhzToggle) return;
    els.fiveGhzToggle.checked = state.include5ghz;
    if (!els.fiveGhzStatus) return;
    const required = state.filters ? requiredSsidNames() : [];
    if (state.include5ghz) {
      els.fiveGhzStatus.textContent =
        "5 GHz features are on. Blocking checks every active Wi-Fi network, including 5 GHz.";
    } else if (required.length) {
      els.fiveGhzStatus.textContent = `5 GHz features are off. Blocking checks the global filter and ${required.join(
        ", ",
      )} only.`;
    } else {
      els.fiveGhzStatus.textContent =
        "5 GHz features are off. Blocking checks the global filter and 2.4 GHz networks only.";
    }
  }

  function showAlert(element, message) {
    if (!element) return;
    const paragraph = element.querySelector("p");
    if (paragraph) paragraph.textContent = message;
    element.hidden = false;
  }

  function hideAlert(element) {
    if (element) element.hidden = true;
  }

  function setLoginError(message) {
    els.loginError.textContent = message || "";
    els.loginError.hidden = !message;
  }

  function setLoginNotice(message) {
    const paragraph = els.loginNotice.querySelector("p");
    if (paragraph) paragraph.textContent = message || "";
    els.loginNotice.hidden = !message;
  }

  function setDevicesEmpty(title, body) {
    const heading = els.devicesEmpty.querySelector("h2");
    const paragraph = els.devicesEmpty.querySelector("p");
    if (heading) heading.textContent = title;
    if (paragraph) paragraph.textContent = body;
  }

  function toast(message, kind = "") {
    const sequence = ++state.toastSeq;
    window.clearTimeout(state.toastHideTimer);
    els.toast.textContent = message;
    els.toast.className = "toast" + (kind ? ` is-${kind}` : "");
    els.toast.hidden = false;

    requestAnimationFrame(() => {
      if (state.toastSeq === sequence) els.toast.classList.add("is-visible");
    });

    state.toastHideTimer = window.setTimeout(() => {
      if (state.toastSeq !== sequence) return;
      els.toast.classList.remove("is-visible");
      state.toastHideTimer = window.setTimeout(() => {
        if (state.toastSeq === sequence) els.toast.hidden = true;
      }, 220);
    }, 3600);
  }

  /* ------------------------------------------------------------------ */
  /* Auto-refresh                                                        */
  /* ------------------------------------------------------------------ */

  const AUTO_REFRESH_STORAGE_KEY = "ont-auto-refresh";

  function autoRefreshSeconds(view = state.activeView) {
    const value = AUTO_REFRESH_SECONDS[view];
    return value === undefined ? 30 : value;
  }

  function loadAutoPreference() {
    try {
      const stored = window.localStorage.getItem(AUTO_REFRESH_STORAGE_KEY);
      if (stored === "0") state.autoRefresh = false;
      if (stored === "1") state.autoRefresh = true;
    } catch (error) {
      /* Storage can be unavailable; keep the default. */
    }
  }

  function saveAutoPreference() {
    try {
      window.localStorage.setItem(
        AUTO_REFRESH_STORAGE_KEY,
        state.autoRefresh ? "1" : "0",
      );
    } catch (error) {
      /* Not important. */
    }
  }

  function wifiSaveInFlight() {
    return Boolean(els.wifiList.querySelector('.wifi-form[data-saving="true"]'));
  }

  function wifiInteraction() {
    const forms = $$(".wifi-form", els.wifiList);
    for (const form of forms) {
      if (form.dataset.saving === "true") return "saving";
      if (form.contains(document.activeElement)) return "editing";
      const ssid = form.elements.ssid;
      const password = form.elements.password;
      if (ssid && ssid.value !== ssid.defaultValue) return "editing";
      if (password && password.value) return "editing";
    }

    const facts = $$("[data-password-fact]", els.wifiList);
    for (const fact of facts) {
      if (fact.dataset.revealing === "true") return "checking";
      if (fact.dataset.revealed === "true") return "revealed";
    }
    return "";
  }

  function autoStatusText() {
    if (!state.autoRefresh) {
      return { short: "Auto off", long: "Auto-refresh is off" };
    }
    if (state.offline) {
      return {
        short: "Auto paused · offline",
        long: "Auto-refresh is paused until the router responds again",
      };
    }
    if (document.hidden) {
      return {
        short: "Auto paused",
        long: "Auto-refresh is paused while this tab is hidden",
      };
    }
    if (wifiSaveInFlight()) {
      return {
        short: "Auto paused · saving",
        long: "Auto-refresh is paused while Wi-Fi settings are saving",
      };
    }
    if (state.activeView === "wifi") {
      const interaction = wifiInteraction();
      if (interaction === "editing") {
        return {
          short: "Auto paused · editing",
          long: "Auto-refresh is paused while you edit Wi-Fi settings",
        };
      }
      if (interaction === "checking") {
        return {
          short: "Auto paused · checking",
          long: "Auto-refresh is paused while checking the Wi-Fi password",
        };
      }
      if (interaction === "revealed") {
        return {
          short: "Auto paused · password shown",
          long: "Auto-refresh is paused while a Wi-Fi password is visible",
        };
      }
    }
    if (state.activeView === "settings") {
      return {
        short: "Auto · settings",
        long: "Settings do not refresh automatically",
      };
    }
    if (state.loading) {
      return { short: "Refreshing…", long: "Refreshing this page" };
    }
    const remaining = Math.max(0, Math.ceil((state.autoDeadline - Date.now()) / 1000));
    return {
      short: `Auto · ${remaining}s`,
      long: `Auto-refresh is on: this page updates every ${autoRefreshSeconds()} seconds`,
    };
  }

  function updateAutoUi() {
    const status = autoStatusText();
    els.autoRefreshStatus.textContent = status.short;
    els.autoRefreshStatus.classList.toggle("is-active", state.autoRefresh);
    els.autoRefreshBtn.classList.toggle("is-on", state.autoRefresh);
    els.autoRefreshBtn.setAttribute(
      "aria-pressed",
      state.autoRefresh ? "true" : "false",
    );
    els.autoRefreshBtn.setAttribute(
      "aria-label",
      state.autoRefresh
        ? `${status.long}. Click to pause.`
        : "Auto-refresh is off. Click to turn it on.",
    );
    els.autoRefreshBtn.title = els.autoRefreshBtn.getAttribute("aria-label");
  }

  function resetAutoDeadline() {
    const seconds = autoRefreshSeconds();
    state.autoDeadline = seconds > 0 ? Date.now() + seconds * 1000 : 0;
    updateAutoUi();
  }

  function autoTick() {
    if (!state.authenticated) {
      updateAutoUi();
      return;
    }
    if (
      !state.autoRefresh ||
      state.offline ||
      document.hidden ||
      state.loading ||
      wifiSaveInFlight() ||
      state.activeView === "settings"
    ) {
      updateAutoUi();
      return;
    }
    if (state.activeView === "wifi" && wifiInteraction()) {
      // The refresh itself is skipped while the forms are busy. Check again
      // shortly so auto-refresh resumes when the user is done.
      if (state.autoDeadline <= Date.now()) {
        state.autoDeadline = Date.now() + 3000;
      }
      updateAutoUi();
      return;
    }
    if (Date.now() >= state.autoDeadline) {
      refreshView(state.activeView, { auto: true });
      return;
    }
    updateAutoUi();
  }

  /* ------------------------------------------------------------------ */
  /* View switching                                                      */
  /* ------------------------------------------------------------------ */

  function viewFromHash() {
    const raw = window.location.hash.replace(/^#/, "");
    const hash = VIEW_ALIASES[raw] || raw;
    return VIEWS.includes(hash) ? hash : "devices";
  }

  function setView(view, { scroll = false } = {}) {
    const requested = VIEW_ALIASES[view] || view;
    const target = VIEWS.includes(requested) ? requested : "devices";
    state.activeView = target;

    $$("[data-view-panel]").forEach((panel) => {
      panel.hidden = panel.dataset.viewPanel !== target;
    });

    $$(".tab").forEach((tab) => {
      const active = tab.dataset.view === target;
      tab.classList.toggle("is-active", active);
      if (active) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    });

    const titles = {
      devices: "Connected devices",
      wifi: "Wi-Fi networks",
      router: "Router",
      settings: "Settings",
    };
    document.title = `${titles[target]} · ONT Dashboard`;
    if (target === "router") {
      updateFiveGhzUi();
      renderRouterFromState();
    }
    if (target === "wifi") renderWifi();
    if (target === "settings") renderSettings();

    if (state.authenticated) {
      const last = state.viewUpdatedAt[target] || 0;
      if (
        target !== "settings" &&
        state.overview &&
        Date.now() - last > autoRefreshSeconds(target) * 1000
      ) {
        refreshView(target, { auto: true });
      } else {
        resetAutoDeadline();
      }
    } else {
      updateAutoUi();
    }

    if (scroll) window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function showLogin(message = "") {
    state.authenticated = false;
    state.session = null;
    state.overview = null;
    state.devices = [];
    state.wifi = [];
    state.filters = null;
    state.updatedAt = null;
    state.csrf = "";
    state.loading = false;
    state.query = "";
    state.viewUpdatedAt = {};
    state.autoDeadline = 0;
    state.autoErrorShown = false;
    state.dialog = null;
    state.dialogBusy = false;
    state.offline = false;
    state.offlineMessage = "";
    state.pullStartY = null;
    state.pullDistance = 0;
    state.wifiUnlockedUntil = 0;
    cancelBackgroundRelock();
    els.offlineBanner.hidden = true;
    els.pullIndicator.hidden = true;
    els.wifiHiddenNote.hidden = true;

    els.deviceDialog.hidden = true;
    els.deviceDialogTarget.innerHTML = "";
    els.deviceRenameBox.hidden = true;
    els.deviceRenameInput.value = "";
    els.filterConfirmCheck.checked = false;
    els.blockedSection.hidden = true;
    els.filterNotice.hidden = true;
    els.devicesList.innerHTML = "";
    els.routerAddressDialog.hidden = true;
    els.appDataDialog.hidden = true;

    els.deviceSearch.value = "";
    els.deviceSort.value = state.sort;
    syncDeviceFilterButtons();

    els.appView.hidden = true;
    els.loginView.hidden = false;
    try {
      window.scrollTo(0, 0);
    } catch (error) {
      /* Scrolling is cosmetic. */
    }
    document.title = "Sign in · ONT Dashboard";
    els.lastUpdated.textContent = "Not refreshed yet";
    setConnection("busy", "Not connected");
    setLoginBusy(false);
    setLoginNotice("");
    setLoginError(message);
    setRestartWarning(false);
    hideLoginProgress();
    refreshVaultStatus();
    updateAutoUi();
  }

  function showApp() {
    els.loginView.hidden = true;
    els.appView.hidden = false;
    setConnection("busy", "Syncing");
    setLoginNotice("");
    setLoginError("");
    refreshVaultStatus();
    refreshNotificationStatus();
    updateAutoUi();
  }

  function clearLoginProgressTimers() {
    window.clearTimeout(state.loginSlowTimer);
    state.loginSlowTimer = 0;
    state.loginStepTimers.forEach((timer) => window.clearTimeout(timer));
    state.loginStepTimers = [];
  }

  function setLoginStep(step, status) {
    const item = els.loginProgress.querySelector(`[data-login-step="${step}"]`);
    if (!item) return;
    item.classList.toggle("is-active", status === "active");
    item.classList.toggle("is-done", status === "done");
    item.classList.toggle("is-error", status === "error");
  }

  function resetLoginSteps() {
    ["contact", "signin", "load"].forEach((step) =>
      setLoginStep(step, "waiting"),
    );
  }

  function showLoginProgress() {
    clearLoginProgressTimers();
    resetLoginSteps();
    els.loginProgress.hidden = false;
    els.loginProgressHint.hidden = true;
    els.loginProgressTitle.textContent = "Connecting to router…";
    els.loginForm.hidden = true;
    setLoginStep("contact", "active");
    state.loginSlowTimer = window.setTimeout(() => {
      if (els.loginProgress.hidden) return;
      els.loginProgressHint.hidden = false;
      els.loginProgressTitle.textContent = "Waiting for the router…";
    }, 6000);
  }

  function hideLoginProgress() {
    clearLoginProgressTimers();
    if (!els.loginProgress) return;
    els.loginProgress.hidden = true;
    els.loginProgressHint.hidden = true;
    els.loginForm.hidden = false;
    resetLoginSteps();
  }

  async function finishLoginProgress() {
    clearLoginProgressTimers();
    setLoginStep("contact", "done");
    setLoginStep("signin", "done");
    setLoginStep("load", "done");
    els.loginProgressTitle.textContent = "Dashboard ready.";
    await wait(320);
    hideLoginProgress();
  }

  function setLoginBusy(busy) {
    state.loginBusy = busy;
    els.loginBtn.disabled = busy;
    const label = els.loginBtn.querySelector(".btn-label");
    const spinner = els.loginBtn.querySelector(".btn-spinner");
    if (label) label.textContent = busy ? "Connecting…" : "Connect to router";
    if (spinner) spinner.hidden = !busy;
    if (!busy) {
      els.loginForm.hidden = false;
    }
  }

  function resetLoginFields() {
    els.loginPassword.value = "";
    const reveal = els.loginView.querySelector(".reveal-btn");
    const input = els.loginPassword;
    if (input) input.type = "password";
    if (reveal) {
      reveal.setAttribute("aria-pressed", "false");
      reveal.setAttribute("aria-label", "Show password");
    }
  }

  /* ------------------------------------------------------------------ */
  /* Overview loading and rendering                                      */
  /* ------------------------------------------------------------------ */

  function setRefreshBusy(busy) {
    els.refreshBtn.classList.toggle("is-busy", busy);
    els.refreshBtn.disabled = busy;
  }

  async function loadOverview() {
    if (state.loading || !state.authenticated) return;
    state.loading = true;
    setRefreshBusy(true);
    setConnection("busy", "Syncing");

    try {
      const data = await api("/api/overview");
      state.overview = data;
      state.devices = Array.isArray(data.devices) ? data.devices : [];
      state.wifi = Array.isArray(data.wifi) ? data.wifi : [];
      state.filters = data.filters || null;
      state.session = data.session || state.session;
      state.updatedAt = data.fetched_at ? new Date(data.fetched_at) : new Date();

      const now = Date.now();
      state.viewUpdatedAt = { devices: now, wifi: now, router: now };
      state.autoErrorShown = false;

      clearOffline();
      renderOverview(data);

      hideAlert(els.devicesError);
      hideAlert(els.wifiError);
      hideAlert(els.routerError);
      setConnection("ok", "Connected");
    } catch (error) {
      if (error.handled) return;
      showOffline(error.message);
      showAlert(els.devicesError, error.message);
      showAlert(els.wifiError, error.message);
      showAlert(els.routerError, error.message);
      toast(error.message, "error");
      state.autoErrorShown = true;

      if (!state.devices.length) {
        els.devicesList.innerHTML = "";
        setDevicesEmpty(
          "Could not load devices",
          "Check the connection to the router, then tap refresh.",
        );
        els.devicesEmpty.hidden = false;
        els.devicesSubtitle.textContent = "Could not load the device list.";
      }
      if (!state.wifi.length) els.wifiList.innerHTML = "";
    } finally {
      state.loading = false;
      setRefreshBusy(false);
      updateUpdatedLabel();
      if (state.authenticated && state.activeView) resetAutoDeadline();
      else updateAutoUi();
    }
  }

  function alertForView(view) {
    if (view === "wifi") return els.wifiError;
    if (view === "router") return els.routerError;
    return els.devicesError;
  }

  function refreshCurrentView() {
    if (!state.authenticated) return;
    if (state.activeView === "settings") {
      refreshVaultStatus();
      refreshNotificationStatus();
      loadRouterSuggestion(true);
      renderSettings();
      toast("Settings refreshed.", "success");
      return;
    }
    refreshView(state.activeView);
  }

  async function refreshView(view, { auto = false } = {}) {
    if (state.loading || !state.authenticated) return;
    const target = VIEWS.includes(view) ? view : "devices";

    if (wifiSaveInFlight()) {
      if (!auto) toast("Wait for the Wi-Fi save to finish before refreshing.");
      else resetAutoDeadline();
      return;
    }

    if (target === "wifi") {
      const interaction = wifiInteraction();
      if (interaction) {
        if (!auto) {
          const message =
            interaction === "saving"
              ? "Wait for the Wi-Fi save to finish before refreshing."
              : interaction === "editing"
                ? "Finish or leave the Wi-Fi form before refreshing."
                : interaction === "checking"
                  ? "Wait for the password check to finish."
                  : "Hide the Wi-Fi password before refreshing.";
          toast(message);
        }
        if (auto) resetAutoDeadline();
        return;
      }
    }

    state.loading = true;
    setRefreshBusy(true);
    if (!auto) setConnection("busy", "Syncing");

    try {
      const data = await api(VIEW_ENDPOINTS[target]);

      if (target === "devices") {
        state.devices = Array.isArray(data.devices) ? data.devices : [];
        if (data.filters) {
          state.filters = data.filters;
          if (state.overview) state.overview.filters = data.filters;
        }
        if (state.overview) {
          state.overview.devices = state.devices;
          state.overview.counts = data.counts || {};
        }
        renderCounts(data.counts || {});
        renderDevices();
      } else if (target === "wifi") {
        state.wifi = Array.isArray(data.wifi) ? data.wifi : [];
        if (state.overview) state.overview.wifi = state.wifi;
        renderWifi();
      } else {
        if (state.overview) {
          state.overview.system = data.system || {};
          if (data.session) state.overview.session = data.session;
        }
        if (data.session) state.session = data.session;
        renderRouter({
          system: data.system || {},
          session: data.session || state.session || {},
        });
        renderSession(data.session || state.session || {});
      }

      state.viewUpdatedAt[target] = Date.now();
      state.updatedAt = data.fetched_at ? new Date(data.fetched_at) : new Date();
      state.autoErrorShown = false;
      clearOffline();
      hideAlert(alertForView(target));
      setConnection("ok", "Connected");
    } catch (error) {
      if (error.handled) return;
      showOffline(error.message);
      showAlert(alertForView(target), error.message);
      if (!auto || !state.autoErrorShown) {
        toast(error.message, "error");
        state.autoErrorShown = true;
      }
    } finally {
      state.loading = false;
      setRefreshBusy(false);
      updateUpdatedLabel();
      if (state.authenticated && state.activeView === target) resetAutoDeadline();
      else updateAutoUi();
    }
  }

  function renderCounts(counts = state.overview ? state.overview.counts || {} : {}) {
    els.statOnline.textContent = displayValue(counts.online);
    els.statWifi.textContent = displayValue(counts.wifi);
    els.statEthernet.textContent = displayValue(counts.ethernet);

    const online = Number(counts.online) || 0;
    els.devicesTabBadge.textContent = String(online);
    els.devicesTabBadge.hidden = online === 0;
  }

  /* ------------------------------------------------------------------ */
  /* MAC filters and device blocking                                     */
  /* ------------------------------------------------------------------ */

  function filtersPresent() {
    const filters = state.filters;
    return Boolean(
      filters &&
        filters.global &&
        filters.wlan &&
        filters.global.present !== false &&
        filters.wlan.present !== false,
    );
  }

  function filtersBlacklist() {
    const filters = state.filters;
    return Boolean(
      filters &&
        filters.global &&
        filters.wlan &&
        filters.global.mode === "blacklist" &&
        filters.wlan.mode === "blacklist",
    );
  }

  function filtersEnabled() {
    const filters = state.filters;
    return Boolean(
      filters &&
        filters.global &&
        filters.wlan &&
        filters.global.enabled === true &&
        filters.wlan.enabled === true,
    );
  }

  function canBlockDevices() {
    return filtersPresent() && filtersBlacklist();
  }

  function is5ghzBand(band) {
    return String(band || "")
      .replace(/\s+/g, "")
      .toLowerCase()
      .startsWith("5");
  }

  function is5ghzNetwork(network) {
    if (!network) return false;
    if (network.band_key === "5g") return true;
    return is5ghzBand(network.band);
  }

  function allActiveSsidNames() {
    const wlan = state.filters ? state.filters.wlan : null;
    if (!wlan || !Array.isArray(wlan.ssids)) return [];
    return wlan.ssids
      .map((item) => String(item && item.name ? item.name : ""))
      .filter(Boolean);
  }

  function requiredSsidNames() {
    const wlan = state.filters ? state.filters.wlan : null;
    if (!wlan || !Array.isArray(wlan.ssids)) return [];
    if (state.include5ghz) return allActiveSsidNames();
    return wlan.ssids
      .filter((item) => item && item.name && !is5ghzBand(item.band))
      .map((item) => String(item.name));
  }

  function activeSsidNames() {
    return requiredSsidNames();
  }

  function routerMacAddress() {
    const system = state.overview ? state.overview.system || {} : {};
    const device = system.device || {};
    return normalizeMac(device.mac);
  }

  function findDeviceByMac(mac) {
    const target = normalizeMac(mac);
    if (!target) return null;
    return (
      state.devices.find(
        (device) => normalizeMac(device.mac) === target,
      ) || null
    );
  }

  function deviceLabel(mac) {
    const target = normalizeMac(mac);
    const alias = state.aliases[target];
    if (alias) return alias;
    const device = findDeviceByMac(target);
    const name = device ? device.name || device.hostname : "";
    return name || "Blocked device";
  }

  function blockedInfo(mac) {
    const filters = state.filters;
    const target = normalizeMac(mac);
    if (!filters || !target) return null;

    const globalEntries = Array.isArray(filters.global && filters.global.entries)
      ? filters.global.entries
      : [];
    const wlanEntries = Array.isArray(filters.wlan && filters.wlan.entries)
      ? filters.wlan.entries
      : [];
    const globalEntry = globalEntries.find(
      (entry) => normalizeMac(entry.mac) === target,
    );
    const wifiEntries = wlanEntries.filter(
      (entry) => normalizeMac(entry.mac) === target,
    );
    if (!globalEntry && !wifiEntries.length) return null;

    const wifiSsids = [];
    for (const entry of wifiEntries) {
      const name = String(entry && entry.ssid ? entry.ssid : "");
      if (name && !wifiSsids.includes(name)) wifiSsids.push(name);
    }
    const required = requiredSsidNames();
    const missing = required.filter((name) => !wifiSsids.includes(name));
    const covered = (globalEntry ? 1 : 0) + required.filter((name) => wifiSsids.includes(name)).length;
    return {
      mac: target,
      global: Boolean(globalEntry),
      ssids: wifiSsids,
      missing,
      covered,
      total: 1 + required.length,
      lastVerified: state.verification[target] || "",
      repairNeeded:
        filtersEnabled() &&
        filtersBlacklist() &&
        (!globalEntry || missing.length > 0),
      active:
        filtersEnabled() && filtersBlacklist() && Boolean(globalEntry) && missing.length === 0,
    };
  }

  function trackedBlockedDevices() {
    if (!state.filters || !filtersBlacklist()) return [];
    const macs = [];
    const add = (mac) => {
      const target = normalizeMac(mac);
      if (target && !macs.includes(target)) macs.push(target);
    };
    const globalEntries = Array.isArray(state.filters.global.entries)
      ? state.filters.global.entries
      : [];
    const wlanEntries = Array.isArray(state.filters.wlan.entries)
      ? state.filters.wlan.entries
      : [];
    globalEntries.forEach((entry) => add(entry.mac));
    wlanEntries.forEach((entry) => add(entry.mac));
    return macs
      .map((mac) => ({ mac, info: blockedInfo(mac), name: deviceLabel(mac) }))
      .filter((item) => item.info)
      .sort((left, right) => left.name.localeCompare(right.name));
  }

  function filterWarning() {
    if (!state.filters) return "";
    if (!filtersPresent()) {
      return "This router did not expose both MAC filter pages, so device blocking is unavailable.";
    }
    if (!filtersBlacklist()) {
      return "MAC filtering is in whitelist mode. Blocking is unavailable until both filters are switched to blacklist mode in the router settings.";
    }
    if (!filtersEnabled()) {
      return "MAC filtering is off. The first block will turn on the global and Wi-Fi MAC filters in blacklist mode.";
    }
    return "";
  }

  function renderFilterNotice() {
    const message = filterWarning();
    const paragraph = els.filterNotice.querySelector("p");
    if (paragraph) paragraph.textContent = message;
    els.filterNotice.hidden = !message;
  }

  function blockedStatus(info) {
    if (!filtersEnabled()) {
      return '<span class="pill pill-warn">Filters off</span>';
    }
    if (info.active) {
      return '<span class="pill pill-bad">Blocked</span>';
    }
    return '<span class="pill pill-warn">Partial</span>';
  }

  function blockedRow(item) {
    const info = item.info;
    const sources = [];
    if (info.global) sources.push("Global filter");
    info.ssids.forEach((ssid) => sources.push(`Wi-Fi ${ssid}`));
    if (info.missing.length) {
      sources.push(`Missing ${info.missing.join(", ")}`);
    }
    const coverage = `${info.covered}/${info.total} filters`;
    const verifiedText = info.lastVerified
      ? `Verified ${relativeTime(info.lastVerified)}`
      : "Not verified by this app yet";
    const repair = info.repairNeeded
      ? `<button class="btn btn-secondary btn-sm" type="button" data-repair-device data-mac="${escapeHtml(
          item.mac,
        )}" data-name="${escapeHtml(item.name)}">Repair</button>`
      : "";

    return `
      <article class="blocked-row" data-mac="${escapeHtml(item.mac)}">
        <span class="blocked-avatar" aria-hidden="true">
          <svg class="icon"><use href="#icon-block"></use></svg>
        </span>
        <div class="blocked-body">
          <div class="blocked-title-row">
            <h3 class="blocked-name">${escapeHtml(item.name)}</h3>
            ${blockedStatus(info)}
          </div>
          <p class="blocked-sub mono">${escapeHtml(item.mac)}</p>
          <p class="blocked-sources">${escapeHtml(sources.join(" · "))}</p>
          <p class="blocked-coverage">
            <span class="coverage-pill${info.missing.length ? " is-partial" : ""}">${escapeHtml(
              coverage,
            )}</span>
            <span>${escapeHtml(verifiedText)}</span>
          </p>
        </div>
        <div class="blocked-actions">
          <button class="icon-btn blocked-rename" type="button" data-rename-mac="${escapeHtml(
            item.mac,
          )}" aria-label="Edit label for ${escapeHtml(item.name)}" title="Edit local label">
            <svg class="icon" aria-hidden="true"><use href="#icon-edit"></use></svg>
          </button>
          ${repair}
          <button class="btn btn-secondary btn-sm" type="button" data-unblock-device data-mac="${escapeHtml(
            item.mac,
          )}" data-name="${escapeHtml(item.name)}">Unblock</button>
        </div>
      </article>`;
  }

  function renderBlockedDevices() {
    const tracked = trackedBlockedDevices();
    if (!tracked.length) {
      els.blockedSection.hidden = true;
      els.blockedList.innerHTML = "";
      return;
    }

    els.blockedSection.hidden = false;
    els.blockedCount.textContent = String(tracked.length);
    els.blockedList.innerHTML = tracked.map(blockedRow).join("");

    if (filtersEnabled()) {
      els.blockedStatePill.className = "pill pill-good";
      els.blockedStatePill.textContent = "Filters on";
      els.blockedSubtitle.textContent = state.include5ghz
        ? "Stored in both router filters. Coverage includes every active Wi-Fi network."
        : "Stored in both router filters. Coverage uses 2.4 GHz Wi-Fi only; Unblock still clears 5 GHz rows.";
    } else {
      els.blockedStatePill.className = "pill pill-warn";
      els.blockedStatePill.textContent = "Filters off";
      els.blockedSubtitle.textContent =
        "These entries are stored in the router filters but are not active while filtering is off.";
    }
  }

  function renderFilters() {
    renderFilterNotice();
    renderBlockedDevices();
    updateFiveGhzUi();
  }

  function renderOverview(data) {
    const system = data.system || {};
    const device = system.device || {};
    const counts = data.counts || {};
    const session = data.session || state.session || {};

    if (device.model) els.headerModel.textContent = device.model;

    renderCounts(counts);
    renderDevices();
    renderWifi();
    renderRouter(data);
    renderSession(session);
    updateUpdatedLabel();
  }

  /* ------------------------------------------------------------------ */
  /* Devices                                                             */
  /* ------------------------------------------------------------------ */

  function deviceIcon(device) {
    const text = `${device.os || ""} ${device.device_type || ""} ${
      device.hostname || ""
    } ${device.name || ""}`.toLowerCase();

    if (/iphone|android|phone|ipad|tablet|mobile/.test(text)) return "phone";
    if (/windows|macbook|imac|laptop|desktop|notebook|pc\b/.test(text)) return "laptop";
    if (device.connection === "Ethernet") return "ethernet";
    return "devices";
  }

  function deviceCard(device) {
    const online = Boolean(device.online);
    const mac = normalizeMac(device.mac);
    const alias = state.aliases[mac];
    const name = alias || device.name || device.hostname || "Unknown device";
    const connection = device.connection || "Other";
    const subtitleParts = [device.os, connection];
    if (device.connection === "Wi-Fi" && device.wifi_mode) {
      subtitleParts.push(device.wifi_mode);
    }

    const meta = [];
    if (device.ip) {
      meta.push(
        `<button class="meta-chip mono" type="button" data-copy="${escapeHtml(
          device.ip,
        )}" title="Tap to copy IP address"><svg class="icon" aria-hidden="true"><use href="#icon-copy"></use></svg>${escapeHtml(
          device.ip,
        )}</button>`,
      );
    }
    if (device.mac) {
      meta.push(
        `<button class="meta-chip mono" type="button" data-copy="${escapeHtml(
          device.mac,
        )}" title="Tap to copy MAC address"><svg class="icon" aria-hidden="true"><use href="#icon-copy"></use></svg>${escapeHtml(
          device.mac,
        )}</button>`,
      );
    }

    let action = "";
    const blocked = mac ? blockedInfo(mac) : null;
    if (blocked && canBlockDevices()) {
      action = `<button class="btn btn-secondary btn-sm" type="button" data-unblock-device data-mac="${escapeHtml(
        mac,
      )}" data-name="${escapeHtml(name)}">Unblock</button>`;
    } else if (!blocked && mac && canBlockDevices()) {
      const routerMac = routerMacAddress();
      if (device.is_self) {
        action = '<span class="device-note">This device</span>';
      } else if (!routerMac || mac !== routerMac) {
        action = `<button class="btn btn-secondary btn-sm block-btn" type="button" data-block-device data-mac="${escapeHtml(
          mac,
        )}" data-name="${escapeHtml(name)}">Block</button>`;
      }
    }

    return `
      <article class="device-card" data-online="${online ? "true" : "false"}">
        <span class="device-avatar" data-connection="${escapeHtml(
          connection,
        )}" aria-hidden="true">
          <svg class="icon"><use href="#icon-${deviceIcon(device)}"></use></svg>
        </span>
        <div class="device-body">
          <div class="device-title-row">
            <h2 class="device-name" title="${escapeHtml(name)}">${escapeHtml(name)}</h2>
            <span class="status-pill" data-online="${online ? "true" : "false"}">
              <span class="dot" aria-hidden="true"></span>${online ? "Online" : "Offline"}
            </span>
          </div>
          <p class="device-sub">${escapeHtml(subtitleParts.filter(Boolean).join(" · "))}</p>
          ${meta.length ? `<div class="device-meta">${meta.join("")}</div>` : ""}
          ${action ? `<div class="device-actions">${action}</div>` : ""}
        </div>
      </article>`;
  }

  function sortedDevices() {
    const devices = state.devices.slice();
    const label = (device) =>
      state.aliases[normalizeMac(device.mac)] ||
      device.name ||
      device.hostname ||
      "";
    if (state.sort === "status") {
      devices.sort((left, right) => {
        if (Boolean(left.online) !== Boolean(right.online)) {
          return left.online ? -1 : 1;
        }
        return label(left).localeCompare(label(right));
      });
    } else if (state.sort === "connection") {
      devices.sort((left, right) => {
        const leftConnection = String(left.connection || "");
        const rightConnection = String(right.connection || "");
        if (leftConnection !== rightConnection) {
          return leftConnection.localeCompare(rightConnection);
        }
        return label(left).localeCompare(label(right));
      });
    } else {
      devices.sort((left, right) => label(left).localeCompare(label(right)));
    }
    return devices;
  }

  function renderDevices() {
    const query = state.query;
    const filtered = sortedDevices().filter((device) => {
      if (state.filter === "online" && !device.online) return false;
      if (state.filter === "wifi" && device.connection !== "Wi-Fi") return false;
      if (state.filter === "ethernet" && device.connection !== "Ethernet") return false;
      if (!query) return true;

      const haystack = [
        device.name,
        device.hostname,
        device.alias,
        state.aliases[normalizeMac(device.mac)],
        device.ip,
        device.mac,
        device.os,
        device.connection,
        device.device_type,
        device.wifi_mode,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });

    els.devicesList.innerHTML = filtered.map(deviceCard).join("");
    els.devicesList.hidden = filtered.length === 0;
    els.devicesEmpty.hidden = filtered.length !== 0;
    renderFilters();

    if (filtered.length === 0) {
      if (!state.devices.length) {
        setDevicesEmpty(
          "No devices connected",
          "The router is not reporting any connected devices right now.",
        );
      } else {
        setDevicesEmpty(
          "No matching devices",
          "Try a different search term or filter.",
        );
      }
    }

    const counts = state.overview ? state.overview.counts || {} : {};
    if (state.devices.length) {
      const total = Number.isFinite(Number(counts.total))
        ? Number(counts.total)
        : state.devices.length;
      const online = Number.isFinite(Number(counts.online))
        ? Number(counts.online)
        : state.devices.filter((device) => device.online).length;
      let subtitle = `${total} device${total === 1 ? "" : "s"} · ${online} online`;
      if (filtered.length !== state.devices.length) {
        subtitle += ` · ${filtered.length} shown`;
      }
      els.devicesSubtitle.textContent = subtitle;
    } else if (state.overview) {
      els.devicesSubtitle.textContent = "The router is not reporting any connected devices.";
    }
  }

  /* ------------------------------------------------------------------ */
  /* Block / unblock dialog                                              */
  /* ------------------------------------------------------------------ */

  function setDialogAlert(element, message) {
    if (!element) return;
    const paragraph = element.querySelector("p");
    if (paragraph) paragraph.textContent = message || "";
    element.hidden = !message;
  }

  function setDialogBusy(busy) {
    state.dialogBusy = busy;
    els.deviceDialogCancel.disabled = busy;
    els.filterConfirmCheck.disabled = busy;
    $$("[data-dialog-close]", els.deviceDialog).forEach((button) => {
      button.disabled = busy;
    });

    const mode = state.dialog ? state.dialog.mode : "block";
    const label = busy
      ? mode === "block"
        ? "Blocking…"
        : mode === "repair"
          ? "Repairing…"
          : mode === "unblock"
            ? "Unblocking…"
            : "Saving…"
      : mode === "block"
        ? "Block device"
        : mode === "repair"
          ? "Repair block"
          : mode === "unblock"
            ? "Unblock device"
            : "Save label";
    els.deviceDialogConfirm.textContent = label;

    if (busy) {
      els.deviceDialogConfirm.disabled = true;
    } else if (
      mode === "block" &&
      !els.filterConfirmBox.hidden &&
      !els.filterConfirmCheck.checked
    ) {
      els.deviceDialogConfirm.disabled = true;
    } else {
      els.deviceDialogConfirm.disabled = false;
    }
  }

  function openDeviceDialog(mode, mac, name) {
    if (state.dialogBusy) return;
    const target = normalizeMac(mac);
    if (!target) return;
    if (!canBlockDevices()) {
      toast(filterWarning() || "Device blocking is not available.", "error");
      return;
    }

    const label = name || deviceLabel(target);
    const action = mode === "block" ? "block" : mode === "repair" ? "repair" : "unblock";
    const blocking = action === "block";
    const repairing = action === "repair";
    const filtersOff = !filtersEnabled();
    const scope = state.include5ghz
      ? "every active Wi-Fi network (including 5 GHz)"
      : "each 2.4 GHz Wi-Fi network";
    state.dialog = {
      mode: action,
      mac: target,
      name: label,
      trigger: document.activeElement,
    };

    els.deviceDialogIcon.setAttribute(
      "href",
      blocking ? "#icon-block" : repairing ? "#icon-refresh" : "#icon-unlock",
    );
    els.deviceDialogEyebrow.textContent = "Access control";
    els.deviceDialogTitle.textContent = blocking
      ? `Block ${label}?`
      : repairing
        ? `Repair the block for ${label}?`
        : `Unblock ${label}?`;
    els.deviceDialogBody.textContent = blocking
      ? `The router will add this device's MAC address to the global MAC filter and to ${scope}. The device loses internet access until you unblock it here or in the router settings. There is no timer and no automatic unblock.`
      : repairing
        ? `The router will add only the global or Wi-Fi filter rows that are missing for ${scope}. It will not remove an entry, change filter mode, or unblock any device.`
        : "The router will remove this device's MAC address from both MAC filters. The filters stay on, so other blocked devices remain blocked.";
    els.deviceDialogTarget.innerHTML = `
      <span class="dialog-target-icon" aria-hidden="true">
        <svg class="icon"><use href="#icon-${blocking ? "block" : repairing ? "refresh" : "unlock"}"></use></svg>
      </span>
      <span class="dialog-target-copy">
        <strong>${escapeHtml(label)}</strong>
        <span class="mono">${escapeHtml(target)}</span>
      </span>`;

    els.deviceRenameBox.hidden = true;
    els.filterConfirmBox.hidden = !(blocking && filtersOff);
    els.filterConfirmCheck.checked = false;
    els.deviceDialogConfirm.className = blocking
      ? "btn btn-danger"
      : "btn btn-primary";
    setDialogAlert(els.deviceDialogWarning, "");
    setDialogAlert(els.deviceDialogError, "");
    els.deviceDialog.hidden = false;
    setDialogBusy(false);
    if (blocking && filtersOff) {
      els.filterConfirmCheck.focus();
    } else {
      els.deviceDialogConfirm.focus();
    }
  }

  function openRenameDialog(mac, name) {
    if (state.dialogBusy) return;
    const target = normalizeMac(mac);
    if (!target) return;

    const device = findDeviceByMac(target);
    const current =
      state.aliases[target] ||
      (device && (device.name || device.hostname)) ||
      (name && name !== "Blocked device" ? name : "");

    state.dialog = {
      mode: "rename",
      mac: target,
      name: name || deviceLabel(target),
      trigger: document.activeElement,
    };

    els.deviceDialogIcon.setAttribute("href", "#icon-edit");
    els.deviceDialogEyebrow.textContent = "Local label";
    els.deviceDialogTitle.textContent = "Rename this device?";
    els.deviceDialogBody.textContent =
      "This label is stored only on this phone. It does not change the router, the device's hostname, or how the filter identifies it.";
    els.deviceDialogTarget.innerHTML = `
      <span class="dialog-target-icon" aria-hidden="true">
        <svg class="icon"><use href="#icon-edit"></use></svg>
      </span>
      <span class="dialog-target-copy">
        <strong>${escapeHtml(state.dialog.name)}</strong>
        <span class="mono">${escapeHtml(target)}</span>
      </span>`;

    els.deviceRenameBox.hidden = false;
    els.deviceRenameInput.value = current;
    els.filterConfirmBox.hidden = true;
    els.filterConfirmCheck.checked = false;
    els.deviceDialogConfirm.className = "btn btn-primary";
    setDialogAlert(els.deviceDialogWarning, "");
    setDialogAlert(els.deviceDialogError, "");
    els.deviceDialog.hidden = false;
    setDialogBusy(false);
    els.deviceRenameInput.focus();
    els.deviceRenameInput.select();
  }

  function closeDeviceDialog() {
    if (state.dialogBusy) return;
    const trigger = state.dialog ? state.dialog.trigger : null;
    state.dialog = null;
    els.deviceDialog.hidden = true;
    els.deviceDialogTarget.innerHTML = "";
    els.deviceRenameBox.hidden = true;
    els.deviceRenameInput.value = "";
    setDialogAlert(els.deviceDialogWarning, "");
    setDialogAlert(els.deviceDialogError, "");
    if (trigger && document.contains(trigger) && typeof trigger.focus === "function") {
      trigger.focus();
    }
  }

  async function confirmDeviceDialog() {
    if (!state.dialog || state.dialogBusy) return;
    const mode = state.dialog.mode;
    const mac = state.dialog.mac;
    const name = state.dialog.name;

    if (mode === "rename") {
      const value = els.deviceRenameInput.value;
      setDeviceAlias(mac, value);
      closeDeviceDialog();
      renderDevices();
      toast(
        String(value || "").trim()
          ? "Local label saved."
          : "Local label removed.",
        "success",
      );
      return;
    }

    const needsFilterConfirmation =
      mode === "block" && !els.filterConfirmBox.hidden;

    if (needsFilterConfirmation && !els.filterConfirmCheck.checked) {
      setDialogAlert(
        els.deviceDialogWarning,
        "Tick the confirmation box to turn on both MAC filters before blocking.",
      );
      return;
    }

    setDialogAlert(els.deviceDialogWarning, "");
    setDialogAlert(els.deviceDialogError, "");
    setDialogBusy(true);
    await new Promise((resolve) => setTimeout(resolve, 30));

    const writesBlockFilters = mode === "block" || mode === "repair";

    try {
      const result = writesBlockFilters
        ? await api("/api/block", {
            method: "POST",
            body: {
              mac,
              confirm: true,
              confirm_filters: needsFilterConfirmation,
              include_5ghz: state.include5ghz,
            },
          })
        : await api("/api/unblock", {
            method: "POST",
            body: { mac, confirm: true },
          });

      if (result && result.filters) {
        state.filters = result.filters;
        if (state.overview) state.overview.filters = result.filters;
      }
      renderDevices();

      const verified = Boolean(result && result.verified === true);

      if (verified) {
        if (writesBlockFilters) markFilterVerified(mac);
        else clearFilterVerified(mac);
        if (
          mode === "block" &&
          name &&
          name !== "Unknown device" &&
          name !== "Blocked device" &&
          !state.aliases[mac]
        ) {
          setDeviceAlias(mac, name);
        }
        setDialogBusy(false);
        closeDeviceDialog();
        toast(
          mode === "block"
            ? `Blocked ${name}. It stays blocked until you unblock it.`
            : mode === "repair"
              ? `Repaired the block for ${name}.`
              : `Unblocked ${name}.`,
          "success",
        );
        refreshView("devices", { auto: true });
        return;
      }

      const hasVerification =
        result && typeof result.verified === "boolean";
      const warning = hasVerification
        ? (result.warning ||
          result.error ||
          "The router did not confirm the change. Refresh and check the current state.")
        : writesBlockFilters
          ? "Block status unconfirmed. Refresh and check the router's filter pages before assuming the device is blocked."
          : "Unblock status unconfirmed. Refresh and check the router's filter pages before trying again.";
      setDialogAlert(els.deviceDialogWarning, warning);
      setDialogBusy(false);
      els.deviceDialogConfirm.textContent =
        mode === "block"
          ? "Try block again"
          : mode === "repair"
            ? "Try repair again"
            : "Try unblock again";
    } catch (error) {
      if (error.handled) return;
      setDialogBusy(false);
      if (error.code === "filter_confirmation_required" && mode === "block") {
        els.filterConfirmBox.hidden = false;
        els.filterConfirmCheck.checked = false;
        setDialogAlert(els.deviceDialogWarning, error.message);
        els.deviceDialogConfirm.disabled = true;
      } else {
        setDialogAlert(els.deviceDialogError, error.message);
      }
    }
  }

  /* ------------------------------------------------------------------ */
  /* Wi-Fi                                                               */
  /* ------------------------------------------------------------------ */

  function hideRevealedPasswords() {
    window.clearTimeout(state.revealTimer);
    state.revealTimer = 0;
    $$("[data-password-fact]", els.wifiList).forEach((fact) => {
      if (fact.dataset.revealed !== "true") return;
      const value = fact.querySelector("[data-password-value]");
      const button = fact.querySelector("[data-reveal-password]");
      if (value) {
        value.textContent = value.dataset.label || "Set";
        value.classList.remove("is-revealed");
      }
      fact.dataset.revealed = "false";
      if (button) {
        button.textContent = "Show";
        button.disabled = false;
        button.setAttribute("aria-pressed", "false");
        button.title = "Show the current Wi-Fi password";
      }
    });
    updateAutoUi();
  }

  function startRevealTimer() {
    window.clearTimeout(state.revealTimer);
    state.revealTimer = window.setTimeout(() => {
      hideRevealedPasswords();
      toast("Wi-Fi password hidden again.");
    }, REVEAL_SECONDS * 1000);
  }

  function relockWifiPasswords() {
    state.wifiUnlockedUntil = 0;
    hideRevealedPasswords();
  }

  function scheduleBackgroundRelock() {
    window.clearTimeout(state.backgroundRelockTimer);
    state.backgroundRelockTimer = window.setTimeout(() => {
      state.backgroundRelockTimer = 0;
      if (document.hidden) relockWifiPasswords();
    }, 30 * 1000);
  }

  function cancelBackgroundRelock() {
    window.clearTimeout(state.backgroundRelockTimer);
    state.backgroundRelockTimer = 0;
  }

  function wifiCard(network) {
    const enabled = network.enabled !== false;
    const bandText = [network.band, network.wifi_generation].filter(Boolean).join(" · ");
    const passwordLabel = network.password_set
      ? network.password_masked
        ? "Set (masked)"
        : "Set"
      : "Not set";
    const passwordValue =
      network.password_set && network.domain
        ? `<span class="password-fact" data-password-fact data-revealed="false">
             <span class="password-value" data-password-value data-label="${escapeHtml(
               passwordLabel,
             )}">${escapeHtml(passwordLabel)}</span>
             <button class="fact-action" type="button" data-reveal-password="${escapeHtml(
               network.domain,
             )}" aria-pressed="false" title="Show the current Wi-Fi password">Show</button>
           </span>`
        : escapeHtml(passwordLabel);

    const facts = [
      ["Security", escapeHtml(network.security || "Unknown")],
      ["Channel", escapeHtml(network.channel || "Auto")],
      ["Broadcast", escapeHtml(network.broadcast === false ? "Hidden" : "Visible")],
      ["Password", passwordValue],
    ];

    return `
      <article class="wifi-card">
        <header class="wifi-head">
          <div>
            <p class="wifi-band">
              <svg class="icon" aria-hidden="true"><use href="#icon-wifi"></use></svg>
              ${escapeHtml(bandText || "Wi-Fi")}
            </p>
            <h2 class="wifi-ssid">${escapeHtml(network.ssid || "Unnamed network")}</h2>
          </div>
          <span class="pill ${enabled ? "pill-good" : "pill-neutral"}">
            ${enabled ? "Enabled" : "Disabled"}
          </span>
        </header>

        <dl class="wifi-facts">
          ${facts
            .map(
              ([label, value]) =>
                `<div><dt>${escapeHtml(label)}</dt><dd>${value}</dd></div>`,
            )
            .join("")}
        </dl>

        <form class="wifi-form" data-domain="${escapeHtml(
          network.domain,
        )}" novalidate>
          <label class="field">
            <span class="field-label">Network name</span>
            <input name="ssid" type="text" value="${escapeHtml(
              network.ssid,
            )}" maxlength="32" autocomplete="off" autocapitalize="none" spellcheck="false" required>
          </label>

          <label class="field">
            <span class="field-label">
              New password
              <span class="hint">Leave blank to keep current</span>
            </span>
            <span class="password-field">
              <input name="password" type="password" placeholder="8–63 characters" maxlength="63" autocomplete="new-password" spellcheck="false">
              <button class="reveal-btn" type="button" aria-label="Show password" aria-pressed="false">
                <svg class="icon icon-eye" aria-hidden="true"><use href="#icon-eye"></use></svg>
                <svg class="icon icon-eye-off" aria-hidden="true"><use href="#icon-eye-off"></use></svg>
              </button>
            </span>
          </label>

          <div class="wifi-actions">
            <button class="btn btn-primary" type="submit">Save changes</button>
            <span class="wifi-status" role="status"></span>
          </div>
        </form>
      </article>`;
  }

  function renderWifi() {
    const visible = state.wifi.filter(
      (network) => state.include5ghz || !is5ghzNetwork(network),
    );
    const hidden = state.wifi.length - visible.length;
    const note = els.wifiHiddenNote.querySelector("p");
    if (hidden > 0) {
      if (note) {
        note.textContent = `${hidden} 5 GHz network${
          hidden === 1 ? " is" : "s are"
        } hidden. Turn on “Show 5 GHz features” in Settings → Network features if this router has a real 5 GHz radio.`;
      }
      els.wifiHiddenNote.hidden = false;
    } else {
      els.wifiHiddenNote.hidden = true;
    }

    if (!state.wifi.length) {
      els.wifiList.innerHTML = state.overview
        ? `<div class="empty-state">
             <span class="empty-icon"><svg class="icon" aria-hidden="true"><use href="#icon-wifi"></use></svg></span>
             <h2>No Wi-Fi networks found</h2>
             <p>The router did not report any wireless networks.</p>
           </div>`
        : "";
      return;
    }
    if (!visible.length) {
      els.wifiList.innerHTML = `<div class="empty-state">
          <span class="empty-icon"><svg class="icon" aria-hidden="true"><use href="#icon-wifi"></use></svg></span>
          <h2>5 GHz networks are hidden</h2>
          <p>Turn on “Show 5 GHz features” in Settings → Network features to manage them.</p>
        </div>`;
      return;
    }
    els.wifiList.innerHTML = visible.map(wifiCard).join("");
  }

  function networkNameForDomain(domain) {
    const network = state.wifi.find((item) => item.domain === domain);
    return network && network.ssid ? network.ssid : "Wi-Fi network";
  }

  async function onRevealPassword(event) {
    const button = event.target.closest("[data-reveal-password]");
    if (!button) return;

    if (state.loading) {
      toast("Wait for the page refresh to finish.");
      return;
    }
    if (wifiSaveInFlight()) {
      toast("Wait for the Wi-Fi save to finish.");
      return;
    }

    const fact = button.closest("[data-password-fact]");
    const value = fact ? fact.querySelector("[data-password-value]") : null;
    if (!fact || !value) return;

    if (fact.dataset.revealed === "true") {
      value.textContent = value.dataset.label || "Set";
      value.classList.remove("is-revealed");
      fact.dataset.revealed = "false";
      button.textContent = "Show";
      button.setAttribute("aria-pressed", "false");
      button.title = "Show the current Wi-Fi password";
      updateAutoUi();
      return;
    }

    if (!(await ensureWifiAccess("Show Wi-Fi password"))) return;

    const domain = button.dataset.revealPassword || "";
    fact.dataset.revealing = "true";
    button.disabled = true;
    button.textContent = "Checking…";
    updateAutoUi();

    try {
      const data = await api("/api/wifi/reveal", {
        method: "POST",
        body: { domain },
      });

      if (data.available && data.password) {
        value.textContent = data.password;
        value.classList.add("is-revealed");
        fact.dataset.revealed = "true";
        button.disabled = false;
        button.textContent = "Hide";
        button.setAttribute("aria-pressed", "true");
        button.title = "Hide the Wi-Fi password";
        startRevealTimer();
        logAction("Showed a Wi-Fi password", networkNameForDomain(domain));
      } else {
        value.textContent = data.masked ? "Hidden by router" : "Not available";
        button.remove();
        toast(
          data.masked
            ? "This router does not expose the current password. Set a new one to change it."
            : "The router did not return a password for this network.",
        );
      }
    } catch (error) {
      if (error.handled) return;
      button.disabled = false;
      button.textContent = "Show";
      toast(error.message, "error");
    } finally {
      delete fact.dataset.revealing;
      updateAutoUi();
    }
  }

  async function onWifiSubmit(event) {
    const form = event.target.closest(".wifi-form");
    if (!form) return;
    event.preventDefault();

    const network = state.wifi.find((item) => item.domain === form.dataset.domain);
    if (!network) return;

    const ssidInput = form.elements.ssid;
    const passwordInput = form.elements.password;
    const button = form.querySelector('button[type="submit"]');
    const status = form.querySelector(".wifi-status");

    const setStatus = (message, kind = "") => {
      status.textContent = message;
      status.className = "wifi-status" + (kind ? ` is-${kind}` : "");
    };

    const ssid = ssidInput.value.trim();
    const password = passwordInput.value;

    if (!ssid) {
      setStatus("Enter a network name.", "error");
      ssidInput.focus();
      return;
    }
    if (ssid.length > 32) {
      setStatus("Use 32 characters or fewer for the network name.", "error");
      ssidInput.focus();
      return;
    }
    if (password && password.length < 8) {
      setStatus("Use at least 8 characters for the password.", "error");
      passwordInput.focus();
      return;
    }
    if (password && password.length > 63) {
      setStatus("Use 63 characters or fewer for the password.", "error");
      passwordInput.focus();
      return;
    }
    if (ssid === network.ssid && !password) {
      setStatus("No changes to save.");
      return;
    }

    if (password && !(await ensureWifiAccess("Change Wi-Fi password"))) {
      setStatus("Unlock again before changing the Wi-Fi password.", "error");
      return;
    }

    form.dataset.saving = "true";
    button.disabled = true;
    button.textContent = "Saving…";
    setStatus("Applying changes to the router…", "pending");
    updateAutoUi();

    try {
      const data = await api("/api/wifi", {
        method: "POST",
        body: {
          updates: [{ domain: network.domain, ssid, password }],
        },
      });

      state.wifi = Array.isArray(data.wifi) ? data.wifi : state.wifi;
      if (state.overview) state.overview.wifi = state.wifi;
      state.updatedAt = data.fetched_at ? new Date(data.fetched_at) : new Date();
      state.viewUpdatedAt.wifi = Date.now();
      renderWifi();
      logAction(
        password ? "Changed Wi-Fi name and password" : "Changed Wi-Fi name",
        ssid,
      );
      hideRevealedPasswords();

      if (data.warning) {
        toast(data.warning, "error");
      } else {
        toast("Wi-Fi settings updated.", "success");
      }
    } catch (error) {
      if (error.handled) return;
      setStatus(error.message, "error");
      button.disabled = false;
      button.textContent = "Save changes";
    } finally {
      delete form.dataset.saving;
      updateUpdatedLabel();
      if (state.authenticated) resetAutoDeadline();
      else updateAutoUi();
    }
  }

  /* ------------------------------------------------------------------ */
  /* System                                                              */
  /* ------------------------------------------------------------------ */

  function setRestartWarning(visible) {
    if (!els.restartWarning) return;
    els.restartWarning.hidden = !visible;
    els.restartRouterBtn.hidden = visible;
    if (visible) els.restartConfirmBtn.focus();
  }

  function setRestartBusy(busy) {
    state.restartBusy = busy;
    els.restartRouterBtn.disabled = busy;
    els.restartConfirmBtn.disabled = busy;
    els.restartCancelBtn.disabled = busy;
    const label = els.restartConfirmBtn.querySelector(".btn-label");
    if (label) label.textContent = busy ? "Restarting…" : "Yes, restart";
  }

  function promptRestart() {
    if (state.restartBusy) return;
    setRestartWarning(true);
  }

  function cancelRestart() {
    if (state.restartBusy) return;
    setRestartWarning(false);
    els.restartRouterBtn.focus();
  }

  async function confirmRestart() {
    if (state.restartBusy) return;

    hideAlert(els.routerError);
    setRestartBusy(true);

    // The first restart is also the first place the app asks for notification
    // permission on Android 13+. Denying it never blocks the restart.
    if (
      state.notifications.supported &&
      !state.notifications.granted &&
      state.notifications.canAsk &&
      nativeMethod("requestNotifications")
    ) {
      try {
        window.NativeRouter.requestNotifications();
      } catch (error) {
        /* The in-app countdown still works. */
      }
    }

    try {
      const data = await api("/api/restart", {
        method: "POST",
        body: { confirm: true },
      });
      logAction("Restarted the router", "Confirmed by the user");
      showLogin();
      setLoginNotice(
        (data && data.message) ||
          "Restart command sent. Wait 1–2 minutes, then sign in again.",
      );
      resetLoginFields();
      startRestartCountdown(Date.now() + RESTART_SECONDS * 1000);
      toast("Restart command sent.", "success");
    } catch (error) {
      if (!error.handled) {
        showAlert(els.routerError, error.message);
        toast(error.message, "error");
      }
      setRestartWarning(false);
    } finally {
      setRestartBusy(false);
    }
  }

  function readRestartDeadline() {
    try {
      const value = Number(window.localStorage.getItem(RESTART_STORAGE_KEY));
      return Number.isFinite(value) && value > 0 ? value : 0;
    } catch (error) {
      return 0;
    }
  }

  function saveRestartDeadline(deadline) {
    try {
      if (deadline > 0) {
        window.localStorage.setItem(RESTART_STORAGE_KEY, String(deadline));
      } else {
        window.localStorage.removeItem(RESTART_STORAGE_KEY);
      }
    } catch (error) {
      /* The countdown still works for this page load. */
    }
  }

  function stopRestartCountdown() {
    window.clearInterval(state.restartCountdownTimer);
    state.restartCountdownTimer = 0;
    state.restartNotified = false;
    saveRestartDeadline(0);
    if (nativeMethod("cancelRestartNotification")) {
      try {
        window.NativeRouter.cancelRestartNotification();
      } catch (error) {
        /* There is no pending native notification to cancel. */
      }
    }
    if (els.restartCountdown) els.restartCountdown.hidden = true;
  }

  function tickRestartCountdown() {
    if (!els.restartCountdown || els.restartCountdown.hidden) return;
    const deadline = state.restartDeadline || 0;
    const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    const elapsed = RESTART_SECONDS - remaining;
    const progress = Math.min(100, Math.max(0, (elapsed / RESTART_SECONDS) * 100));

    els.restartCountdownValue.textContent = remaining > 0 ? `${remaining}s` : "Ready";
    els.restartCountdownBar.style.width = `${progress}%`;

    if (remaining > 0) {
      els.restartCountdownText.textContent =
        remaining > 30
          ? "The router is restarting. Reconnect to Wi-Fi when it returns, then sign in again."
          : "Almost there. If your phone is back on Wi-Fi, try signing in again.";
    } else {
      els.restartCountdownText.textContent =
        "The router should be back. Reconnect to Wi-Fi if needed, then sign in again.";
      els.restartCountdown.classList.add("is-done");
      window.clearInterval(state.restartCountdownTimer);
      state.restartCountdownTimer = 0;
      saveRestartDeadline(0);
    }

    if (elapsed >= RESTART_NOTIFY_AFTER && !state.restartNotified) {
      state.restartNotified = true;
      if (nativeMethod("notifyRestart")) {
        try {
          window.NativeRouter.notifyRestart();
        } catch (error) {
          /* The in-app countdown is the primary indicator. */
        }
      }
    }
  }

  function startRestartCountdown(deadline) {
    if (!els.restartCountdown) return;
    window.clearInterval(state.restartCountdownTimer);
    state.restartDeadline = deadline;
    state.restartNotified = false;
    saveRestartDeadline(deadline);
    els.restartCountdown.hidden = false;
    try {
      els.restartCountdown.scrollIntoView({ block: "start", behavior: "smooth" });
    } catch (error) {
      window.scrollTo(0, 0);
    }
    els.restartCountdown.classList.remove("is-done");
    els.restartCountdownValue.textContent = `${RESTART_SECONDS}s`;
    els.restartCountdownBar.style.width = "0%";
    els.restartCountdownText.textContent =
      "The router is restarting. Reconnect to Wi-Fi when it returns, then sign in again.";
    tickRestartCountdown();
    state.restartCountdownTimer = window.setInterval(tickRestartCountdown, 1000);
    // Schedule the 60-second notification natively as well. WebView timers
    // pause in the background; the alarm still fires if the app is killed.
    if (nativeMethod("scheduleRestartNotification")) {
      try {
        const remaining = Math.max(
          0,
          Math.ceil((deadline - Date.now()) / 1000),
        );
        const notifyIn = Math.max(
          0,
          remaining - (RESTART_SECONDS - RESTART_NOTIFY_AFTER),
        );
        window.NativeRouter.scheduleRestartNotification(notifyIn);
      } catch (error) {
        /* The in-app countdown still posts the notification while open. */
      }
    }
  }

  function resumeRestartCountdown() {
    const deadline = readRestartDeadline();
    if (!deadline) return;
    const remaining = deadline - Date.now();
    if (remaining <= -120000) {
      saveRestartDeadline(0);
      return;
    }
    startRestartCountdown(deadline);
  }

  function renderRouter(data) {
    const system = data.system || {};
    const device = system.device || {};
    const ont = system.ont || {};
    const usage = system.usage || {};
    const session = data.session || state.session || {};

    const ontStatus = ont.status || "Unknown";
    const online = ontStatus.toUpperCase() === "ONLINE";
    if (els.ontStatus) {
      els.ontStatus.textContent = ontStatus;
      els.ontStatus.className = online ? "pill pill-good" : "pill pill-warn";
    }
    if (els.routerStatusPill) {
      els.routerStatusPill.className = online ? "pill pill-good" : "pill pill-warn";
      els.routerStatusPill.textContent = online ? "Online" : ontStatus;
    }

    if (els.defaultPasswordWarning) {
      els.defaultPasswordWarning.hidden = !system.default_password;
    }

    if (els.routerIdentityDetails) {
      els.routerIdentityDetails.innerHTML = [
        detailRow("Model", device.model),
        detailRow("Vendor", device.vendor),
        detailRow("Hardware", device.hardware),
        detailRow("Software", device.software, true),
        detailRow("Serial number", device.serial, true),
        detailRow("MAC address", device.mac, true),
        detailRow("Release", (device.release_time || "").replace(/_/g, " ")),
        device.alias ? detailRow("Alias", device.alias) : "",
      ]
        .filter(Boolean)
        .join("");
    }

    if (els.routerPonDetails) {
      const optical = system.optical_power
        ? `${system.optical_power} dBm`
        : "—";
      els.routerPonDetails.innerHTML = [
        detailRow("ONT status", ontStatus),
        detailRow("PON mode", ont.pon_mode),
        detailRow("Optical power", optical, true),
        detailRow("ONT ID", ont.id, true),
      ].join("");
    }

    if (els.routerUsageDetails) {
      els.routerUsageDetails.innerHTML = [
        detailRow("CPU usage", usage.cpu),
        detailRow("Memory usage", usage.memory),
        detailRow("Router time", system.router_time, true),
        detailRow("Signed in as", session.username),
      ].join("");
    }

    if (els.routerAddressDetails) {
      els.routerAddressDetails.innerHTML = [
        detailRow("Current router address", session.router_url, true),
        detailRow("Session started", formatDateTime(session.created_at)),
        detailRow(
          "Last updated",
          state.updatedAt ? formatDateTime(state.updatedAt.toISOString()) : "—",
        ),
      ].join("");
    }

    if (els.routerAddressValue) {
      els.routerAddressValue.textContent = session.router_url || "—";
    }
    renderDiagnostics();
  }

  function renderRouterFromState() {
    if (!state.overview) return;
    renderRouter({
      system: state.overview.system || {},
      session: state.session || state.overview.session || {},
    });
  }

  function renderSession(session) {
    const idleMinutes = session.idle_timeout
      ? Math.round(Number(session.idle_timeout) / 60)
      : null;

    if (!els.sessionDetails) return;
    els.sessionDetails.innerHTML = [
      detailRow("Signed in as", session.username, true),
      detailRow("Router", session.router_url, true),
      detailRow(
        "Idle timeout",
        idleMinutes ? `${idleMinutes} minute${idleMinutes === 1 ? "" : "s"}` : "—",
      ),
      detailRow("Session started", formatDateTime(session.created_at)),
    ].join("");
  }

  /* ------------------------------------------------------------------ */
  /* Settings                                                            */
  /* ------------------------------------------------------------------ */

  function renderSettings() {
    const session = state.session || {};
    if (els.routerAddressValue) {
      els.routerAddressValue.textContent =
        session.router_url || els.loginRouterUrl.textContent || "—";
    }
    syncThemeButtons();
    updateFiveGhzUi();
    renderVaultUi();
    renderNotificationsUi();
    renderSession(session);
    renderDiagnostics();
    renderActionLog();
    renderRouterSuggestion();
    if (!state.routerSuggestionLoaded) loadRouterSuggestion();
  }

  function renderRouterSuggestion() {
    if (!els.routerAddressSuggestionRow) return;
    const current =
      (state.session && state.session.router_url) ||
      els.loginRouterUrl.textContent ||
      "";
    const suggestion = state.routerSuggestion;
    const show = Boolean(suggestion && suggestion !== current);
    els.routerAddressSuggestionRow.hidden = !show;
    if (show) {
      els.routerAddressSuggestionText.textContent = suggestion;
      els.routerAddressSuggestionRow.dataset.suggestion = suggestion;
    }
  }

  async function loadRouterSuggestion(force = false) {
    if (state.isDemo) return;
    if (state.routerSuggestionLoaded && !force) return;
    state.routerSuggestionLoaded = true;
    try {
      const data = await api("/api/network/suggest-router-url");
      state.routerSuggestion = String((data && data.router_url) || "");
      renderRouterSuggestion();
      if (!els.routerAddressDialog.hidden) {
        renderAddressDialogSuggestion();
      }
    } catch (error) {
      state.routerSuggestion = "";
      renderRouterSuggestion();
    }
  }

  function renderAddressDialogSuggestion() {
    if (!els.addressDialogSuggestion) return;
    const suggestion = state.routerSuggestion;
    const current = els.routerAddressInput.value.trim().replace(/\/+$/, "");
    const show = Boolean(suggestion && suggestion !== current);
    els.addressDialogSuggestion.hidden = !show;
    if (show) {
      els.addressDialogSuggestionText.textContent = suggestion;
      els.addressDialogSuggestion.dataset.suggestion = suggestion;
    }
  }

  function openRouterAddressDialog() {
    if (state.addressDialogBusy) return;
    if (state.isDemo) {
      toast("The demo has no real router address.", "error");
      return;
    }
    els.routerAddressInput.value =
      (state.session && state.session.router_url) ||
      els.loginRouterUrl.textContent ||
      "";
    hideAlert(els.routerAddressError);
    renderAddressDialogSuggestion();
    els.routerAddressDialog.hidden = false;
    setAddressDialogBusy(false);
    els.routerAddressInput.focus();
    els.routerAddressInput.select();
    loadRouterSuggestion();
  }

  function closeRouterAddressDialog() {
    if (state.addressDialogBusy) return;
    els.routerAddressDialog.hidden = true;
    els.routerAddressInput.value = "";
    hideAlert(els.routerAddressError);
  }

  function setAddressDialogBusy(busy) {
    state.addressDialogBusy = busy;
    els.routerAddressSave.disabled = busy;
    els.routerAddressCancel.disabled = busy;
    els.addressDialogUseSuggestion.disabled = busy;
    els.routerAddressInput.disabled = busy;
    els.routerAddressSave.textContent = busy ? "Saving…" : "Save address";
  }

  async function saveRouterAddress() {
    if (state.addressDialogBusy) return;
    const value = els.routerAddressInput.value.trim().replace(/\/+$/, "");
    if (!/^https?:\/\/[^\s/]+/i.test(value)) {
      showAlert(
        els.routerAddressError,
        "Use an http:// or https:// address, for example http://192.168.100.1",
      );
      els.routerAddressInput.focus();
      return;
    }

    const current =
      (state.session && state.session.router_url) ||
      els.loginRouterUrl.textContent ||
      "";
    if (value === current) {
      closeRouterAddressDialog();
      return;
    }

    hideAlert(els.routerAddressError);
    setAddressDialogBusy(true);
    try {
      await api("/api/router-url", {
        method: "POST",
        body: { router_url: value },
      });
      if (nativeMethod("vaultForget")) {
        try {
          window.NativeRouter.vaultForget();
        } catch (error) {
          /* The address change already cleared it in the native bridge. */
        }
      }
      state.vault.saved = false;
      state.wifiStepUp = false;
      saveStoredPreference(WIFI_STEP_UP_STORAGE_KEY, "0");
      els.loginRouterUrl.textContent = value;
      els.routerAddressValue.textContent = value;
      setAddressDialogBusy(false);
      els.routerAddressDialog.hidden = true;
      showLogin();
      setLoginNotice("Router address saved. Sign in to the new address.");
      resetLoginFields();
      logAction("Changed the router address", value);
      toast("Router address saved. Sign in again.", "success");
    } catch (error) {
      if (!error.handled) {
        showAlert(els.routerAddressError, error.message);
      }
      setAddressDialogBusy(false);
    }
  }

  function openRouterWeb() {
    const url =
      (state.session && state.session.router_url) ||
      els.routerAddressValue.textContent ||
      "";
    if (state.isDemo) {
      toast("The demo has no router web interface.", "error");
      return;
    }
    if (!url) {
      toast("Set the router address in Settings first.", "error");
      return;
    }
    logAction("Opened the router web interface", url);
    if (nativeMethod("openRouterWeb")) {
      try {
        window.NativeRouter.openRouterWeb();
        return;
      } catch (error) {
        /* Fall back to a browser window below. */
      }
    }
    window.open(url, "_blank", "noopener");
  }

  async function enableVault() {
    if (state.vaultBusy) return;
    if (!state.vault.available) {
      els.biometricToggle.checked = false;
      toast("Biometric unlock is not available on this phone.", "error");
      refreshVaultStatus();
      return;
    }
    state.vaultBusy = true;
    els.biometricToggle.disabled = true;
    try {
      await vaultCall("vaultSaveCurrent");
      refreshVaultStatus();
      if (!state.wifiStepUp) setWifiStepUp(true);
      logAction("Saved the encrypted router password", "Biometric vault");
      toast("Biometric unlock enabled. Use it on the sign-in screen.", "success");
    } catch (error) {
      els.biometricToggle.checked = state.vault.saved;
      refreshVaultStatus();
      toast(error.message, "error");
    } finally {
      state.vaultBusy = false;
      els.biometricToggle.disabled = !state.vault.available;
    }
  }

  function forgetVault() {
    if (state.vaultBusy) return;
    if (nativeMethod("vaultForget")) {
      try {
        window.NativeRouter.vaultForget();
      } catch (error) {
        /* Report below through the refreshed status. */
      }
    }
    state.vault.saved = false;
    setWifiStepUp(false);
    refreshVaultStatus();
    logAction("Forgot the saved router password", "Biometric vault");
    toast("Saved router password removed.", "success");
  }

  function requestNotifications() {
    if (nativeMethod("requestNotifications")) {
      try {
        window.NativeRouter.requestNotifications();
      } catch (error) {
        toast("Could not open the notification permission prompt.", "error");
      }
      return;
    }
    if (typeof Notification !== "undefined") {
      Notification.requestPermission()
        .then((result) => onNotificationPermission(result === "granted"))
        .catch(() => onNotificationPermission(false));
      return;
    }
    toast("Notifications are not available in this browser.", "error");
  }

  function openNotificationSettings() {
    if (nativeMethod("openNotificationSettings")) {
      try {
        window.NativeRouter.openNotificationSettings();
        return;
      } catch (error) {
        /* Fall through. */
      }
    }
    toast("Open Android Settings → Apps → ONT Dashboard → Notifications.");
  }

  function openAppDataDialog() {
    if (state.appDataBusy) return;
    els.appDataDialog.hidden = false;
    els.appDataConfirm.disabled = false;
    els.appDataCancel.disabled = false;
    els.appDataConfirm.focus();
  }

  function closeAppDataDialog() {
    if (state.appDataBusy) return;
    els.appDataDialog.hidden = true;
  }

  async function clearAppData() {
    if (state.appDataBusy) return;
    state.appDataBusy = true;
    els.appDataConfirm.disabled = true;
    els.appDataCancel.disabled = true;
    els.appDataConfirm.textContent = "Clearing…";

    try {
      if (state.isDemo && nativeMethod("resetDemo")) {
        window.NativeRouter.resetDemo();
      } else if (nativeMethod("clearAppData")) {
        window.NativeRouter.clearAppData();
      } else {
        try {
          await api("/api/router-url", {
            method: "POST",
            body: { router_url: "http://192.168.100.1" },
          });
        } catch (error) {
          /* Clearing local data still proceeds. */
        }
      }
    } catch (error) {
      /* Local clearing still proceeds. */
    }

    try {
      window.localStorage.clear();
    } catch (error) {
      /* Storage can be unavailable. */
    }

    state.aliases = {};
    state.verification = {};
    state.filter = "all";
    state.sort = "name";
    state.query = "";
    state.include5ghz = false;
    state.wifiStepUp = false;
    state.vault = { available: false, enrolled: false, saved: false, label: "" };
    state.actionLog = [];
    state.routerSuggestion = "";
    state.routerSuggestionLoaded = false;
    state.appDataBusy = false;
    els.appDataDialog.hidden = true;
    els.appDataConfirm.textContent = "Clear app data";
    if (!state.isDemo) {
      els.loginRouterUrl.textContent = "http://192.168.100.1";
    }
    els.deviceSearch.value = "";
    els.fiveGhzToggle.checked = false;
    setWifiStepUp(false, { persist: false });
    applyTheme("auto");
    showLogin();
    resetLoginFields();
    toast("App data cleared. Sign in again.", "success");
  }

  /* ------------------------------------------------------------------ */
  /* Login / logout                                                      */
  /* ------------------------------------------------------------------ */

  async function onLoginSubmit(event) {
    event.preventDefault();
    if (state.loginBusy) return;

    const username = els.loginUsername.value.trim();
    const password = els.loginPassword.value;

    if (!username || !password) {
      setLoginError("Enter your router username and password.");
      return;
    }
    await signIn(username, password, "password");
  }

  async function signIn(username, password, source) {
    setLoginError("");
    setLoginNotice("");
    setLoginBusy(true);
    showLoginProgress();

    // Let the WebView paint the progress panel before the native bridge does
    // any synchronous work. Without this frame, a fast local login can finish
    // before the panel is ever drawn.
    try {
      els.loginPassword.blur();
    } catch (error) {
      /* The keyboard state is cosmetic. */
    }
    await wait(220);
    setLoginStep("contact", "done");
    setLoginStep("signin", "active");
    els.loginProgressTitle.textContent =
      source === "vault" ? "Signing in with the saved password…" : "Signing in…";
    await wait(180);

    try {
      const data = await api("/api/login", {
        method: "POST",
        body: { username, password },
      });

      clearLoginProgressTimers();
      setLoginStep("contact", "done");
      setLoginStep("signin", "done");
      setLoginStep("load", "active");
      els.loginProgressTitle.textContent = "Loading dashboard…";
      await wait(220);

      state.csrf = data.csrf || "";
      state.session = data;
      state.authenticated = true;
      state.routerSuggestionLoaded = false;
      stopRestartCountdown();

      resetLoginFields();
      await loadOverview();
      setLoginStep("load", "done");
      await finishLoginProgress();
      showApp();
      setView(viewFromHash());
      logAction(
        source === "vault" ? "Signed in with biometrics" : "Signed in to the router",
        username,
      );
    } catch (error) {
      if (!error.handled) {
        hideLoginProgress();
        setLoginBusy(false);
        setLoginError(error.message);
        if (error.code === "auth_failed") {
          logAction("Router sign-in failed", "Authentication rejected");
        }
      }
    } finally {
      setLoginBusy(false);
    }
  }

  async function onBiometricLogin() {
    if (state.loginBusy) return;
    if (!state.vault.saved) {
      toast("No saved router password. Sign in with the router password first.", "error");
      return;
    }
    setLoginError("");
    setLoginNotice("");
    setLoginBusy(true);
    showLoginProgress();
    setLoginStep("contact", "done");
    setLoginStep("signin", "active");
    els.loginProgressTitle.textContent = "Unlocking the saved password…";

    try {
      const credentials = await vaultCall("vaultUnlock");
      const username = String(credentials.username || "");
      const password = String(credentials.password || "");
      if (!username || !password) {
        throw new ApiError(
          "The saved password could not be read. Sign in with the router password.",
          "vault_error",
          0,
        );
      }
      els.loginUsername.value = username;
      els.loginPassword.value = password;
      await signIn(username, password, "vault");
    } catch (error) {
      if (!error.handled) {
        hideLoginProgress();
        setLoginBusy(false);
        setLoginError(error.message);
      }
    }
  }

  async function logout() {
    try {
      await api("/api/logout", { method: "POST" });
    } catch (error) {
      if (!error.handled) {
        // Signing out locally is still the right outcome.
      }
    } finally {
      logAction("Signed out");
      state.routerSuggestionLoaded = false;
      showLogin();
      resetLoginFields();
      toast("Signed out.", "success");
    }
  }

  /* ------------------------------------------------------------------ */
  /* Copy to clipboard                                                   */
  /* ------------------------------------------------------------------ */

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (error) {
      const area = document.createElement("textarea");
      area.value = text;
      area.className = "copy-fallback";
      area.setAttribute("readonly", "");
      document.body.appendChild(area);
      area.select();
      try {
        document.execCommand("copy");
      } catch (error) {
        /* Clipboard is unavailable; nothing else to try. */
      }
      area.remove();
    }
    toast("Copied to clipboard.", "success");
  }

  /* ------------------------------------------------------------------ */
  /* Pull to refresh                                                     */
  /* ------------------------------------------------------------------ */

  function atPageTop() {
    return (window.scrollY || document.documentElement.scrollTop || 0) <= 0;
  }

  function resetPullIndicator() {
    state.pullStartY = null;
    state.pullDistance = 0;
    els.pullIndicator.hidden = true;
    els.pullIndicator.classList.remove("is-ready");
    els.pullIndicator.style.transform = "translate(-50%, 0)";
  }

  function onPullStart(event) {
    if (!state.authenticated || state.loading || event.touches.length !== 1) return;
    if (
      !els.deviceDialog.hidden ||
      !els.restartWarning.hidden ||
      !els.routerAddressDialog.hidden ||
      !els.appDataDialog.hidden
    ) {
      return;
    }
    if (!atPageTop()) return;
    const target = event.target;
    if (
      target &&
      typeof target.closest === "function" &&
      target.closest("input, textarea, select, .wifi-form")
    ) {
      return;
    }
    state.pullStartY = event.touches[0].clientY;
    state.pullDistance = 0;
  }

  function onPullMove(event) {
    if (state.pullStartY === null || event.touches.length !== 1) return;
    const delta = event.touches[0].clientY - state.pullStartY;
    if (delta <= 0 || !atPageTop()) {
      resetPullIndicator();
      return;
    }
    event.preventDefault();
    state.pullDistance = Math.min(96, delta * 0.5);
    els.pullIndicator.hidden = false;
    els.pullIndicator.style.transform = `translate(-50%, ${Math.min(
      18,
      state.pullDistance / 4,
    )}px)`;
    const ready = state.pullDistance >= 64;
    els.pullIndicator.classList.toggle("is-ready", ready);
    els.pullLabel.textContent = ready ? "Release to refresh" : "Pull to refresh";
  }

  function onPullEnd() {
    if (state.pullStartY === null) return;
    const shouldRefresh = state.pullDistance >= 64;
    resetPullIndicator();
    if (shouldRefresh) refreshCurrentView();
  }

  /* ------------------------------------------------------------------ */
  /* Events                                                              */
  /* ------------------------------------------------------------------ */

  els.loginForm.addEventListener("submit", onLoginSubmit);
  els.biometricLoginBtn.addEventListener("click", onBiometricLogin);
  els.routerSettingsBtn.addEventListener("click", openRouterAddressDialog);
  els.autoRefreshBtn.addEventListener("click", () => {
    state.autoRefresh = !state.autoRefresh;
    saveAutoPreference();
    if (state.autoRefresh) resetAutoDeadline();
    else updateAutoUi();
    toast(
      state.autoRefresh
        ? `Auto-refresh on: this page updates every ${autoRefreshSeconds()} seconds.`
        : "Auto-refresh paused.",
      state.autoRefresh ? "success" : "",
    );
  });
  els.refreshBtn.addEventListener("click", refreshCurrentView);
  els.logoutBtn.addEventListener("click", logout);
  els.sessionLogoutBtn.addEventListener("click", logout);

  els.restartRouterBtn.addEventListener("click", promptRestart);
  els.restartConfirmBtn.addEventListener("click", confirmRestart);
  els.restartCancelBtn.addEventListener("click", cancelRestart);

  els.themeChoices.addEventListener("click", (event) => {
    const button = event.target.closest("[data-theme-choice]");
    if (!button) return;
    applyTheme(button.dataset.themeChoice, { announce: true });
  });

  els.routerAddressChangeBtn.addEventListener("click", openRouterAddressDialog);
  els.routerAddressCancel.addEventListener("click", closeRouterAddressDialog);
  $$("[data-address-close]", els.routerAddressDialog).forEach((button) => {
    button.addEventListener("click", closeRouterAddressDialog);
  });
  els.routerAddressSave.addEventListener("click", saveRouterAddress);
  els.routerAddressInput.addEventListener("input", renderAddressDialogSuggestion);
  els.addressDialogUseSuggestion.addEventListener("click", () => {
    const suggestion =
      els.addressDialogSuggestion.dataset.suggestion ||
      state.routerSuggestion;
    if (!suggestion) return;
    els.routerAddressInput.value = suggestion;
    renderAddressDialogSuggestion();
    els.routerAddressInput.focus();
  });
  els.routerAddressUseSuggestion.addEventListener("click", () => {
    if (!state.routerSuggestion) return;
    openRouterAddressDialog();
    els.routerAddressInput.value = state.routerSuggestion;
    renderAddressDialogSuggestion();
  });

  els.biometricToggle.addEventListener("change", () => {
    if (els.biometricToggle.checked) enableVault();
    else forgetVault();
  });
  els.forgetVaultBtn.addEventListener("click", forgetVault);
  els.wifiStepUpToggle.addEventListener("change", () => {
    setWifiStepUp(els.wifiStepUpToggle.checked);
    logAction(
      state.wifiStepUp
        ? "Turned on Wi-Fi password protection"
        : "Turned off Wi-Fi password protection",
    );
    toast(
      state.wifiStepUp
        ? "Wi-Fi passwords now require biometrics or your phone PIN."
        : "Wi-Fi passwords no longer require an extra unlock.",
      "success",
    );
  });

  els.notificationsEnableBtn.addEventListener("click", requestNotifications);
  els.notificationsSettingsBtn.addEventListener("click", openNotificationSettings);
  els.openRouterWebBtn.addEventListener("click", openRouterWeb);

  els.clearAppDataBtn.addEventListener("click", openAppDataDialog);
  els.appDataCancel.addEventListener("click", closeAppDataDialog);
  $$("[data-appdata-close]", els.appDataDialog).forEach((button) => {
    button.addEventListener("click", closeAppDataDialog);
  });
  els.appDataConfirm.addEventListener("click", clearAppData);

  els.copyDiagnosticsBtn.addEventListener("click", () =>
    copyText(diagnosticsText()),
  );
  els.copyActionLogBtn.addEventListener("click", () =>
    copyText(actionLogText()),
  );

  els.deviceSearch.addEventListener("input", () => {
    state.query = els.deviceSearch.value.trim().toLowerCase();
    renderDevices();
  });

  els.deviceFilters.addEventListener("click", (event) => {
    const button = event.target.closest("[data-filter]");
    if (!button) return;
    state.filter = button.dataset.filter || "all";
    saveStoredPreference(DEVICE_FILTER_STORAGE_KEY, state.filter);
    $$(".segment", els.deviceFilters).forEach((segment) => {
      segment.classList.toggle("is-active", segment === button);
    });
    renderDevices();
  });

  els.deviceSort.addEventListener("change", () => {
    state.sort = DEVICE_SORTS.includes(els.deviceSort.value)
      ? els.deviceSort.value
      : "name";
    saveStoredPreference(DEVICE_SORT_STORAGE_KEY, state.sort);
    renderDevices();
  });

  els.devicesList.addEventListener("click", (event) => {
    const chip = event.target.closest("button.meta-chip[data-copy]");
    if (chip) {
      copyText(chip.dataset.copy || "");
      return;
    }
    const block = event.target.closest("[data-block-device]");
    if (block) {
      openDeviceDialog("block", block.dataset.mac, block.dataset.name);
      return;
    }
    const unblock = event.target.closest("[data-unblock-device]");
    if (unblock) {
      openDeviceDialog("unblock", unblock.dataset.mac, unblock.dataset.name);
    }
  });

  els.blockedList.addEventListener("click", (event) => {
    const rename = event.target.closest("[data-rename-mac]");
    if (rename) {
      const mac = normalizeMac(rename.dataset.renameMac);
      openRenameDialog(mac, deviceLabel(mac));
      return;
    }
    const repair = event.target.closest("[data-repair-device]");
    if (repair) {
      openDeviceDialog("repair", repair.dataset.mac, repair.dataset.name);
      return;
    }
    const unblock = event.target.closest("[data-unblock-device]");
    if (unblock) {
      openDeviceDialog("unblock", unblock.dataset.mac, unblock.dataset.name);
    }
  });

  els.fiveGhzToggle.addEventListener("change", () => {
    setInclude5ghz(els.fiveGhzToggle.checked);
    renderDevices();
    renderWifi();
    toast(
      state.include5ghz
        ? "5 GHz features shown. Blocks will include 5 GHz Wi-Fi."
        : "5 GHz features hidden. Blocks now check 2.4 GHz Wi-Fi only.",
      "success",
    );
  });

  els.offlineRetryBtn.addEventListener("click", () => {
    if (!state.overview) loadOverview();
    else refreshCurrentView();
  });

  els.deviceDialogCancel.addEventListener("click", closeDeviceDialog);
  $$("[data-dialog-close]", els.deviceDialog).forEach((button) => {
    button.addEventListener("click", closeDeviceDialog);
  });
  els.deviceDialogConfirm.addEventListener("click", confirmDeviceDialog);
  els.deviceRenameInput.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    confirmDeviceDialog();
  });
  els.filterConfirmCheck.addEventListener("change", () => {
    if (state.dialogBusy || els.filterConfirmBox.hidden) return;
    els.deviceDialogConfirm.disabled = !els.filterConfirmCheck.checked;
  });

  els.wifiList.addEventListener("submit", onWifiSubmit);
  els.wifiList.addEventListener("click", onRevealPassword);

  document.addEventListener("click", (event) => {
    const button = event.target.closest(".reveal-btn");
    if (!button) return;
    const wrapper = button.closest(".password-field");
    const input = wrapper ? wrapper.querySelector("input") : null;
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.setAttribute("aria-pressed", show ? "true" : "false");
    button.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (!els.deviceDialog.hidden) {
      closeDeviceDialog();
      return;
    }
    if (!els.routerAddressDialog.hidden) {
      closeRouterAddressDialog();
      return;
    }
    if (!els.appDataDialog.hidden) {
      closeAppDataDialog();
      return;
    }
    if (els.restartWarning.hidden || state.restartBusy) return;
    cancelRestart();
  });

  $$(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const view = tab.dataset.view;
      setView(view, { scroll: true });
      history.replaceState(null, "", `#${view}`);
    });
  });

  window.addEventListener("hashchange", () => setView(viewFromHash()));

  document.addEventListener("touchstart", onPullStart, { passive: true });
  document.addEventListener("touchmove", onPullMove, { passive: false });
  document.addEventListener("touchend", onPullEnd);
  document.addEventListener("touchcancel", resetPullIndicator);

  window.setInterval(updateUpdatedLabel, 30000);
  window.setInterval(autoTick, 1000);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      hideRevealedPasswords();
      scheduleBackgroundRelock();
      updateAutoUi();
      return;
    }
    cancelBackgroundRelock();
    updateUpdatedLabel();
    refreshNotificationStatus();
    if (state.authenticated && state.autoRefresh && state.activeView !== "settings") {
      const last = state.viewUpdatedAt[state.activeView] || 0;
      if (Date.now() - last > autoRefreshSeconds() * 1000) {
        state.autoDeadline = Date.now() + 1000;
      } else {
        resetAutoDeadline();
      }
    }
    updateAutoUi();
  });

  /* ------------------------------------------------------------------ */
  /* Boot                                                                */
  /* ------------------------------------------------------------------ */

  async function init() {
    try {
      const data = await api("/api/session");
      state.csrf = data.csrf || "";

      if (data.router_url) els.loginRouterUrl.textContent = data.router_url;

      if (data.authenticated) {
        state.session = data;
        state.authenticated = true;
        showApp();
        setView(viewFromHash());
        await loadOverview();
      } else {
        showLogin();
      }
    } catch (error) {
      showLogin(error.message);
    } finally {
      els.bootView.hidden = true;
    }
  }

  loadAutoPreference();
  loadAliases();
  loadVerificationTimes();
  loadDisplayPreferences();
  loadActionLog();
  loadAppMetadata();
  applyTheme(state.themePreference, { persist: false });
  renderActionLog();
  updateFiveGhzUi();
  updateAutoUi();
  refreshVaultStatus();
  refreshNotificationStatus();
  resumeRestartCountdown();

  if (els.routerSettingsBtn) {
    els.routerSettingsBtn.hidden = false;
  }

  try {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    if (media && typeof media.addEventListener === "function") {
      media.addEventListener("change", () => {
        if (state.themePreference === "auto") {
          applyTheme("auto", { persist: false });
        }
      });
    }
  } catch (error) {
    /* Older WebViews may not expose matchMedia listeners. */
  }

  init();
})();
