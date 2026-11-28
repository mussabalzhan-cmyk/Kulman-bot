// Забота: чекин, дневник, стена поддержки, дыхание, техники, разминка, режим зомби.
import {
  html, useState, useEffect, useRef, store, api, run, haptic, Icon, Sheet, Segmented, Empty, Spinner, Header,
  useApi, fmtDay, fmtDate, plural, nowSec,
} from "./lib.js";
import { MOODS, JOURNAL_TAGS, WALL_MOODS, BREATHING, CALM_TECHNIQUES, WARMUPS } from "./data.js";
import { confirmTg } from "./study.js";

export function CareTab({ boot }) {
  const [seg, setSeg] = useState(store.careSeg || "me");
  const change = (v) => { store.careSeg = v; setSeg(v); };
  return html`<div class="fade-in">
    <${Header} title="Забота" sub="Ты — не только твой проект" />
    <${Segmented} value=${seg} onChange=${change} options=${[["me", "Состояние"], ["journal", "Дневник"], ["wall", "Стена"]]} />
    <div style="margin-top:16px">
      ${seg === "me" && html`<${MeSection} boot=${boot} />`}
      ${seg === "journal" && html`<${Journal} />`}
      ${seg === "wall" && html`<${Wall} />`}
    </div>
  </div>`;
}

// ---------- состояние ----------

function MeSection({ boot }) {
  const [data, reload] = useApi("/checkins");
  const [metric, setMetric] = useState("stress");
  useEffect(() => { store.reloadCheckins = reload; }, [reload]);
  const items = data?.items || [];
  const byDay = Object.fromEntries(items.map((c) => [c.day, c]));
  const days = Array.from({ length: 14 }, (_, i) => { const d = new Date(); d.setDate(d.getDate() - 13 + i); return d; });
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const max = { stress: 5, energy: 5, sleep: 10, water: 10 }[metric];
  const today = byDay[boot.today];
  return html`
    <div class="card">
      <div class="row between"><div class="label">Сегодня</div>
        ${data && html`<span class="chip blue">🔥 ${data.streak} ${plural(data.streak, "день", "дня", "дней")} подряд</span>`}</div>
      ${today?.stress ? html`<div class="grid2" style="margin-top:12px">
          <div class="stat"><b>${today.stress}/5</b><span>стресс</span></div><div class="stat"><b>${today.energy}/5</b><span>энергия</span></div>
          <div class="stat"><b>${today.sleep ?? "—"} ч</b><span>сон</span></div><div class="stat"><b>${today.water || 0}</b><span>стаканов воды</span></div></div>
          ${today.note && html`<div class="muted small" style="margin-top:10px">«${today.note}»</div>`}`
        : html`<div class="muted small" style="margin-top:8px">Ещё не отмечено. Это займёт 30 секунд.</div>`}
      <button class="btn primary block" style="margin-top:14px" onClick=${() => store.openSheet(html`<${CheckinSheet} onDone=${reload} />`)}>
        ${today?.stress ? "Обновить" : "Отметить состояние"}</button>
    </div>

    <div class="card">
      <div class="row between"><div class="label">14 дней</div>
        <div class="chips">${[["stress", "стресс"], ["energy", "энергия"], ["sleep", "сон"]].map(([k, l]) => html`
          <button class=${"chip" + (metric === k ? " on" : "")} onClick=${() => setMetric(k)}>${l}</button>`)}</div></div>
      <div class="bars" style="margin-top:16px">${days.map((d) => {
        const v = byDay[iso(d)]?.[metric];
        const color = metric === "stress" ? (v >= 4 ? "var(--hot)" : "var(--accent)") : metric === "sleep" && v != null && v < 6 ? "var(--warn)" : "var(--accent)";
        return html`<div><i style=${{ height: v != null ? `${Math.max(6, (100 * v) / max)}%` : "3px", background: v != null ? color : "var(--surface-2)" }}></i>
          <span>${d.getDate()}</span></div>`;
      })}</div>
    </div>

    <div class="section">
      <div class="label" style="margin-bottom:12px">Восстановиться</div>
      <div class="grid2">
        <button class="tile" onClick=${() => store.push(BreathScreen)}><div class="tile-icon"><${Icon} name="wind" /></div>
          <div class="tile-title">Дыхание</div><div class="tile-sub">и техники от тревоги</div></button>
        <button class="tile ok" onClick=${() => store.push(WarmupScreen)}><div class="tile-icon"><${Icon} name="stretch" /></div>
          <div class="tile-title">Разминка</div><div class="tile-sub">2–3 минуты</div></button>
      </div>
      <div class="card row" style="margin-top:10px" onClick=${() => store.openSheet(html`<${ZombieSheet} />`)}>
        <div class="emoji-box">🧟</div>
        <div class="grow"><div class="h3">Режим зомби</div><div class="tiny muted">
          ${boot.user.zombie_until ? `включён до ${new Date(boot.user.zombie_until * 1000).toTimeString().slice(0, 5)}` : "ночная работа: вода, поза, разминка — без упрёков"}</div></div>
        <${Icon} name="chevron" size="18" />
      </div>
    </div>
    <div class="section"><${SupportCard} /></div>`;
}

export function CheckinSheet({ onDone }) {
  const ci = store.boot?.checkin || {};
  const [v, setV] = useState({ stress: ci.stress || 3, energy: ci.energy || 3, sleep: ci.sleep ?? 7, meals: ci.meals ?? 3, note: ci.note || "" });
  const [result, setResult] = useState(null);
  const set = (k, x) => { haptic("select"); setV({ ...v, [k]: x }); };
  const save = async () => {
    const r = await run(() => api("/checkins", { method: "POST", body: v }));
    if (r) { setResult(r); onDone?.(); store.refresh(); haptic("success"); }
  };
  if (result) return html`<${Sheet} title="Спасибо, что заботишься о себе">
    ${result.support && html`<${SupportCard} />`}
    ${result.tips.includes("breath") && html`<div class="card click row" onClick=${() => { store.closeSheet(); store.push(BreathScreen); }}>
      <div class="emoji-box">🫁</div><div class="grow"><div class="h3">Стресс высокий</div><div class="tiny muted">2 минуты дыхания «квадрат» — попробуем?</div></div></div>`}
    ${result.tips.includes("sleep") && html`<div class="card row"><div class="emoji-box">😴</div><div class="grow"><div class="h3">Мало сна</div>
      <div class="tiny muted">Сегодня постарайся лечь пораньше. Даже 20 минут дневного сна помогают.</div></div></div>`}
    ${result.tips.includes("rest") && html`<div class="card row"><div class="emoji-box">🔋</div><div class="grow"><div class="h3">Энергии мало</div>
      <div class="tiny muted">Выбери одну самую маленькую задачу на сегодня — этого достаточно.</div></div></div>`}
    ${result.tips.includes("food") && html`<div class="card row"><div class="emoji-box">🍲</div><div class="grow"><div class="h3">Поешь нормально</div>
      <div class="tiny muted">Голодный мозг тревожится сильнее. Даже простой перекус — уже хорошо.</div></div></div>`}
    ${!result.tips.length && !result.support && html`<div class="muted">Записал. Так держать 💙</div>`}
    <button class="btn block" style="margin-top:14px" onClick=${() => store.closeSheet()}>Готово</button>
  </${Sheet}>`;
  const Scale = ({ k, labels }) => html`<div class="scale5">${[1, 2, 3, 4, 5].map((n) => html`
    <button class=${v[k] === n ? "on" : ""} onClick=${() => set(k, n)}>${n}</button>`)}</div>
    <div class="row between tiny muted" style="margin-top:4px"><span>${labels[0]}</span><span>${labels[1]}</span></div>`;
  return html`<${Sheet} title="Как ты сегодня?">
    <div class="field"><span>Уровень стресса</span><${Scale} k="stress" labels=${["спокойно", "на пределе"]} /></div>
    <div class="field"><span>Энергия</span><${Scale} k="energy" labels=${["пусто", "полон сил"]} /></div>
    <div class="field"><span>Сон прошлой ночью</span>
      <div class="stepper"><button onClick=${() => set("sleep", Math.max(0, v.sleep - 0.5))}>−</button><b class="mono">${v.sleep}</b>
        <button onClick=${() => set("sleep", Math.min(16, v.sleep + 0.5))}>+</button><span class="muted">часов</span></div></div>
    <div class="field"><span>Приёмов пищи сегодня</span>
      <div class="stepper"><button onClick=${() => set("meals", Math.max(0, v.meals - 1))}>−</button><b class="mono">${v.meals}</b>
        <button onClick=${() => set("meals", Math.min(6, v.meals + 1))}>+</button></div></div>
    <label class="field"><span>Пара слов (необязательно)</span><input value=${v.note} onInput=${(e) => setV({ ...v, note: e.target.value })} placeholder="Что влияет на состояние?" /></label>
    <button class="btn primary block" onClick=${save}>Сохранить</button>
  </${Sheet}>`;
}

export function SupportCard({ compact }) {
  return html`<div class="card" style="border-color:var(--line-2)">
    <div class="row top"><div class="emoji-box">🤍</div><div class="grow">
      <div class="h3">Если очень тяжело</div>
      <div class="small muted" style="margin-top:4px">Ты не один(одна). Поговорить можно бесплатно и анонимно:</div>
      ${!compact && html`<div class="small" style="margin-top:8px;line-height:1.7">
        <b>150</b> — телефон доверия для детей и молодёжи, круглосуточно<br/>
        <b>112</b> — экстренная помощь<br/>
        Психолог вуза — спроси в деканате или у эдвайзера</div>`}
      ${compact && html`<div class="small" style="margin-top:6px"><b>150</b> — телефон доверия · <b>112</b> — экстренно</div>`}
    </div></div></div>`;
}

// ---------- дневник ----------

function Journal() {
  const [data, reload] = useApi("/journal");
  if (!data) return html`<${Spinner} />`;
  const groups = {};
  data.items.forEach((e) => { (groups[e.day] = groups[e.day] || []).push(e); });
  return html`
    <button class="btn primary block" onClick=${() => store.openSheet(html`<${JournalSheet} onDone=${reload} />`)}><${Icon} name="edit" /> Записать мысль</button>
    ${!data.items.length && html`<${Empty} big="📓" text="Здесь будут твои записи: мысли после пар, просмотров, ночи за макетом. Их видишь только ты." />`}
    ${Object.entries(groups).map(([day, list]) => html`<div class="section">
      <div class="label" style="margin-bottom:10px">${fmtDay(day)}</div>
      ${list.map((e) => html`<div class="card tight">
        <div class="row between"><span style="font-size:22px">${MOODS.find((m) => m[0] === e.mood)?.[1] || "📝"}</span>
          <span class="tiny muted">${new Date(e.at * 1000).toTimeString().slice(0, 5)}</span></div>
        <div style="white-space:pre-wrap;margin-top:8px">${e.text}</div>
        ${e.tags.length > 0 && html`<div class="chips" style="margin-top:10px">${e.tags.map((t) => html`<span class="chip blue">${t}</span>`)}</div>`}
        <button class="tiny faint" style="margin-top:10px" onClick=${async () => { if (await confirmTg("Удалить запись?")) { const r = await run(() => api(`/journal/${e.id}`, { method: "DELETE" })); if (r) reload(); } }}>удалить</button>
      </div>`)}</div>`)}`;
}

function JournalSheet({ onDone }) {
  const [mood, setMood] = useState(3);
  const [tags, setTags] = useState([]);
  const [text, setText] = useState("");
  const [support, setSupport] = useState(false);
  const save = async () => {
    if (!text.trim()) { store.toast("Напиши хоть пару слов", "err"); return; }
    const r = await run(() => api("/journal", { method: "POST", body: { mood, tags, text } }));
    if (r) { onDone(); if (r.support) setSupport(true); else store.closeSheet(); }
  };
  if (support) return html`<${Sheet} title="Спасибо, что поделился(ась)"><${SupportCard} />
    <button class="btn block" style="margin-top:12px" onClick=${() => store.closeSheet()}>Закрыть</button></${Sheet}>`;
  return html`<${Sheet} title="Запись в дневник">
    <div class="field"><span>Настроение</span><div class="mood-row">${MOODS.map(([n, e]) => html`
      <button class=${mood === n ? "on" : ""} onClick=${() => { haptic("select"); setMood(n); }}>${e}</button>`)}</div></div>
    <div class="field"><span>Метки</span><div class="chips">${JOURNAL_TAGS.map((t) => html`
      <button class=${"chip" + (tags.includes(t) ? " on" : "")} onClick=${() => setTags(tags.includes(t) ? tags.filter((x) => x !== t) : [...tags, t])}>${t}</button>`)}</div></div>
    <label class="field"><span>Мысли</span><textarea rows="6" value=${text} onInput=${(e) => setText(e.target.value)}
      placeholder="Что получилось сегодня? Что было трудно? Что сказал руководитель?" /></label>
    <button class="btn primary block" onClick=${save}>Сохранить</button>
  </${Sheet}>`;
}

// ---------- стена поддержки ----------

function Wall() {
  const [data, reload] = useApi("/wall");
  const [open, setOpen] = useState(null);
  if (!data) return html`<${Spinner} />`;
  const act = async (id, action, body) => { const r = await run(() => api(`/wall/${id}/${action}`, { method: "POST", body: body || {} })); if (r) reload(); return r; };
  return html`
    <div class="notice">Анонимно. Здесь можно выговориться и поддержать других. Без советов «просто соберись» — только тепло 🤍</div>
    <button class="btn primary block" style="margin-top:12px" onClick=${() => store.openSheet(html`<${WallSheet} onDone=${reload} />`)}><${Icon} name="send" /> Написать на стену</button>
    ${!data.items.length && html`<${Empty} big="🤍" text="Пока тихо. Будь первым(ой)." />`}
    <div class="section">${data.items.map((p) => html`<div class="card">
      <div class="row between"><span class="chip">${WALL_MOODS.find((m) => m[0] === p.mood)?.[1] || "💬"}</span>
        <span class="tiny muted">${fmtDate(p.at, { wd: false })}</span></div>
      <div style="white-space:pre-wrap;margin-top:10px">${p.text}</div>
      <div class="row" style="margin-top:12px">
        <button class=${"chip" + (p.hugged ? " on" : "")} onClick=${() => !p.hugged && act(p.id, "hug").then((r) => r && haptic("success"))}>🤗 Обнимаю ${p.hugs || ""}</button>
        <button class="chip" onClick=${() => setOpen(open === p.id ? null : p.id)}>💬 ${p.replies.length || "Ответить"}</button>
        <div class="grow"></div>
        ${p.mine ? html`<button class="tiny faint" onClick=${async () => { if (await confirmTg("Удалить запись?")) act(p.id, "delete"); }}>удалить</button>`
          : !p.reported && html`<button class="tiny faint" onClick=${async () => { if (await confirmTg("Пожаловаться на запись? Она скроется после нескольких жалоб.")) act(p.id, "report").then((r) => r && store.toast("Спасибо, жалоба учтена")); }}>пожаловаться</button>`}
      </div>
      ${open === p.id && html`<${Replies} post=${p} onSend=${(text) => act(p.id, "reply", { text })} onDelete=${async (rid) => { const r = await run(() => api(`/wall-replies/${rid}`, { method: "DELETE" })); if (r) reload(); }} />`}
    </div>`)}</div>`;
}

function Replies({ post, onSend, onDelete }) {
  const [text, setText] = useState("");
  const quick = ["Ты справишься 💪", "Я тоже через это проходил(а)", "Обнимаю 🤍", "Сделай паузу, ты молодец"];
  return html`<div style="margin-top:12px;border-top:1px solid var(--line);padding-top:10px">
    ${post.replies.map((r) => html`<div class="bubble them small" style="margin-bottom:6px">${r.text}
      ${r.mine && html` <button class="tiny faint" onClick=${() => onDelete(r.id)}>×</button>`}</div>`)}
    <div class="chips scroll" style="margin:8px -16px">${quick.map((q) => html`<button class="chip" onClick=${() => setText(q)}>${q}</button>`)}</div>
    <div class="pill-input"><input value=${text} maxlength="300" placeholder="Слова поддержки…" onInput=${(e) => setText(e.target.value)} />
      <button class="btn primary" onClick=${async () => { if (text.trim() && await onSend(text)) setText(""); }}><${Icon} name="send" /></button></div>
  </div>`;
}

function WallSheet({ onDone }) {
  const [mood, setMood] = useState("tired");
  const [text, setText] = useState("");
  const [support, setSupport] = useState(false);
  const save = async () => {
    if (!text.trim()) return;
    const r = await run(() => api("/wall", { method: "POST", body: { mood, text } }));
    if (r) { onDone(); if (r.support) setSupport(true); else { store.closeSheet(); store.toast("Опубликовано анонимно"); } }
  };
  if (support) return html`<${Sheet} title="Мы рядом"><${SupportCard} />
    <button class="btn block" style="margin-top:12px" onClick=${() => store.closeSheet()}>Закрыть</button></${Sheet}>`;
  return html`<${Sheet} title="На стену поддержки">
    <div class="chips" style="margin-bottom:14px">${WALL_MOODS.map(([k, l]) => html`<button class=${"chip" + (mood === k ? " on" : "")} onClick=${() => setMood(k)}>${l}</button>`)}</div>
    <label class="field"><span>Что на душе</span><textarea rows="5" maxlength="600" value=${text} onInput=${(e) => setText(e.target.value)}
      placeholder="Например: третью ночь не сплю из-за макета, кажется, ничего не успею…" /></label>
    <div class="tiny muted" style="margin-bottom:12px">Имя не показывается. Не пиши личные данные — свои и чужие.</div>
    <button class="btn primary block" onClick=${save}>Опубликовать анонимно</button>
  </${Sheet}>`;
}

// ---------- дыхание ----------

export function BreathScreen() {
  const [tech, setTech] = useState(BREATHING[1]);
  const [running, setRunning] = useState(false);
  const [phase, setPhase] = useState(null);
  const [cycle, setCycle] = useState(0);
  const [count, setCount] = useState(0);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);

  const start = () => {
    setRunning(true); setCycle(1);
    let c = 1, p = 0;
    const step = () => {
      const [name, secs, kind] = tech.phases[p];
      setPhase({ name, secs, kind }); haptic(kind === "in" ? "light" : "select");
      let left = secs; setCount(left);
      const tick = () => {
        left -= 1;
        if (left > 0) { setCount(left); timer.current = setTimeout(tick, 1000); return; }
        p += 1;
        if (p >= tech.phases.length) { p = 0; c += 1; setCycle(c); }
        if (c > tech.cycles) { finish(); return; }
        step();
      };
      timer.current = setTimeout(tick, 1000);
    };
    step();
  };
  const stop = () => { clearTimeout(timer.current); setRunning(false); setPhase(null); };
  const finish = async () => {
    stop(); haptic("success");
    await run(() => api("/activity", { method: "POST", body: { kind: "breath" } }));
    store.toast("Готово. Как ощущения? 🌿");
  };
  const scale = !phase ? 1 : ["in", "in2"].includes(phase.kind) ? (phase.kind === "in2" ? 1.9 : 1.75) : phase.kind === "hold" ? 1.75 : 1;
  return html`<div class="fade-in">
    <${Header} title="Дыхание" sub=${tech.sub} />
    <div class="chips scroll">${BREATHING.map((t) => html`<button class=${"chip" + (t.id === tech.id ? " on" : "")}
      onClick=${() => { stop(); setTech(t); }}>${t.name}</button>`)}</div>
    <div class="breath-wrap">
      <div class="breath-ring"></div>
      <div class="breath-ball" style=${{ transform: `scale(${scale})`, transitionDuration: `${phase ? phase.secs : 0.6}s` }}></div>
      <div class="breath-text">${phase ? html`<div class="display">${count}</div><div class="small" style="font-weight:700">${phase.name}</div>`
        : html`<div class="small muted">${tech.phases.map((p) => p[1]).join(" · ")} сек</div>`}</div>
    </div>
    <div class="center muted small" style="margin-bottom:14px">${running ? `Цикл ${Math.min(cycle, tech.cycles)} из ${tech.cycles}` : `${tech.cycles} циклов · ~${Math.round(tech.cycles * tech.phases.reduce((a, p) => a + p[1], 0) / 60) || 1} мин`}</div>
    <button class=${"btn block " + (running ? "" : "primary")} onClick=${running ? stop : start}>${running ? "Остановить" : "Начать"}</button>

    <div class="section"><div class="label" style="margin-bottom:12px">Техники от тревоги</div>
      ${CALM_TECHNIQUES.map((t) => html`<details class="card"><summary class="h3" style="cursor:pointer">${t.title}</summary>
        <div class="muted small" style="margin-top:10px">${t.text}</div></details>`)}
    </div>
  </div>`;
}

// ---------- разминка ----------

export function WarmupScreen() {
  const [set, setSet] = useState(null);
  const [i, setI] = useState(0);
  const [leftS, setLeft] = useState(0);
  const timer = useRef(null);
  useEffect(() => () => clearInterval(timer.current), []);
  const begin = (w) => { setSet(w); go(w, 0); };
  const go = (w, idx) => {
    clearInterval(timer.current);
    if (idx >= w.steps.length) { done(); return; }
    setI(idx); setLeft(w.steps[idx][1]); haptic("light");
    let l = w.steps[idx][1];
    timer.current = setInterval(() => { l -= 1; setLeft(l); if (l <= 0) { clearInterval(timer.current); go(w, idx + 1); } }, 1000);
  };
  const done = async () => {
    clearInterval(timer.current); setSet(null); haptic("success");
    await run(() => api("/activity", { method: "POST", body: { kind: "warmup" } }));
    store.toast("Разминка сделана! Тело говорит спасибо 🙌");
  };
  if (set) {
    const [text, secs] = set.steps[i];
    return html`<div class="fade-in">
      <${Header} title=${`${set.icon} ${set.name}`} sub=${`Шаг ${i + 1} из ${set.steps.length}`} />
      <div class="card center" style="padding:36px 18px">
        <div class="big-num mono" style="font-size:88px">${leftS}</div><div class="label" style="margin-top:6px">секунд</div>
        <div class="h2" style="margin-top:24px">${text}</div>
        <div style="margin-top:22px"><div class="progress"><i style=${{ width: `${100 * (1 - leftS / secs)}%`, transition: "width 1s linear" }}></i></div></div>
      </div>
      <div class="grid2" style="margin-top:14px">
        <button class="btn" onClick=${() => { clearInterval(timer.current); setSet(null); }}>Стоп</button>
        <button class="btn primary" onClick=${() => go(set, i + 1)}>Дальше</button>
      </div>
    </div>`;
  }
  return html`<div class="fade-in">
    <${Header} title="Разминка" sub="Каждые 45–60 минут за столом или компьютером" />
    <div class="grid2">${WARMUPS.map((w) => html`<button class="tile" onClick=${() => begin(w)}>
      <div style="font-size:28px">${w.icon}</div><div class="tile-title">${w.name}</div>
      <div class="tile-sub">${w.steps.length} упр. · ${Math.round(w.steps.reduce((a, s) => a + s[1], 0) / 60 * 10) / 10} мин</div></button>`)}</div>
    <button class="btn primary block" style="margin-top:14px" onClick=${() => begin({ id: "all", name: "Полный комплекс", icon: "⚡", steps: WARMUPS.flatMap((w) => w.steps.slice(0, 3)) })}>
      Полный комплекс · ~5 мин</button>
  </div>`;
}

// ---------- режим зомби ----------

export function ZombieSheet() {
  const until = store.boot?.user?.zombie_until;
  const [hours, setHours] = useState(4);
  const toggle = async (on) => {
    const r = await run(() => api("/zombie", { method: "POST", body: { on, hours } }));
    if (r) { store.closeSheet(); store.refresh(); store.toast(on ? "🧟 Режим зомби включён. Я присмотрю за тобой" : "Режим выключен. Отдыхай 🌙"); }
  };
  return html`<${Sheet} title="🧟 Режим зомби">
    <div class="muted">Для ночей перед подачей. Никаких упрёков за позднюю работу — бот раз в 45 минут мягко напомнит
      попить воды, сменить позу, размять шею и глаза, сохранить файл.</div>
    ${until ? html`<div class="notice" style="margin-top:14px">Включён до <b>${new Date(until * 1000).toTimeString().slice(0, 5)}</b></div>
      <button class="btn block" style="margin-top:14px" onClick=${() => toggle(false)}>Выключить</button>`
      : html`<div class="field" style="margin-top:16px"><span>На сколько часов</span>
        <div class="chips">${[2, 3, 4, 6, 8].map((h) => html`<button class=${"chip" + (hours === h ? " on" : "")} onClick=${() => setHours(h)}>${h} ч</button>`)}</div></div>
        <button class="btn hot block" onClick=${() => toggle(true)}>Включить</button>`}
    <div class="tiny muted center" style="margin-top:12px">И помни: сон — тоже часть работы над проектом.</div>
  </${Sheet}>`;
}
