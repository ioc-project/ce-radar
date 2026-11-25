const THEME_STORAGE_KEY = "detective-theme";

export type ColorTheme = "dark" | "light";

export function readStoredTheme(): ColorTheme {
  if (typeof window === "undefined") {
    return "dark";
  }
  try {
    return window.localStorage.getItem(THEME_STORAGE_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

export function applyTheme(theme: ColorTheme): void {
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // The applied theme remains active for this page.
  }
}
