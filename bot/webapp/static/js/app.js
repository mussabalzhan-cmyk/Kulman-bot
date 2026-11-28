// Оболочка приложения: навигация, вкладки, главная.
import {
  html, render, useState, useEffect, useRef, tg, store, api, run, haptic, Icon, Sheet,
  fmtDate, left, plural, nowSec, fmtShort, useTick, Empty,
} from "./lib.js";
import { StudyTab, DeadlineScreen, AddDeadlineSheet, ChecklistsScreen } from "./study.js";
import { CareTab, CheckinSheet, BreathScreen, WarmupScreen, ZombieSheet, SupportCard } from "./care.js";
import { ToolsTab } from "./tools.js";
import { PetTab, PetSVG, petLine } from "./pet.js";
import { applyTheme } from "./theme.js";
import { SettingsScreen, syncPrefsFromServer } from "./settings.js";

const TABS = [
  ["home", "Главная", "home"], ["study", "Учёба", "study"], ["care", "Забота", "heart"],
  ["tools", "Расчёты", "ruler"], ["pet", "Питомец", "paw"],
];

// ---------- главная ----------

function countdownParts(ts) {
  const s = Math.max(0, ts - nowSec());
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d >= 1) return [[d, plural(d, "день", "дня", "дней")], [String(h).padStart(2, "0"), "часов"]];
  return [[h, plural(h, "час", "часа", "часов")], [String(m).padStart(2, "0"), "мин"]];
}

// Аксонометрия «здания» — светящаяся линия, как трасса у гоночных приложений
function HeroArt() {
  return html`<svg class="hero-art" viewBox="0 0 300 220">
    <polygon points="40,150 140,200 260,140 160,90" />
    <polyline points="40,150 40,80 140,130 140,200" />
    <polyline points="140,130 200,100 200,60 100,10 40,40 40,80" />
    <polyline points="200,100 260,70 260,140" />
    <line x1="100" y1="10" x2="100" y2="50" class="thin" />
    <line x1="100" y1="50" x2="40" y2="80" class="thin" />
    <line x1="100" y1="50" x2="200" y2="100" class="thin" />
    <polyline points="200,60 260,30 260,70" class="thin" />
    <line x1="160" y1="90" x2="160" y2="160" class="thin" />
  </svg>`;
}

function StageTimeline({ d }) {
  const stages = d.stages || [];
  if (!stages.length) return null;
  const cur = stages.findIndex((s) => !s.done);
  return html`<div class="timeline">${stages.map((s, i) => html`
    <div class=${"tl-step" + (s.done ? " done" : "") + (i === cur ? " current" : "")}>
      <div class="tl-dot"></div>
      <div class="tl-name">${s.title.split(/[,:(—]/)[0].slice(0, 22)}</div>
      ${s.due && html`<div class="tl-date">${fmtShort(s.due)}</div>`}
    </div>`)}</div>`;
}

function Hero({ boot }) {
  useTick(30000);
  const d = boot.next;
  if (!d) {
    return html`<div class="hero">
      <div class="hero-glow"></div><${HeroArt} />
      <div class="label accent">● Ближайших дедлайнов нет</div>
      <div class="count"><div class="count-row"><div class="count-num">0</div><div class="count-unit">задач</div></div></div>
      <div class="hero-title"><h1 class="h1">Свободное время</h1>
        <div class="muted" style="margin-top:8px">Добавь дедлайн или просто отдохни — это тоже часть работы.</div>
        <button class="btn primary" style="margin-top:16px" onClick=${() => store.openSheet(html`<${AddDeadlineSheet} />`)}>
          <${Icon} name="plus" /> Добавить дедлайн</button>
      </div>
    </div>`;
  }
  const parts = countdownParts(d.due);
  return html`<div class="hero" onClick=${() => store.push(DeadlineScreen, { id: d.id })}>
    <div class="hero-glow"></div><${HeroArt} />
    <div class="label accent">● До сдачи · ${d.kind_name}</div>
    <div class="count">${parts.map(([n, u]) => html`
      <div class="count-row"><div class="count-num mono">${n}</div><div class="count-unit">${u}</div></div>`)}
    </div>
    <div class="hero-title">
      <h1 class="h1">${d.title}</h1>
      <div class="muted" style="margin-top:8px">${[d.subject, fmtDate(d.due)].filter(Boolean).join(" · ")}</div>
    </div>
  </div>`;
}

function StagesCard({ d }) {
  if (!d) return null;
  const has = d.stages_total > 0;
  return html`<div class="card click" style="margin-top:22px" onClick=${() => store.push(DeadlineScreen, { id: d.id })}>
    <div class="row between">
      <div class="label">Этапы проекта</div>
      <div class="small" style="font-weight:700">${has ? `${d.stages_done} из ${d.stages_total}` : "не разбит"}</div>
    </div>
    ${has ? html`<${StageTimeline} d=${d} />` : html`<div class="muted small" style="margin-top:10px">
      Разбей работу на этапы: концепция → аналоги → чертежи → макет → подача. Так проще начать.</div>`}
  </div>`;
}

function TodayCard({ boot }) {
  const cls = boot.classes_today || [];
  return html`<div class="card">
    <div class="row between">
      <div class="label">Сегодня</div>
      ${boot.week && html`<span class="chip blue">${boot.week}-я неделя · ${boot.parity}</span>`}
    </div>
    ${cls.length ? html`<div style="margin-top:8px">${cls.map((c) => html`
      <div class="kv"><span>${c.subject || "Пара"}${c.room ? html` <span class="muted">· ${c.room}</span>` : ""}</span>
      <b class="mono">${c.start}${c.end ? "–" + c.end : ""}</b></div>`)}</div>`
      : html`<div class="muted small" style="margin-top:10px">Пар нет${boot.counts.today ? "" : " и дедлайнов тоже"} 🌿</div>`}
    ${boot.counts.overdue > 0 && html`<div class="notice hot" style="margin-top:12px">
      Просрочено: <b>${boot.counts.overdue}</b> — перенеси срок или отметь сданным, без самокритики.</div>`}
  </div>`;
}

function CheckinCard({ boot }) {
  const ci = boot.checkin;
  const [water, setWater] = useState(ci?.water || 0);
  useEffect(() => setWater(ci?.water || 0), [ci?.water]);
  const add = async (delta) => {
    haptic("light");
    const r = await run(() => api("/water", { method: "POST", body: { delta } }));
    if (r) setWater(r.water);
  };
  return html`<div class="card">
    <div class="row between">
      <div class="label">Как ты?</div>
      ${ci?.stress ? html`<button class="chip" onClick=${() => store.openSheet(html`<${CheckinSheet} />`)}>Изменить</button>` : ""}
    </div>
    ${ci?.stress ? html`<div class="grid3" style="margin-top:12px">
        <div class="stat"><b>${ci.stress}/5</b><span>стресс</span></div>
        <div class="stat"><b>${ci.sleep ?? "—"}</b><span>часов сна</span></div>
        <div class="stat"><b>${ci.energy}/5</b><span>энергия</span></div></div>`
      : html`<div style="margin-top:10px"><div class="muted small">30 секунд: стресс, сон, энергия, еда. Помогает заметить выгорание заранее.</div>
        <button class="btn primary block" style="margin-top:12px" onClick=${() => store.openSheet(html`<${CheckinSheet} />`)}>Отметить состояние</button></div>`}
    <div class="divider"></div>
    <div class="row between">
      <div><div class="h3">Вода</div><div class="tiny muted">${water} из 8 стаканов</div></div>
      <div class="stepper"><button onClick=${() => add(-1)}>−</button><b class="mono">${water}</b><button onClick=${() => add(1)}>+</button></div>
    </div>
    <div class="water-dots" style="margin-top:10px">${Array.from({ length: 8 }, (_, i) => html`<i class=${i < water ? "on" : ""}></i>`)}</div>
  </div>`;
}

function QuickActions({ boot }) {
  const zombie = boot.user.zombie_until;
  return html`<div class="grid2">
    <button class="tile" onClick=${() => store.push(BreathScreen)}><div class="tile-icon"><${Icon} name="wind" /></div>
      <div class="tile-title">Подышать</div><div class="tile-sub">4-7-8, квадрат</div></button>
    <button class="tile ok" onClick=${() => store.push(WarmupScreen)}><div class="tile-icon"><${Icon} name="stretch" /></div>
      <div class="tile-title">Разминка</div><div class="tile-sub">шея, спина, глаза</div></button>
    <button class="tile hot" onClick=${() => store.openSheet(html`<${ZombieSheet} />`)}><div class="tile-icon"><${Icon} name="moon" /></div>
      <div class="tile-title">Режим зомби</div><div class="tile-sub">${zombie ? "включён до " + new Date(zombie * 1000).toTimeString().slice(0, 5) : "ночная работа без упрёков"}</div></button>
    <button class="tile" onClick=${() => store.push(ChecklistsScreen)}><div class="tile-icon"><${Icon} name="bag" /></div>
      <div class="tile-title">Чек-листы</div><div class="tile-sub">к просмотру и парам</div></button>
  </div>`;
}

function PetMini({ boot }) {
  const p = boot.pet;
  return html`<div class="card click row" onClick=${() => store.setTab("pet")}>
    <div style="width:74px;flex:none"><${PetSVG} pet=${p} /></div>
    <div class="grow">
      <div class="row between"><div class="h3">${p.name}</div><span class="coins">🪙 ${boot.coins}</span></div>
      <div class="muted small" style="margin-top:4px">${petLine(p, boot)}</div>
    </div>
  </div>`;
}

function Upcoming({ boot }) {
  if (!boot.upcoming?.length) return null;
  return html`<div class="section">
    <div class="section-head"><div class="label">Дальше</div>
      <button class="chip" onClick=${() => store.setTab("study")}>Все ${boot.counts.active}</button></div>
    <div class="card tight">${boot.upcoming.map((d) => html`
      <div class="list-item" onClick=${() => store.push(DeadlineScreen, { id: d.id })}>
        <div class="emoji-box">${d.emoji}</div>
        <div class="grow"><div class="h3 ellipsis">${d.title}</div><div class="tiny muted ellipsis">${d.subject || d.kind_name}</div></div>
        <div class="tiny muted" style="text-align:right">${left(d.due)}</div>
      </div>`)}</div>
  </div>`;
}

function Home({ boot }) {
  return html`<div class="fade-in">
    <div class="topbar">
      <div class="logo"><svg class="logo-mark" viewBox="0 0 26 26"><path d="M3 23 23 3v20z" fill="none" stroke="var(--accent)" stroke-width="2.4" stroke-linejoin="round"/><path d="M11 23l6-6v6z" fill="var(--hot)"/></svg>КУЛЬМАН</div>
      <div class="row" style="gap:8px"><span class="coins" onClick=${() => store.setTab("pet")}>🪙 ${boot.coins}</span>
        <button class="icon-btn" style="width:40px;height:40px" aria-label="Оформление" onClick=${() => store.push(SettingsScreen)}><${Icon} name="settings" /></button></div>
    </div>
    <${Hero} boot=${boot} />
    <${StagesCard} d=${boot.next} />
    <div class="section"><${TodayCard} boot=${boot} /></div>
    <div class="section"><${CheckinCard} boot=${boot} /></div>
    <div class="section"><${QuickActions} boot=${boot} /></div>
    <div class="section"><${PetMini} boot=${boot} /></div>
    <${Upcoming} boot=${boot} />
    <div class="section"><${SupportCard} compact /></div>
  </div>`;
}

// ---------- оболочка ----------

function App() {
  const [boot, setBoot] = useState(null);
  const [error, setError] = useState(null);
  const [tab, setTab] = useState("home");
  const [stack, setStack] = useState([]);
  const [sheet, setSheet] = useState(null);
  const [toasts, setToasts] = useState([]);
  const [, force] = useState(0);
  const stackRef = useRef(stack);
  const sheetRef = useRef(sheet);
  stackRef.current = stack;
  sheetRef.current = sheet;

  const load = async () => {
    try {
      const b = await api("/bootstrap");
      if (!store.boot) syncPrefsFromServer(b.user);
      store.boot = b; setBoot(b); setError(null);
    }
    catch (e) { setError(e.message); }
  };

  store.push = (view, props = {}) => { haptic("light"); setStack((s) => [...s, { view, props, key: Math.random() }]); window.scrollTo(0, 0); };
  store.pop = () => {
    if (sheetRef.current) { setSheet(null); return; }
    setStack((s) => s.slice(0, -1)); load();
  };
  store.setTab = (t) => { haptic("select"); setStack([]); setTab(t); window.scrollTo(0, 0); load(); };
  store.openSheet = (node) => { haptic("light"); setSheet(node); };
  store.closeSheet = () => setSheet(null);
  store.refresh = () => { load(); force((x) => x + 1); };
  store.toast = (text, kind = "") => {
    const id = Math.random();
    setToasts((t) => [...t, { id, text, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "ach" ? 3500 : 2200);
  };

  useEffect(() => { load(); }, []);

  // кнопка «Назад» Telegram
  useEffect(() => {
    const bb = tg?.BackButton;
    if (!bb) return;
    const handler = () => store.pop();
    if (stack.length || sheet) bb.show(); else bb.hide();
    bb.onClick(handler);
    return () => bb.offClick(handler);
  }, [stack.length, !!sheet]);

  if (error) {
    return html`<div class="loading"><${Empty} big="🔒" text=${error}>
      <button class="btn" style="margin-top:16px" onClick=${load}>Повторить</button></${Empty}></div>`;
  }
  if (!boot) return html`<div class="loading"><div class="spinner"></div></div>`;

  const top = stack[stack.length - 1];
  let content;
  if (top) content = html`<${top.view} key=${top.key} ...${top.props} boot=${boot} />`;
  else if (tab === "home") content = html`<${Home} boot=${boot} />`;
  else if (tab === "study") content = html`<${StudyTab} boot=${boot} />`;
  else if (tab === "care") content = html`<${CareTab} boot=${boot} />`;
  else if (tab === "tools") content = html`<${ToolsTab} boot=${boot} />`;
  else content = html`<${PetTab} boot=${boot} />`;

  return html`
    ${content}
    ${top && !tg?.BackButton?.isVisible && !tg?.initData ? html`<button class="icon-btn" style="position:fixed;top:12px;left:12px;z-index:40" onClick=${() => store.pop()}><${Icon} name="back" /></button>` : ""}
    <nav class="tabbar">${TABS.map(([id, label, icon]) => html`
      <button class=${tab === id && !top ? "on" : ""} onClick=${() => store.setTab(id)}><${Icon} name=${icon} />${label}</button>`)}
    </nav>
    ${sheet}
    <div class="toasts">${toasts.map((t) => html`<div class=${"toast " + t.kind}>${t.text}</div>`)}</div>`;
}

// ---------- запуск ----------
if (tg) {
  tg.ready();
  tg.expand();
  try { tg.disableVerticalSwipes?.(); } catch { /* старый клиент */ }
}
applyTheme();

render(html`<${App} />`, document.getElementById("app"));
