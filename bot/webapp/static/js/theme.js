// Темы оформления и цвет акцента. Применяются мгновенно, сохраняются на сервере и локально.
import { tg, storage } from "./lib.js";

export const THEMES = [
  // id, название, [фон, карточка, текст], светлая?
  ["auto", "Как в Telegram", null, null],
  ["dark", "Ночная синяя", ["#07131b", "#0e1f2a", "#eef3f6"], false],
  ["light", "Светлая", ["#f3f5f7", "#ffffff", "#0b1620"], true],
  ["midnight", "Полночь", ["#100b26", "#1b1440", "#f1edff"], false],
  ["graphite", "Графит", ["#0d0d0f", "#18181b", "#f4f4f5"], false],
  ["paper", "Бумага", ["#f4eee3", "#fffaf1", "#2b241b"], true],
  ["forest", "Лес", ["#08140f", "#10231a", "#eaf5ee"], false],
];

export const ACCENTS = [
  ["blue", "Синий", "#4f8cff"],
  ["violet", "Лиловый", "#8b6cff"],
  ["pink", "Розовый", "#ff5c9a"],
  ["red", "Красный", "#ff4b4b"],
  ["orange", "Оранжевый", "#ff7a1a"],
  ["yellow", "Жёлтый", "#f5b400"],
  ["mint", "Мятный", "#22c993"],
  ["teal", "Бирюзовый", "#1fb6c9"],
];

const KEY = "kulman.theme";

export function currentPrefs() {
  return storage(KEY) || { theme: "auto", accent: "blue" };
}

function systemLight() {
  if (tg?.initData) return tg.colorScheme === "light";
  return window.matchMedia?.("(prefers-color-scheme: light)").matches;
}

export function resolveTheme(theme) {
  if (!theme || theme === "auto") return systemLight() ? "light" : "dark";
  return theme;
}

export function applyTheme({ theme, accent } = currentPrefs()) {
  const root = document.documentElement;
  const resolved = resolveTheme(theme);
  root.dataset.theme = resolved;
  const isLight = THEMES.find((t) => t[0] === resolved)?.[3];
  const color = (ACCENTS.find((a) => a[0] === accent) || ACCENTS[0])[2];
  root.style.setProperty("--accent", color);
  // в светлых темах акцент чуть темнее для читаемости текста, в тёмных — светлее
  root.style.setProperty("--accent-2", isLight ? `color-mix(in srgb, ${color} 80%, #000)` : `color-mix(in srgb, ${color} 70%, #fff)`);
  root.style.setProperty("--accent-soft", `color-mix(in srgb, ${color} ${isLight ? 12 : 16}%, transparent)`);
  const bg = getComputedStyle(root).getPropertyValue("--bg").trim();
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", bg);
  try { tg?.setHeaderColor(bg); tg?.setBackgroundColor(bg); tg?.setBottomBarColor?.(bg); } catch { /* старый клиент */ }
}

export function savePrefs(prefs) {
  const merged = { ...currentPrefs(), ...prefs };
  storage(KEY, merged);
  applyTheme(merged);
  return merged;
}

// если тема «как в Telegram» — следим за переключением темы в самом Telegram
tg?.onEvent?.("themeChanged", () => { if (currentPrefs().theme === "auto") applyTheme(); });
window.matchMedia?.("(prefers-color-scheme: light)").addEventListener?.("change", () => {
  if (currentPrefs().theme === "auto") applyTheme();
});
