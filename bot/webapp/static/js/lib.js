// Общие помощники: Preact, API, Telegram, форматирование, иконки, UI-кит.
export { html, render, useState, useEffect, useRef, useMemo, useCallback } from "/static/vendor/htm-preact-standalone.js";
import { html, useEffect, useState } from "/static/vendor/htm-preact-standalone.js";

export const tg = window.Telegram?.WebApp;

// ---------- глобальное состояние приложения (заполняет app.js) ----------
export const store = {
  push: () => {}, pop: () => {}, toast: () => {}, refresh: () => {}, setTab: () => {}, openSheet: () => {},
  closeSheet: () => {}, boot: null,
};

// ---------- API ----------
export async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: { "Content-Type": "application/json", "X-Init-Data": tg?.initData || "" },
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch { /* пустой ответ */ }
  if (!res.ok || data.ok === false) {
    const msg = data.error || `Ошибка ${res.status}`;
    throw new Error(msg);
  }
  if (data.coins !== undefined && store.boot) store.boot.coins = data.coins;
  if (data.gained) store.toast(`+${data.gained} 🪙`);
  (data.unlocked || []).forEach((a) => { store.toast(`${a.icon} Достижение: ${a.title}`, "ach"); haptic("success"); });
  return data;
}

export async function run(fn, okMsg) {
  try {
    const r = await fn();
    if (okMsg) store.toast(okMsg);
    return r;
  } catch (e) {
    store.toast(e.message || "Ошибка", "err");
    haptic("error");
    return null;
  }
}

export function haptic(kind = "light") {
  const h = tg?.HapticFeedback;
  if (!h) return;
  try {
    if (["success", "error", "warning"].includes(kind)) h.notificationOccurred(kind);
    else if (kind === "select") h.selectionChanged();
    else h.impactOccurred(kind);
  } catch { /* старый клиент */ }
}

export function useApi(path, deps = []) {
  const [state, set] = useState({ data: null, error: null, loading: true });
  const load = async () => {
    try { set({ data: await api(path), error: null, loading: false }); }
    catch (e) { set({ data: null, error: e.message, loading: false }); }
  };
  useEffect(() => { load(); }, deps);
  return [state.data, load, state.error, state.loading];
}

export function storage(key, value) {
  try {
    if (value === undefined) return JSON.parse(localStorage.getItem(key) || "null");
    localStorage.setItem(key, JSON.stringify(value));
  } catch { return null; }
  return value;
}

// ---------- время ----------
const WD = ["вс", "пн", "вт", "ср", "чт", "пт", "сб"];
const WD_FULL = ["Воскресенье", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"];
const MON = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];
export const WEEK = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
export const nowSec = () => Math.floor(Date.now() / 1000);

export function fmtDate(ts, { time = true, wd = true } = {}) {
  const d = new Date(ts * 1000);
  let s = `${d.getDate()} ${MON[d.getMonth()]}`;
  if (d.getFullYear() !== new Date().getFullYear()) s += ` ${d.getFullYear()}`;
  if (wd) s = `${WD[d.getDay()]}, ${s}`;
  if (time) s += ` · ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  return s;
}
export const fmtDay = (iso) => { const d = new Date(iso + "T12:00"); return `${WD_FULL[d.getDay()]}, ${d.getDate()} ${MON[d.getMonth()]}`; };
export const fmtShort = (ts) => { const d = new Date(ts * 1000); return `${d.getDate()} ${MON[d.getMonth()]}`; };

export function plural(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b > 1 && b < 5) return few;
  if (b === 1) return one;
  return many;
}

export function left(ts) {
  const s = ts - nowSec();
  const a = Math.abs(s);
  const d = Math.floor(a / 86400), h = Math.floor((a % 86400) / 3600), m = Math.floor((a % 3600) / 60);
  let t;
  if (d >= 1) t = `${d} ${plural(d, "день", "дня", "дней")}` + (d < 3 && h ? ` ${h} ч` : "");
  else if (h >= 1) t = `${h} ч` + (m ? ` ${m} мин` : "");
  else t = `${Math.max(m, 1)} мин`;
  return s >= 0 ? `через ${t}` : `просрочено на ${t}`;
}

export function urgency(ts) {
  const s = ts - nowSec();
  if (s < 0) return "hot";
  if (s < 86400) return "hot";
  if (s < 3 * 86400) return "blue";
  return "";
}

// <input type=datetime-local> <-> unix
export function toLocalInput(ts) {
  const d = new Date(ts * 1000);
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
export const fromLocalInput = (v) => (v ? Math.floor(new Date(v).getTime() / 1000) : 0);
export function atDays(days, h = 23, m = 59) {
  const d = new Date(); d.setDate(d.getDate() + days); d.setHours(h, m, 0, 0);
  return Math.floor(d.getTime() / 1000);
}

// безопасный мини-markdown для ответов ИИ: сначала экранируем, потом размечаем
export function md(text) {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|\s)\*(.+?)\*(?=\s|$)/g, "$1<i>$2</i>");
  const out = [];
  let list = null;
  const close = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^#{1,4}\s+(.*)/))) { close(); out.push(`<h3>${inline(m[1])}</h3>`); }
    else if ((m = line.match(/^\s*[-•*]\s+(.*)/))) { if (list !== "ul") { close(); out.push("<ul>"); list = "ul"; } out.push(`<li>${inline(m[1])}</li>`); }
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== "ol") { close(); out.push("<ol>"); list = "ol"; } out.push(`<li>${inline(m[1])}</li>`); }
    else if (!line.trim()) { close(); }
    else { close(); out.push(`<p>${inline(line)}</p>`); }
  }
  close();
  return out.join("");
}

// ---------- иконки (линейные, 24×24) ----------
const P = {
  home: "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z",
  study: "M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5zM4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5M8 7h8M8 11h6",
  heart: "M12 20s-7.5-4.6-9.3-9.2C1.4 7.4 3.6 4 7 4c2 0 3.3 1.1 5 3 1.7-1.9 3-3 5-3 3.4 0 5.6 3.4 4.3 6.8C19.5 15.4 12 20 12 20z",
  ruler: "M3 17 17 3l4 4L7 21zM7 13l2 2M10 10l2 2M13 7l2 2",
  paw: "M12 13c-3 0-6 3-6 5.5S8 21 12 21s6-.5 6-2.5S15 13 12 13zM6.5 11a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM17.5 11a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM9.5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM14.5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  plus: "M12 5v14M5 12h14",
  image: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M8.5 9.5h.01",
  check: "M5 12.5 10 17 19 7",
  chevron: "M9 5l7 7-7 7",
  back: "M15 5l-7 7 7 7",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  edit: "M4 20h4L19 9l-4-4L4 16zM14 6l4 4",
  calendar: "M4 6h16v15H4zM4 10h16M8 3v5M16 3v5",
  list: "M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01",
  sparkles: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z",
  wind: "M3 8h11a3 3 0 1 0-3-3M3 12h16a3 3 0 1 1-3 3M3 16h8",
  stretch: "M12 5a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM5 9l7-1 7 1M12 8v6l-4 8M12 14l4 8",
  moon: "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z",
  drop: "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z",
  send: "M4 12 20 4l-6 16-3-7z",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3",
  x: "M6 6l12 12M18 6 6 18",
  coin: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9 9.5c0-1 1.3-1.8 3-1.8s3 .8 3 1.8-1.3 1.6-3 1.8-3 .8-3 1.8 1.3 1.8 3 1.8 3-.8 3-1.8M12 6v1.7M12 16.3V18",
  stairs: "M3 20h5v-5h5v-5h5V5h3",
  ramp: "M3 19h18L3 9zM3 19v-3",
  sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
  sheet: "M5 3h10l4 4v14H5zM15 3v4h4",
  site: "M3 21V8l9-5 9 5v13zM9 21v-7h6v7",
  book: "M12 6c-2-1.5-5-2-8-2v15c3 0 6 .5 8 2 2-1.5 5-2 8-2V4c-3 0-6 .5-8 2zM12 6v15",
  mic: "M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zM19 11a7 7 0 0 1-14 0M12 18v3",
  bag: "M5 8h14l-1 13H6zM9 8V6a3 3 0 0 1 6 0v2",
  wall: "M3 5h18v14H3zM3 10h18M3 15h18M9 5v5M15 10v5M9 15v4",
  flag: "M5 21V4M5 4h11l-2 4 2 4H5",
  send2: "M22 2 11 13M22 2l-7 20-4-9-9-4z",
  refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
  settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 0 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
};
export function Icon({ name, size }) {
  return html`<svg viewBox="0 0 24 24" width=${size} height=${size} fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d=${P[name] || ""} /></svg>`;
}

// ---------- UI-кит ----------
export function Sheet({ title, children }) {
  return html`
    <div class="sheet-backdrop" onClick=${() => store.closeSheet()}></div>
    <div class="sheet" role="dialog">
      <div class="sheet-grip"></div>
      ${title && html`<h2 class="h2">${title}</h2>`}
      ${children}
    </div>`;
}

export function Check({ on, text, sub, onToggle, extra }) {
  return html`
    <div class=${"check" + (on ? " on" : "")} onClick=${() => { haptic("select"); onToggle(); }}>
      <div class="box"><${Icon} name="check" /></div>
      <div class="grow"><div class="check-text">${text}</div>${sub && html`<div class="tiny muted">${sub}</div>`}</div>
      ${extra}
    </div>`;
}

export function Segmented({ value, options, onChange }) {
  return html`<div class="segmented">${options.map(([v, label]) => html`
    <button class=${v === value ? "on" : ""} onClick=${() => { haptic("select"); onChange(v); }}>${label}</button>`)}</div>`;
}

export function Progress({ value, total, ok }) {
  const pct = total ? Math.round((100 * value) / total) : 0;
  return html`<div class=${"progress" + (ok ? " ok" : "")}><i style=${{ width: pct + "%" }}></i></div>`;
}

export function Empty({ big, text, children }) {
  return html`<div class="empty">${big && html`<div class="display">${big}</div>`}<div>${text}</div>${children}</div>`;
}

export function Spinner() { return html`<div class="loading" style="min-height:30vh"><div class="spinner"></div></div>`; }

export function Header({ title, sub, right }) {
  return html`<div class="row between" style="padding:22px 0 14px">
    <div class="grow"><h1 class="h1">${title}</h1>${sub && html`<div class="muted small" style="margin-top:6px">${sub}</div>`}</div>
    ${right}
  </div>`;
}

export function Switch({ on, onChange }) {
  return html`<button class=${"switch" + (on ? " on" : "")} onClick=${(e) => { e.stopPropagation(); haptic("select"); onChange(!on); }}></button>`;
}

export function useTick(ms = 30000) {
  const [, set] = useState(0);
  useEffect(() => { const t = setInterval(() => set((x) => x + 1), ms); return () => clearInterval(t); }, [ms]);
}
