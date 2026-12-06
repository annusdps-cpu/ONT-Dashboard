/* Apply the saved appearance before the stylesheet paints. */
(() => {
  "use strict";

  const KEY = "ont-theme";
  const DARK = "#070b10";
  const LIGHT = "#f4f7f9";
  const THEMES = ["auto", "dark", "light"];

  function storedPreference() {
    try {
      const stored = window.localStorage.getItem(KEY);
      return THEMES.includes(stored) ? stored : null;
    } catch (error) {
      return null;
    }
  }

  function nativeInitial() {
    try {
      const bridge = window.NativeRouter;
      if (!bridge || typeof bridge.initialTheme !== "function") return null;
      const raw = bridge.initialTheme();
      const payload = typeof raw === "string" ? JSON.parse(raw) : raw;
      if (!payload || payload.ok !== true) return null;
      const data = payload.data || {};
      return THEMES.includes(data.preference) ? data : null;
    } catch (error) {
      return null;
    }
  }

  function prefersDark() {
    try {
      return window.matchMedia("(prefers-color-scheme: dark)").matches;
    } catch (error) {
      return true;
    }
  }

  const native = nativeInitial();
  let pref = storedPreference();
  if (!pref && native) pref = native.preference;
  if (!pref) pref = "auto";

  const theme = pref === "auto" ? (prefersDark() ? "dark" : "light") : pref;
  const color = theme === "light" ? LIGHT : DARK;
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.dataset.themePreference = pref;
  root.style.colorScheme = theme;

  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", color);

  try {
    window.localStorage.setItem(KEY, pref);
  } catch (error) {
    /* The preference still applies for this page load. */
  }

  try {
    if (
      window.NativeRouter &&
      typeof window.NativeRouter.setTheme === "function"
    ) {
      window.NativeRouter.setTheme(pref, theme, color);
    }
  } catch (error) {
    /* The browser version has no native system bars. */
  }

  window.__ontInitialTheme = { pref, theme };
})();
