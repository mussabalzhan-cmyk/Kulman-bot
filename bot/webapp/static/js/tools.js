// Расчёты и помощь: масштаб, лестница, пандус, солнце, форматы, ТЭП, база знаний, ИИ.
import { html, useState, useEffect, useRef, useMemo, store, api, run, haptic, Icon, Header, Empty, md, storage } from "./lib.js";
import { KB, KB_GROUPS, SCALES, PAPER, CITIES } from "./data.js";

const TOOLS = [
  ["scale", "Масштаб", "натура ⇄ чертёж", "ruler", ""],
  ["stairs", "Лестница", "ступени по Блонделю", "stairs", ""],
  ["ramp", "Пандус", "длина и площадки", "ramp", ""],
  ["sun", "Солнце", "высота, тени, инсоляция", "sun", "hot"],
  ["paper", "Формат листа", "влезет ли в масштаб", "sheet", ""],
  ["site", "ТЭП участка", "плотность, застройка", "site", "ok"],
  ["kb", "База знаний", "термины и нормы", "book", ""],
  ["ai", "ИИ-ревьюер", "разбор концепции", "sparkles", "hot"],
  ["defense", "Тренажёр защиты", "вопросы комиссии", "mic", "hot"],
];

export function ToolsTab({ boot }) {
  const open = (id) => store.push(SCREENS[id], {});
  return html`<div class="fade-in">
    <${Header} title="Расчёты" sub="Быстрые инструменты архитектора" />
    <div class="grid2">${TOOLS.map(([id, title, sub, icon, tone]) => html`
      <button class=${"tile " + tone} onClick=${() => open(id)}><div class="tile-icon"><${Icon} name=${icon} /></div>
        <div class="tile-title">${title}</div><div class="tile-sub">${sub}</div></button>`)}</div>
    ${!boot.ai && html`<div class="notice" style="margin-top:14px">ИИ работает в офлайн-режиме (типовые вопросы). Чтобы включить полноценный разбор, добавь бесплатный ключ <b>GEMINI_API_KEY</b> (aistudio.google.com) в настройки бота.</div>`}
  </div>`;
}

const num = (v) => { const n = parseFloat(String(v).replace(",", ".")); return Number.isFinite(n) ? n : 0; };
const fmt = (n, d = 2) => (Number.isFinite(n) ? (Math.round(n * 10 ** d) / 10 ** d).toLocaleString("ru-RU") : "—");
function NumField({ label, value, onInput, suffix }) {
  return html`<label class="field"><span>${label}</span><div class="scale-row">
    <input type="number" inputmode="decimal" value=${value} onInput=${(e) => onInput(e.target.value)} />${suffix && html`<span class="muted" style="min-width:28px">${suffix}</span>`}</div></label>`;
}

// ---------- масштаб ----------
const UNITS = { мм: 1, см: 10, м: 1000 };
function ScaleTool() {
  const [value, setValue] = useState("12");
  const [unit, setUnit] = useState("м");
  const [scale, setScale] = useState(100);
  const [custom, setCustom] = useState("");
  const [dir, setDir] = useState("toPaper");
  const k = custom ? num(custom) || 1 : scale;
  const mm = num(value) * UNITS[unit];
  const result = dir === "toPaper" ? mm / k : mm * k;
  const show = (x) => (x >= 1000 ? `${fmt(x / 1000, 3)} м` : x >= 10 ? `${fmt(x / 10, 2)} см` : `${fmt(x, 2)} мм`);
  return html`<div class="fade-in"><${Header} title="Масштаб" sub="Перевод размеров в чертёж и обратно" />
    <div class="segmented" style="margin-bottom:14px">
      <button class=${dir === "toPaper" ? "on" : ""} onClick=${() => setDir("toPaper")}>Натура → чертёж</button>
      <button class=${dir === "toReal" ? "on" : ""} onClick=${() => setDir("toReal")}>Чертёж → натура</button></div>
    <div class="card">
      <div class="field"><span>${dir === "toPaper" ? "Реальный размер" : "Размер на чертеже"}</span>
        <div class="scale-row"><input type="number" inputmode="decimal" value=${value} onInput=${(e) => setValue(e.target.value)} />
          ${Object.keys(UNITS).map((u) => html`<button class=${"chip" + (u === unit ? " on" : "")} onClick=${() => setUnit(u)}>${u}</button>`)}</div></div>
      <div class="field"><span>Масштаб</span><div class="chips">${SCALES.map((s) => html`<button class=${"chip" + (!custom && s === scale ? " on" : "")}
        onClick=${() => { setCustom(""); setScale(s); haptic("select"); }}>1:${s}</button>`)}</div></div>
      <label class="field" style="margin:0"><span>Свой знаменатель</span><input type="number" value=${custom} placeholder="например, 75" onInput=${(e) => setCustom(e.target.value)} /></label>
    </div>
    <div class="card center" style="padding:28px 18px">
      <div class="label accent">${dir === "toPaper" ? "На чертеже" : "В натуре"} · 1:${k}</div>
      <div class="big-num" style="margin-top:10px">${show(result)}</div>
      <div class="muted small" style="margin-top:6px">${fmt(result, 2)} мм</div>
    </div>
    <div class="card"><div class="label" style="margin-bottom:6px">В других масштабах</div>
      ${[20, 50, 100, 200, 500].filter((s) => s !== k).map((s) => html`<div class="kv"><span class="muted">1:${s}</span><b>${show(dir === "toPaper" ? mm / s : mm * s)}</b></div>`)}</div>
  </div>`;
}

// ---------- лестница ----------
function StairsTool() {
  const [H, setH] = useState("3300");
  const [target, setTarget] = useState("160");
  const [marches, setMarches] = useState(2);
  const h0 = num(H), t = num(target) || 160;
  const n = Math.max(1, Math.round(h0 / t));
  const h = h0 / n;
  const b = Math.round(620 - 2 * h);
  const perMarch = Math.ceil(n / marches);
  const length = (perMarch - 1) * b;
  const angle = (Math.atan(h / b) * 180) / Math.PI;
  const warn = [];
  if (h > 180) warn.push("Ступень выше 180 мм — неудобно и не по нормам для большинства зданий");
  if (h < 135) warn.push("Ступень ниже 135 мм — шаг сбивается");
  if (perMarch > 18) warn.push("Больше 18 подъёмов в марше — добавь марш или площадку");
  if (perMarch < 3) warn.push("Меньше 3 подъёмов в марше — лучше пандус или больше ступеней");
  return html`<div class="fade-in"><${Header} title="Лестница" sub="2h + b ≈ 620 мм (формула Блонделя)" />
    <div class="card">
      <${NumField} label="Высота этажа (от пола до пола)" value=${H} onInput=${setH} suffix="мм" />
      <${NumField} label="Желаемая высота ступени" value=${target} onInput=${setTarget} suffix="мм" />
      <div class="field" style="margin:0"><span>Маршей на этаж</span><div class="chips">${[1, 2, 3].map((m) => html`
        <button class=${"chip" + (marches === m ? " on" : "")} onClick=${() => setMarches(m)}>${m}</button>`)}</div></div>
    </div>
    <div class="grid2" style="margin-top:10px">
      <div class="card"><div class="stat"><b>${n}</b><span>подъёмов всего</span></div></div>
      <div class="card"><div class="stat"><b>${fmt(h, 1)}</b><span>высота ступени, мм</span></div></div>
      <div class="card"><div class="stat"><b>${b}</b><span>проступь, мм</span></div></div>
      <div class="card"><div class="stat"><b>${fmt(angle, 1)}°</b><span>уклон марша</span></div></div>
    </div>
    <div class="card"><div class="kv"><span class="muted">Подъёмов в марше</span><b>${perMarch}</b></div>
      <div class="kv"><span class="muted">Длина марша в плане</span><b>${fmt(length / 1000, 2)} м</b></div>
      <div class="kv"><span class="muted">Проверка 2h + b</span><b>${fmt(2 * h + b, 0)} мм</b></div></div>
    ${warn.map((w) => html`<div class="notice hot" style="margin-top:10px">${w}</div>`)}
    <div class="tiny muted" style="margin-top:12px">Ориентировочно. Ширину марша, ограждения и уклон сверь с СП РК по типу здания.</div>
  </div>`;
}

// ---------- пандус ----------
function RampTool() {
  const [H, setH] = useState("600");
  const [slope, setSlope] = useState(20);
  const h = num(H);
  const length = (h * slope) / 1000;
  const flights = Math.max(1, Math.ceil(h / 800));
  const landings = flights - 1;
  const total = length + landings * 1.5;
  return html`<div class="fade-in"><${Header} title="Пандус" sub="Для маломобильных групп населения" />
    <div class="card"><${NumField} label="Перепад высот" value=${H} onInput=${setH} suffix="мм" />
      <div class="field" style="margin:0"><span>Уклон</span><div class="chips">${[[20, "1:20 · 5%"], [16, "1:16 · 6,25%"], [12, "1:12 · 8%"]].map(([s, l]) => html`
        <button class=${"chip" + (slope === s ? " on" : "")} onClick=${() => setSlope(s)}>${l}</button>`)}</div></div></div>
    <div class="card center" style="padding:26px"><div class="label accent">Длина наклонной части</div>
      <div class="big-num" style="margin-top:8px">${fmt(length, 2)} м</div></div>
    <div class="card"><div class="kv"><span class="muted">Маршей (подъём ≤ 0,8 м)</span><b>${flights}</b></div>
      <div class="kv"><span class="muted">Промежуточных площадок 1,5 м</span><b>${landings}</b></div>
      <div class="kv"><span class="muted">Общая длина с площадками</span><b>${fmt(total, 2)} м</b></div></div>
    ${slope === 12 && h > 200 && html`<div class="notice hot" style="margin-top:10px">1:12 обычно допустим только при небольшом перепаде — для ${h} мм лучше 1:20.</div>`}
    <div class="tiny muted" style="margin-top:12px">Ориентир; проверь по СП РК о доступности для МГН. Ширина пандуса — от 1,0 м, площадки вверху и внизу — от 1,5×1,5 м.</div>
  </div>`;
}

// ---------- солнце ----------
function SunTool() {
  const [lat, setLat] = useState(43.24);
  const today = new Date();
  const [date, setDate] = useState(today.toISOString().slice(0, 10));
  const [hb, setHb] = useState("12");
  const d = new Date(date + "T12:00");
  const N = Math.round((d - new Date(d.getFullYear(), 0, 0)) / 86400000);
  const decl = 23.44 * Math.sin(((2 * Math.PI) / 365) * (284 + N));
  const rad = Math.PI / 180;
  const noon = 90 - lat + decl;
  const cosH = -Math.tan(lat * rad) * Math.tan(decl * rad);
  const dayLen = cosH <= -1 ? 24 : cosH >= 1 ? 0 : (2 * Math.acos(cosH)) / rad / 15;
  const az = Math.acos(Math.max(-1, Math.min(1, Math.sin(decl * rad) / Math.cos(lat * rad)))) / rad;
  const shadow = noon > 0 ? num(hb) / Math.tan(noon * rad) : Infinity;
  const ORIENT = [
    ["Юг", "Солнце почти весь день, зимой — максимум тепла. Летом нужны козырьки/ламели."],
    ["Восток", "Утреннее солнце — хорошо для спален и учебных аудиторий."],
    ["Запад", "Вечернее низкое солнце — летом перегрев, нужны вертикальные жалюзи."],
    ["Север", "Без прямого солнца, ровный свет — мастерские, студии, технические помещения."],
  ];
  return html`<div class="fade-in"><${Header} title="Солнце" sub="Высота солнца, длина тени, ориентация" />
    <div class="card"><div class="field"><span>Город</span><div class="chips">${CITIES.map(([c, l]) => html`
      <button class=${"chip" + (lat === l ? " on" : "")} onClick=${() => setLat(l)}>${c}</button>`)}</div></div>
      <label class="field"><span>Дата</span><input type="date" value=${date} onInput=${(e) => setDate(e.target.value)} /></label>
      <div class="chips" style="margin:-4px 0 14px">${[["22 дек", "12-22"], ["21 мар", "03-21"], ["22 июн", "06-22"]].map(([l, md2]) => html`
        <button class="chip" onClick=${() => setDate(`${today.getFullYear()}-${md2}`)}>${l}</button>`)}</div>
      <${NumField} label="Высота здания" value=${hb} onInput=${setHb} suffix="м" /></div>
    <div class="grid2" style="margin-top:10px">
      <div class="card"><div class="stat"><b>${fmt(noon, 1)}°</b><span>высота солнца в полдень</span></div></div>
      <div class="card"><div class="stat"><b>${fmt(dayLen, 1)} ч</b><span>долгота дня</span></div></div>
      <div class="card"><div class="stat"><b>${Number.isFinite(shadow) ? fmt(shadow, 1) + " м" : "—"}</b><span>тень в полдень</span></div></div>
      <div class="card"><div class="stat"><b>${fmt(az, 0)}°</b><span>азимут восхода от севера</span></div></div>
    </div>
    <div class="card"><div class="label" style="margin-bottom:6px">Ориентация фасадов</div>
      ${ORIENT.map(([o, t]) => html`<div class="kv" style="display:block"><b>${o}</b><div class="small muted">${t}</div></div>`)}</div>
    <div class="tiny muted" style="margin-top:12px">Астрономическая оценка без рельефа и соседних зданий. Нормативную инсоляцию считай по методике СП РК.</div>
  </div>`;
}

// ---------- формат листа ----------
function PaperTool() {
  const [w, setW] = useState("48");
  const [l, setL] = useState("24");
  const [margin, setMargin] = useState("20");
  const [fmtKey, setFmt] = useState("A1");
  const [, pw, ph] = PAPER.find((p) => p[0] === fmtKey);
  const m = num(margin);
  const fit = (s) => {
    const a = (num(w) * 1000) / s, b = (num(l) * 1000) / s;
    const W = Math.max(pw, ph) - 2 * m, Hh = Math.min(pw, ph) - 2 * m;
    return (Math.max(a, b) <= W && Math.min(a, b) <= Hh) ? [a, b] : null;
  };
  const best = SCALES.filter((s) => s >= 20).find((s) => fit(s));
  return html`<div class="fade-in"><${Header} title="Формат листа" sub="Какой масштаб влезет на лист" />
    <div class="card"><div class="grid2"><${NumField} label="Длина объекта" value=${w} onInput=${setW} suffix="м" />
      <${NumField} label="Ширина объекта" value=${l} onInput=${setL} suffix="м" /></div>
      <div class="field"><span>Формат</span><div class="chips">${PAPER.map(([k, a, b]) => html`
        <button class=${"chip" + (fmtKey === k ? " on" : "")} onClick=${() => setFmt(k)}>${k} · ${a}×${b}</button>`)}</div></div>
      <${NumField} label="Поля с каждой стороны" value=${margin} onInput=${setMargin} suffix="мм" /></div>
    <div class="card center" style="padding:26px"><div class="label accent">Самый крупный масштаб на ${fmtKey}</div>
      <div class="big-num" style="margin-top:8px">${best ? "1:" + best : "не влезает"}</div>
      ${best && html`<div class="muted small" style="margin-top:6px">${fit(best).map((x) => fmt(x, 0)).join(" × ")} мм на листе</div>`}</div>
    <div class="card">${SCALES.filter((s) => s >= 20).map((s) => { const f = fit(s); return html`<div class="kv">
      <span class=${f ? "" : "muted"}>1:${s}</span><b class=${f ? "" : "faint"}>${f ? f.map((x) => fmt(x, 0)).join(" × ") + " мм" : "не влезает"}</b></div>`; })}</div>
  </div>`;
}

// ---------- ТЭП ----------
function SiteTool() {
  const [site, setSite] = useState("5000");
  const [built, setBuilt] = useState("1200");
  const [floors, setFloors] = useState("4");
  const [green, setGreen] = useState("1500");
  const S = num(site), Sb = num(built), F = num(floors) || 1, G = num(green);
  const total = Sb * F;
  return html`<div class="fade-in"><${Header} title="ТЭП участка" sub="Технико-экономические показатели" />
    <div class="card"><${NumField} label="Площадь участка" value=${site} onInput=${setSite} suffix="м²" />
      <${NumField} label="Площадь застройки (пятно)" value=${built} onInput=${setBuilt} suffix="м²" />
      <${NumField} label="Этажность (средняя)" value=${floors} onInput=${setFloors} />
      <${NumField} label="Площадь озеленения" value=${green} onInput=${setGreen} suffix="м²" /></div>
    <div class="grid2" style="margin-top:10px">
      <div class="card"><div class="stat"><b>${S ? fmt((100 * Sb) / S, 1) : "—"}%</b><span>процент застройки</span></div></div>
      <div class="card"><div class="stat"><b>${S ? fmt(total / S, 2) : "—"}</b><span>коэфф. плотности</span></div></div>
      <div class="card"><div class="stat"><b>${S ? fmt((100 * G) / S, 1) : "—"}%</b><span>озеленение</span></div></div>
      <div class="card"><div class="stat"><b>${fmt(total, 0)}</b><span>общая площадь, м² (≈)</span></div></div>
    </div>
    <div class="tiny muted" style="margin-top:12px">Общая площадь здесь — пятно × этажность (грубая оценка). Предельные значения — по градостроительному регламенту участка.</div>
  </div>`;
}

// ---------- база знаний ----------
function KBScreen() {
  const [q, setQ] = useState("");
  const [group, setGroup] = useState(null);
  const list = KB.filter(([g, t, d]) => (!group || g === group) && (!q || (t + " " + d).toLowerCase().includes(q.toLowerCase())));
  return html`<div class="fade-in"><${Header} title="База знаний" sub="Шпаргалки: термины, нормы-ориентиры, подача" />
    <input value=${q} onInput=${(e) => setQ(e.target.value)} placeholder="Поиск: инсоляция, пандус, масштаб…" />
    <div class="chips scroll" style="margin-top:12px"><button class=${"chip" + (!group ? " on" : "")} onClick=${() => setGroup(null)}>Все</button>
      ${KB_GROUPS.map((g) => html`<button class=${"chip" + (group === g ? " on" : "")} onClick=${() => setGroup(g)}>${g}</button>`)}</div>
    <div class="section">${list.length ? list.map(([g, t, d]) => html`<div class="card tight">
      <div class="row between"><div class="h3">${t}</div><span class="tiny faint">${g}</span></div>
      <div class="small muted" style="margin-top:6px">${d}</div></div>`) : html`<${Empty} text="Ничего не найдено" />`}</div>
    <div class="tiny muted" style="margin-top:12px">Нормы — справочные ориентиры. Для проекта проверяй актуальные СП и СН Республики Казахстан.</div>
  </div>`;
}

// ---------- ИИ ----------
const PROJECT_KEY = "kulman.project";
function ProjectForm({ project, setProject }) {
  const f = (k, label, ph, area) => html`<label class="field"><span>${label}</span>
    ${area ? html`<textarea rows="4" value=${project[k] || ""} placeholder=${ph} onInput=${(e) => setProject({ ...project, [k]: e.target.value })} />`
      : html`<input value=${project[k] || ""} placeholder=${ph} onInput=${(e) => setProject({ ...project, [k]: e.target.value })} />`}</label>`;
  return html`<div class="card">
    ${f("title", "Название проекта", "Например: Детская библиотека в микрорайоне")}
    ${f("type", "Тип объекта и масштаб", "Общественное здание, 2 этажа, ~1500 м²")}
    ${f("site", "Участок и контекст", "Угловой участок у парка, рядом школа, уклон на юг", true)}
    ${f("concept", "Концепция и идея", "Что главное в проекте? Как родилась форма?", true)}
    ${f("worry", "Что беспокоит (необязательно)", "Например: не уверен(а) в планировке второго этажа")}
  </div>`;
}

// ---------- фото работы ----------
// Фото сжимаются прямо в телефоне (до 1280 px, JPEG) и живут только в памяти, пока открыто приложение.
const MAX_PHOTOS = 3;
let sharedPhotos = [];
function shrinkPhoto(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      const k = Math.min(1, 1280 / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      resolve(c.toDataURL("image/jpeg", 0.8));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("Не удалось открыть фото — выбери JPG или PNG")); };
    img.src = url;
  });
}
function usePhotos() {
  const [photos, set] = useState(sharedPhotos);
  return [photos, (p) => { sharedPhotos = p; set(p); }];
}
function PhotoPicker({ photos, setPhotos }) {
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const add = async (e) => {
    const files = [...e.target.files].slice(0, MAX_PHOTOS - photos.length);
    e.target.value = "";
    if (!files.length) return;
    setBusy(true);
    const done = await run(() => Promise.all(files.map(shrinkPhoto)));
    setBusy(false);
    if (done) { setPhotos([...photos, ...done]); haptic("light"); }
  };
  return html`<div class="card" style="margin-top:12px">
    <div style="font-size:13px;font-weight:700;color:var(--muted);margin-bottom:10px">Фото работы (необязательно)</div>
    ${photos.length > 0 && html`<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px">${photos.map((src, i) => html`
      <div style="position:relative;width:88px;height:88px">
        <img src=${src} alt=${"Фото " + (i + 1)} style="width:100%;height:100%;object-fit:cover;border-radius:12px;display:block;box-shadow:0 0 0 1px rgba(128,128,128,.35)" />
        <button aria-label="Убрать фото" onClick=${() => setPhotos(photos.filter((_, j) => j !== i))}
          style="position:absolute;top:-7px;right:-7px;width:26px;height:26px;border-radius:50%;border:0;background:var(--hot);color:#fff;font-size:16px;line-height:1;padding:0">×</button>
      </div>`)}</div>`}
    <input ref=${input} type="file" accept="image/*" multiple style="display:none" onChange=${add} />
    ${photos.length < MAX_PHOTOS && html`<button class="btn block" disabled=${busy} onClick=${() => input.current?.click()}>
      <${Icon} name="image" /> ${busy ? "Обрабатываю…" : photos.length ? "Добавить ещё фото" : "Добавить фото"}</button>`}
    <div class="tiny muted" style="margin-top:8px">Планшет, чертежи, эскиз или макет — до ${MAX_PHOTOS} фото. ИИ разберёт то, что на них видно.</div>
  </div>`;
}

function AIReview() {
  const [project, setP] = useState(storage(PROJECT_KEY) || {});
  const [photos, setPhotos] = usePhotos();
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState(null);
  const setProject = (p) => { setP(p); storage(PROJECT_KEY, p); };
  const ask = async () => {
    setBusy(true); setAnswer(null);
    const r = await run(() => api("/ai/review", { method: "POST", body: { project, images: photos } }));
    setBusy(false);
    if (r) { setAnswer(r.text); haptic("success"); }
  };
  return html`<div class="fade-in"><${Header} title="ИИ-ревьюер" sub="Разбор концепции глазами комиссии" />
    <${ProjectForm} project=${project} setProject=${setProject} />
    <${PhotoPicker} photos=${photos} setPhotos=${setPhotos} />
    <button class="btn primary block" style="margin-top:12px" disabled=${busy} onClick=${ask}>${busy ? "Думаю… (до минуты)" : "Получить разбор"}</button>
    ${answer && html`<div class="card md" style="margin-top:14px" dangerouslySetInnerHTML=${{ __html: md(answer) }}></div>
      <button class="btn block" style="margin-top:10px" onClick=${() => store.push(DefenseTrainer)}><${Icon} name="mic" /> Потренировать защиту</button>`}
    <div class="tiny muted" style="margin-top:12px">ИИ может ошибаться. Это тренировка мышления, а не замена руководителю.</div>
  </div>`;
}

function DefenseTrainer() {
  const [project, setP] = useState(storage(PROJECT_KEY) || {});
  const [msgs, setMsgs] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [photos, setPhotos] = usePhotos();
  const bottom = useRef(null);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs.length, busy]);
  const send = async (history) => {
    setBusy(true);
    const r = await run(() => api("/ai/defense", { method: "POST", body: { project, messages: history, images: photos } }));
    setBusy(false);
    if (r) setMsgs([...history, { role: "assistant", content: r.text }]);
  };
  const start = () => { storage(PROJECT_KEY, project); setMsgs([]); send([]); };
  const answer = () => {
    if (!text.trim()) return;
    const h = [...msgs, { role: "user", content: text }];
    setMsgs(h); setText(""); send(h);
  };
  if (!msgs.length && !busy) {
    return html`<div class="fade-in"><${Header} title="Тренажёр защиты" sub="5 вопросов комиссии — отвечай как на защите" />
      <${ProjectForm} project=${project} setProject=${setP} />
      <${PhotoPicker} photos=${photos} setPhotos=${setPhotos} />
      <button class="btn primary block" style="margin-top:12px" onClick=${start}>Начать защиту</button>
      <div class="tiny muted center" style="margin-top:10px">Совет: отвечай вслух, а потом коротко запиши — так лучше запоминается.</div>
    </div>`;
  }
  return html`<div class="fade-in"><${Header} title="Защита" sub=${project.title || "Тренировка"} />
    <div class="col">${msgs.map((m) => html`<div class=${"bubble " + (m.role === "user" ? "me" : "them")}>
      ${m.role === "user" ? m.content : html`<div class="md" dangerouslySetInnerHTML=${{ __html: md(m.content) }}></div>`}</div>`)}
      ${busy && html`<div class="bubble them muted">Комиссия совещается…</div>`}</div>
    <div ref=${bottom}></div>
    <div class="pill-input" style="margin-top:14px"><textarea rows="2" style="min-height:52px" value=${text} placeholder="Твой ответ…" onInput=${(e) => setText(e.target.value)} />
      <button class="btn primary" disabled=${busy} onClick=${answer}><${Icon} name="send" /></button></div>
    <button class="btn ghost block" style="margin-top:8px" onClick=${() => setMsgs([])}>Начать заново</button>
  </div>`;
}

const SCREENS = {
  scale: ScaleTool, stairs: StairsTool, ramp: RampTool, sun: SunTool, paper: PaperTool, site: SiteTool,
  kb: KBScreen, ai: AIReview, defense: DefenseTrainer,
};
