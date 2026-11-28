// Питомец: живая комната в духе «говорящих» питомцев — касания, еда, голос, игры, выбор вида.
import { html, useState, useEffect, useRef, store, api, run, haptic, Icon, Sheet, Segmented, Spinner, useApi, fmtDate } from "./lib.js";
import { PET_COLORS } from "./data.js";
import { PetSVG as Pet, SPECIES } from "./pets.js";
import { sfx, Repeater, micSupported, speak, audio } from "./sound.js";
import { GAME_LIST, GAME_SCREENS } from "./games.js";

// совместимость: главная показывает маленького питомца
export function PetSVG({ pet, onClick, cls }) { return html`<${Pet} pet=${pet} onClick=${onClick} cls=${cls} />`; }

const ROOM = {
  room_window: () => html`<svg class="room-item" style="left:18px;top:64px;width:92px" viewBox="0 0 92 72"><rect width="92" height="72" rx="6" fill="#8fc3ff"/><path d="M0 60 26 34l18 16 22-26 26 30v18H0z" fill="#e8f2ff"/><path d="M0 72V58l26-20 18 14 22-24 26 28v16z" fill="#6f8fb5"/><rect width="92" height="72" rx="6" fill="none" stroke="#c7d3de" stroke-width="5"/><path d="M46 0v72M0 36h92" stroke="#c7d3de" stroke-width="3"/></svg>`,
  room_poster: () => html`<svg class="room-item" style="right:70px;top:54px;width:52px" viewBox="0 0 58 76"><rect width="58" height="76" rx="3" fill="#f4efe6"/><rect x="8" y="10" width="42" height="30" fill="#e2483d"/><rect x="8" y="44" width="20" height="22" fill="#2f6ff0"/><rect x="32" y="44" width="18" height="10" fill="#ffc83d"/><path d="M8 10h42v56H8z" fill="none" stroke="#222" stroke-width="2"/></svg>`,
  room_plant: () => html`<svg class="room-item" style="left:64px;bottom:24px;width:56px" viewBox="0 0 62 96"><path d="M31 60C10 50 4 30 12 14c10 10 16 26 19 46zM31 60c21-10 27-30 19-46-10 10-16 26-19 46zM31 62C20 40 26 18 31 4c5 14 11 36 0 58z" fill="#3db67a"/><path d="M14 60h34l-5 34H19z" fill="#d98a5b"/></svg>`,
  room_lamp: () => html`<svg class="room-item" style="right:64px;bottom:26px;width:52px" viewBox="0 0 56 96"><path d="M28 92V40l18-18" stroke="#3a3a46" stroke-width="5" fill="none" stroke-linecap="round"/><path d="M30 14 54 20 44 38z" fill="#ffc83d"/><ellipse cx="28" cy="92" rx="18" ry="4" fill="#3a3a46"/><circle cx="46" cy="36" r="16" fill="#ffd96b" opacity=".25"/></svg>`,
  room_easel: () => html`<svg class="room-item" style="right:112px;bottom:22px;width:56px" viewBox="0 0 62 100"><path d="M31 8 10 98M31 8l21 90M31 8v92" stroke="#9a6a43" stroke-width="4" stroke-linecap="round"/><rect x="8" y="14" width="46" height="40" fill="#fff" stroke="#9a6a43" stroke-width="3"/><path d="M14 46l10-14 8 9 6-6 10 11z" fill="#4f8cff"/><circle cx="40" cy="24" r="4" fill="#ff5a36"/></svg>`,
  room_model: () => html`<svg class="room-item" style="left:112px;bottom:22px;width:56px" viewBox="0 0 62 70"><path d="M6 44 31 56 56 44 31 32z" fill="#eee"/><path d="M14 40V20l12 6v20zM26 46V26l16-8v20z" fill="#fff" stroke="#bbb"/><path d="M14 20l16-8 12 6-16 8z" fill="#f6f6f6" stroke="#bbb"/><rect x="2" y="56" width="58" height="12" rx="2" fill="#8d6e53"/></svg>`,
  room_rug: () => html`<svg class="room-item" style="left:50%;bottom:10px;width:230px;transform:translateX(-50%)" viewBox="0 0 210 30"><ellipse cx="105" cy="15" rx="104" ry="14" fill="var(--accent)" opacity=".35"/><ellipse cx="105" cy="15" rx="80" ry="9" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="2" stroke-dasharray="6 6"/></svg>`,
};
const ROOM_EMOJI = { room_window: "🪟", room_poster: "🖼", room_plant: "🪴", room_lamp: "💡", room_easel: "🎨", room_model: "🏛", room_rug: "🟦" };

export function petLine(p, boot) {
  if (p.mood === "sleepy") return "Сонный… уложишь меня спать? И сам(а) не забудь отдохнуть 🌙";
  if (p.mood === "hungry") return "Чуть проголодался. Покорми меня — перетащи еду прямо в рот 🍪";
  if (boot?.counts?.overdue) return "Вижу просроченное. Давай перенесём срок и начнём с маленького шага?";
  if (boot?.next && boot.next.due - Date.now() / 1000 < 86400) return "Дедлайн уже завтра! Ты справишься — я в тебя верю ✨";
  if (boot?.checkin?.stress >= 4) return "Ты сегодня напряжён(а). Погладь меня — станет легче 🤍";
  if (p.mood === "happy") return "Мне хорошо! Потыкай меня, поговори со мной или сыграем? 😊";
  return "Я рядом, пока ты работаешь над проектом.";
}

const HEAD_REACTIONS = [
  ["happy", "giggle", "Хи-хи! 😊"], ["wink", "pop", "Привет-привет 😉"], ["surprised", "boing", "Ой! Это ты?"],
  ["love", "love", "Люблю, когда гладят по голове 💛"],
];
const IDLE_LINES = [
  "Мне скучно… поиграем? 🎮", "Скажи мне что-нибудь — я повторю 🎤", "Попей водички, архитектор 💧",
  "А ты сегодня разминался? 🤸", "Мур-р-р…", "Я бы съел печеньку 🍪", "Как там твой макет? 🏛",
];

let uid = 0;

function Stat({ label, value, color }) {
  return html`<div class="statbar"><span class="muted">${label}</span>
    <div class="progress"><i style=${{ width: value + "%", background: color }}></i></div><b class="mono small">${value}</b></div>`;
}

export function PetTab({ boot }) {
  const [data, reload] = useApi("/pet");
  const [seg, setSeg] = useState("shop");
  if (!data) return html`<${Spinner} />`;
  return html`<div class="fade-in">
    <${Room} data=${data} boot=${boot} reload=${reload} />
    <div class="section"><${Segmented} value=${seg} onChange=${setSeg}
      options=${[["shop", "Магазин"], ["pets", "Питомцы"], ["wear", "Гардероб"], ["ach", "Награды"], ["log", "История"]]} /></div>
    ${seg === "shop" && html`<${Shop} data=${data} reload=${reload} />`}
    ${seg === "pets" && html`<${Species} pet=${data.pet} reload=${reload} />`}
    ${seg === "wear" && html`<${Wardrobe} data=${data} reload=${reload} />`}
    ${seg === "ach" && html`<div class="card" style="margin-top:12px">${data.achievements.map((a) => html`
      <div class=${"ach" + (a.unlocked_at ? "" : " locked")}><div class="emoji-box">${a.icon}</div>
        <div class="grow"><div class="h3">${a.title}</div><div class="tiny muted">${a.desc}</div></div>
        ${a.unlocked_at ? html`<span class="chip ok">+15🪙</span>` : ""}</div>`)}</div>`}
    ${seg === "log" && html`<div class="card" style="margin-top:12px">${data.history.length ? data.history.map((h) => html`
      <div class="kv"><span>${h.label}<div class="tiny muted">${fmtDate(h.at)}</div></span>
        <b style=${{ color: h.amount > 0 ? "var(--ok)" : "var(--muted)" }}>${h.amount > 0 ? "+" : ""}${h.amount}</b></div>`)
      : html`<div class="muted small">Пока пусто</div>`}</div>`}
  </div>`;
}

// ---------- комната ----------
function Room({ data, boot, reload }) {
  const p = data.pet;
  const [expr, setExpr] = useState(null);
  const [anim, setAnim] = useState("");
  const [mouth, setMouth] = useState(0);
  const [say, setSay] = useState(null);
  const [parts, setParts] = useState([]);
  const [dark, setDark] = useState(false);
  const [tray, setTray] = useState(false);
  const [mic, setMic] = useState("idle");
  const [drag, setDrag] = useState(null);
  const petRef = useRef(null);
  const sceneRef = useRef(null);
  const timers = useRef({});
  const taps = useRef([]);
  const stroke = useRef(null);
  const rep = useRef(null);
  const lastServer = useRef({});

  const later = (key, fn, ms) => { clearTimeout(timers.current[key]); timers.current[key] = setTimeout(fn, ms); };
  const react = (e, a, text, ms = 1600) => {
    if (e !== undefined) setExpr(e);
    if (a) { setAnim(""); requestAnimationFrame(() => setAnim(a)); later("anim", () => setAnim(""), 700); }
    if (text) { setSay(text); later("say", () => setSay(null), 3200); }
    later("expr", () => setExpr(null), ms);
  };
  const burst = (emoji, n = 5, at = null) => {
    const rect = sceneRef.current?.getBoundingClientRect();
    const pr = petRef.current?.getBoundingClientRect();
    const bx = at ? at[0] : pr && rect ? pr.left - rect.left + pr.width / 2 : 180;
    const by = at ? at[1] : pr && rect ? pr.top - rect.top + pr.height * 0.35 : 140;
    const items = Array.from({ length: n }, () => ({ id: uid++, e: emoji, x: bx + (Math.random() - 0.5) * 120, y: by + (Math.random() - 0.5) * 50, d: Math.random() * 0.3 }));
    setParts((ps) => [...ps, ...items]);
    setTimeout(() => setParts((ps) => ps.filter((x) => !items.includes(x))), 1600);
  };
  // серверные действия — не чаще раза в 3 секунды для одного типа
  const server = (action, body) => {
    const now = Date.now();
    if (now - (lastServer.current[action] || 0) < 3000) return Promise.resolve(null);
    lastServer.current[action] = now;
    return run(() => api(`/pet/${action}`, { method: "POST", body: body || {} })).then((r) => { if (r) reload(); return r; });
  };

  useEffect(() => () => { Object.values(timers.current).forEach(clearTimeout); rep.current?.stop(); window.speechSynthesis?.cancel(); }, []);

  // «живёт сам по себе»: иногда что-то говорит или зевает
  useEffect(() => {
    const t = setInterval(() => {
      if (mic !== "idle" || dark || say) return;
      if (p.mood === "sleepy") { sfx("yawn"); react("sleepy", null, "Ааа-ум… спать хочется", 2500); return; }
      if (Math.random() < 0.5) react("happy", "wiggle", IDLE_LINES[Math.floor(Math.random() * IDLE_LINES.length)], 1500);
    }, 14000);
    return () => clearInterval(t);
  }, [mic, dark, say, p.mood]);

  // ---------- касания ----------
  const zoneOf = (e) => {
    const r = petRef.current.getBoundingClientRect();
    const y = (e.clientY - r.top) / r.height;
    return y < 0.45 ? "head" : y < 0.8 ? "belly" : "feet";
  };
  const onDown = (e) => {
    audio();
    if (dark) { toggleLight(); return; }
    stroke.current = { x: e.clientX, y: e.clientY, dist: 0, t: Date.now(), zone: zoneOf(e), moved: false };
    later("hold", () => {
      if (stroke.current && !stroke.current.moved) {
        stroke.current.held = true;
        haptic("medium"); sfx("love"); burst("💖", 6);
        react("love", "squish", "Обнимашки! 🤗", 2000);
        server("pat");
      }
    }, 650);
  };
  const onMove = (e) => {
    const s = stroke.current;
    if (!s) return;
    const d = Math.hypot(e.clientX - s.x, e.clientY - s.y);
    if (d > 8) s.moved = true;
    s.dist += d; s.x = e.clientX; s.y = e.clientY;
    if (s.dist > 140 && !s.purred) {
      s.purred = true;
      clearTimeout(timers.current.hold);
      sfx("purr"); haptic("light"); burst("💛", 4);
      react("happy", null, ["Мррр… 😌", "Ещё-ещё!", "Как приятно…"][Math.floor(Math.random() * 3)], 2200);
      server("pat");
    }
  };
  const onUp = () => {
    clearTimeout(timers.current.hold);
    const s = stroke.current;
    stroke.current = null;
    if (!s || s.held || s.purred || s.moved) return;
    const now = Date.now();
    taps.current = [...taps.current.filter((t) => now - t < 2000), now];
    if (taps.current.length >= 6) {
      taps.current = [];
      sfx("dizzy"); haptic("heavy"); burst("💫", 4);
      react("dizzy", "shake", "Ой-ой, голова кружится! Полегче 😵", 2600);
      return;
    }
    if (s.zone === "head") {
      const [ex, snd, txt] = HEAD_REACTIONS[Math.floor(Math.random() * HEAD_REACTIONS.length)];
      sfx(snd); haptic("light"); react(ex, "wiggle", txt);
    } else if (s.zone === "belly") {
      sfx("laugh"); haptic("medium"); burst("😆", 2);
      react("laugh", "shake", ["Ха-ха-ха, щекотно! 😆", "Хи-хи, перестань! 🤭"][Math.floor(Math.random() * 2)]);
      server("tickle");
    } else {
      sfx("boing"); haptic("light"); react("surprised", "jump", "Опа! 🦘", 900);
    }
  };

  // ---------- еда ----------
  const feed = async (food) => {
    audio();
    setExpr("eat");
    const r = await run(() => api("/pet/feed", { method: "POST", body: { food: food.id } }));
    if (!r) { setExpr(null); return; }
    if (r.reaction === "love") { sfx("chomp"); setTimeout(() => sfx("love"), 300); burst("😍", 3); burst("💖", 5); react("love", "jump", r.message, 2200); }
    else if (r.reaction === "yuck") { sfx("yuck"); react("yuck", "shake", r.message, 2200); }
    else { sfx("chomp"); burst(food.emoji, 3); react("eat", null, r.message, 1400); setTimeout(() => sfx("chomp"), 420); }
    haptic("success");
    reload(); store.refresh();
  };
  const startDrag = (food, e) => {
    e.preventDefault();
    audio();
    const move = (ev) => {
      const over = petRef.current && (() => { const r = petRef.current.getBoundingClientRect(); return ev.clientX > r.left && ev.clientX < r.right && ev.clientY > r.top && ev.clientY < r.bottom; })();
      setDrag({ food, x: ev.clientX, y: ev.clientY, over });
      setExpr(over ? "surprised" : null);
    };
    const up = (ev) => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      const r = petRef.current?.getBoundingClientRect();
      const over = r && ev.clientX > r.left && ev.clientX < r.right && ev.clientY > r.top && ev.clientY < r.bottom;
      const moved = Math.hypot(ev.clientX - e.clientX, ev.clientY - e.clientY) > 12;
      setDrag(null);
      if (over || !moved) feed(food); else setExpr(null);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    setDrag({ food, x: e.clientX, y: e.clientY, over: false });
  };

  // ---------- голос ----------
  const toggleMic = async () => {
    audio();
    if (rep.current?.active) { rep.current.stop(); rep.current = null; setSay(null); return; }
    if (!micSupported()) { react("sad", null, "Микрофон недоступен в этом приложении 😔 Попробуй «Скажи» — напиши текст, я повторю", 3500); return; }
    const r = new Repeater({
      onState: (st) => {
        setMic(st);
        if (st === "listening") { setExpr("listen"); setSay("Я слушаю… скажи что-нибудь 👂"); }
        if (st === "hearing") setExpr("listen");
        if (st === "talking") { setExpr("happy"); setSay("🗣 …"); }
        if (st === "idle") { setExpr(null); setSay(null); }
      },
      onLevel: (v) => setMouth(v),
    });
    try { await r.start(); rep.current = r; haptic("medium"); }
    catch { setMic("idle"); react("sad", null, "Нужно разрешить доступ к микрофону. Без него можно «Скажи» текстом 🙂", 3500); }
  };
  const talk = (text) => {
    if (!text.trim()) return;
    setSay(text); setExpr("happy");
    speak(text, { onLevel: setMouth, onEnd: () => { setExpr(null); later("say", () => setSay(null), 1500); } });
    server("tickle");
  };

  const wash = () => {
    audio();
    for (let i = 0; i < 6; i++) setTimeout(() => sfx("bubble"), i * 130);
    burst("🫧", 10); haptic("light");
    react("happy", "wiggle", "Буль-буль! Щекотно и чисто 🫧", 2000);
    server("wash");
  };
  const toggleLight = () => {
    audio();
    if (!dark) { setDark(true); sfx("yawn"); setExpr("sleepy"); setSay("Спокойной ночи… 🌙"); later("sleep", () => server("sleep"), 1500); }
    else { setDark(false); setExpr("surprised"); sfx("boing"); react("happy", "jump", "Доброе утро! ☀️ Я выспался"); }
  };

  const animCls = anim ? ` ${anim}` : mic === "listening" ? " lean" : dark ? " sleep" : " idle";
  return html`
    <div class="row between" style="padding:20px 0 12px">
      <div><h1 class="h1">${p.name}</h1><div class="small muted" style="margin-top:4px">${SPECIES[p.species]?.name || "Питомец"} · ${p.mood === "happy" ? "в отличном настроении" : p.mood === "sleepy" ? "хочет спать" : p.mood === "hungry" ? "голоден" : p.mood === "sad" ? "скучает" : "всё хорошо"}</div></div>
      <span class="coins">🪙 ${p.coins}</span>
    </div>
    <div class="pet-scene big" ref=${sceneRef}>
      <div class="pet-floor"></div>
      ${p.owned.filter((x) => x.startsWith("room_")).map((id) => ROOM[id]?.())}
      <div class=${"pet-holder" + animCls} ref=${petRef}
        onPointerDown=${onDown} onPointerMove=${onMove} onPointerUp=${onUp} onPointerLeave=${() => { clearTimeout(timers.current.hold); stroke.current = null; }}>
        <${Pet} pet=${p} expr=${dark ? "sleepy" : expr} mouth=${mouth} />
      </div>
      ${parts.map((x) => html`<span key=${x.id} class="particle" style=${{ left: x.x + "px", top: x.y + "px", animationDelay: x.d + "s" }}>${x.e}</span>`)}
      ${(say || (!dark && !expr)) && html`<div class="speech" key=${say || "line"}>${say || petLine(p, boot)}</div>`}
      ${dark && html`<div class="night"><span>🌙</span></div>`}
      <div class="side-btns left">
        <button class=${"pet-btn" + (mic !== "idle" ? " on" : "")} onClick=${toggleMic}><span>🎤</span><small>${mic !== "idle" ? "Стоп" : "Повтор"}</small></button>
        <button class="pet-btn" onClick=${() => store.openSheet(html`<${SaySheet} onSay=${talk} />`)}><span>💬</span><small>Скажи</small></button>
        <button class="pet-btn" onClick=${wash}><span>🫧</span><small>Помыть</small></button>
      </div>
      <div class="side-btns right">
        <button class=${"pet-btn" + (tray ? " on" : "")} onClick=${() => { setTray(!tray); haptic("select"); }}><span>🍽</span><small>Еда</small></button>
        <button class="pet-btn" onClick=${() => store.push(GamesScreen)}><span>🎮</span><small>Игры</small></button>
        <button class=${"pet-btn" + (dark ? " on" : "")} onClick=${toggleLight}><span>💡</span><small>${dark ? "Свет" : "Спать"}</small></button>
      </div>
    </div>
    ${tray && html`<div class="food-tray fade-in">${data.foods.map((f) => html`
      <button class=${"food" + (f.id === p.favorite ? " fav" : "")} onPointerDown=${(e) => startDrag(f, e)}>
        <span class="food-e">${f.emoji}</span><small>${f.price}🪙</small>${f.id === p.favorite && html`<i>❤</i>`}</button>`)}</div>
      <div class="tiny muted center" style="margin-top:6px">Перетащи еду в рот питомцу или просто нажми. ❤ — любимая еда</div>`}
    ${drag && html`<div class=${"drag-food" + (drag.over ? " over" : "")} style=${{ left: drag.x + "px", top: drag.y + "px" }}>${drag.food.emoji}</div>`}
    <div class="card col" style="margin-top:12px">
      <${Stat} label="Сытость" value=${p.hunger} color="var(--warn)" />
      <${Stat} label="Радость" value=${p.joy} color="var(--hot)" />
      <${Stat} label="Энергия" value=${p.energy} color="var(--accent)" />
    </div>
    <div class="notice" style="margin-top:12px">👆 Тыкай в голову, живот и лапки · гладь пальцем · зажми, чтобы обнять · 🎤 скажи что-нибудь — повторит смешным голосом</div>`;
}

function SaySheet({ onSay }) {
  const [text, setText] = useState("");
  const quick = ["Привет!", "Я сдал макет!", "Ты самый лучший", "Мне нужен кофе", "Комиссия, я готов!"];
  const go = (t) => { store.closeSheet(); onSay(t); };
  return html`<${Sheet} title="Что сказать?">
    <div class="chips" style="margin-bottom:12px">${quick.map((q) => html`<button class="chip" onClick=${() => go(q)}>${q}</button>`)}</div>
    <div class="pill-input"><input value=${text} maxlength="120" placeholder="Напиши фразу…" onInput=${(e) => setText(e.target.value)}
      onKeyDown=${(e) => e.key === "Enter" && go(text)} autofocus />
      <button class="btn primary" onClick=${() => go(text)}><${Icon} name="send" /></button></div>
    <div class="tiny muted" style="margin-top:10px">Питомец повторит фразу смешным голосом (если телефон поддерживает озвучку) или на своём «зверином языке».</div>
  </${Sheet}>`;
}

// ---------- игры ----------
function GamesScreen() {
  const cap = store.boot?.pet ? 30 : 30;
  return html`<div class="fade-in">
    <div class="row between" style="padding:22px 0 14px"><h1 class="h1">Игры</h1><span class="coins">🪙 ${store.boot?.coins ?? ""}</span></div>
    <div class="muted small" style="margin-bottom:14px">Играй с питомцем — он радуется, а ты получаешь монеты (до ${cap} 🪙 в день). Отличный способ переключиться на 3 минуты.</div>
    ${GAME_LIST.map(([id, icon, title, sub]) => html`<div class="card click row" onClick=${() => store.push(GAME_SCREENS[id])}>
      <div class="emoji-box" style="font-size:26px">${icon}</div>
      <div class="grow"><div class="h3">${title}</div><div class="tiny muted">${sub}</div></div><${Icon} name="chevron" size="18" /></div>`)}
  </div>`;
}

// ---------- магазин, гардероб, выбор питомца ----------
function Shop({ data, reload }) {
  const p = data.pet;
  const buy = async (s) => { const r = await run(() => api("/pet/buy", { method: "POST", body: { item: s.id } })); if (r) { sfx("coin"); reload(); store.refresh(); } };
  return html`<div class="grid3" style="margin-top:12px">${data.shop.map((s) => {
    const owned = p.owned.includes(s.id);
    return html`<div class="card shop-item">
      ${s.id.startsWith("room_") ? html`<div style="font-size:44px;line-height:64px">${ROOM_EMOJI[s.id]}</div>`
        : html`<div style="width:64px"><${Pet} pet=${{ ...p, mood: "happy", equipped: [s.id] }} /></div>`}
      <div class="small" style="font-weight:700;line-height:1.2">${s.name}</div>
      ${owned ? html`<span class="chip ok">есть</span>` : html`<button class="chip blue" onClick=${() => buy(s)}>🪙 ${s.price}</button>`}
    </div>`;
  })}</div>`;
}

function Wardrobe({ data, reload }) {
  const p = data.pet;
  const wearables = data.shop.filter((s) => s.slot !== "room" && p.owned.includes(s.id));
  const equip = async (s, on) => { const r = await run(() => api("/pet/equip", { method: "POST", body: { item: s.id, on } })); if (r) { sfx("pop"); reload(); } };
  return html`<div class="card" style="margin-top:12px">
    ${wearables.map((s) => { const on = p.equipped.includes(s.id); return html`<div class="kv"><span>${s.name}</span>
      <button class=${"chip" + (on ? " on" : "")} onClick=${() => equip(s, !on)}>${on ? "Снять" : "Надеть"}</button></div>`; })}
    ${!wearables.length && html`<div class="muted small">Купи аксессуар в магазине — и примерь здесь.</div>`}
  </div>`;
}

function Species({ pet, reload }) {
  const [name, setName] = useState(pet.name);
  const save = async (patch) => {
    const r = await run(() => api("/pet/rename", { method: "POST", body: { name: name || pet.name, ...patch } }));
    if (r) { sfx("love"); haptic("success"); reload(); store.refresh(); }
  };
  return html`<div style="margin-top:12px">
    <div class="pet-grid">${Object.entries(SPECIES).map(([id, sp]) => html`
      <button class=${"pet-choice" + (pet.species === id ? " on" : "")} onClick=${() => save({ species: id })}>
        <div style="width:78px;margin:0 auto"><${Pet} pet=${{ ...pet, species: id, mood: "happy", equipped: [] }} /></div>
        <div class="h3" style="font-size:13.5px">${sp.name}</div><div class="tiny muted" style="line-height:1.25">${sp.desc}</div>
      </button>`)}</div>
    <div class="card" style="margin-top:12px">
      <label class="field"><span>Имя</span><div class="pill-input"><input value=${name} maxlength="20" onInput=${(e) => setName(e.target.value)} />
        <button class="btn" onClick=${() => save({})}>OK</button></div></label>
      ${SPECIES[pet.species]?.tint ? html`<div class="field" style="margin:0"><span>Окрас</span><div class="row" style="flex-wrap:wrap">${Object.entries(PET_COLORS).map(([k, [c]]) => html`
        <button onClick=${() => save({ color: k })} style=${{ width: "40px", height: "40px", borderRadius: "50%", background: c, border: pet.color === k ? "3px solid var(--accent)" : "3px solid transparent" }}></button>`)}</div></div>`
        : html`<div class="tiny muted">У этого питомца природный окрас. Менять цвет можно у Кубика, Котика, Щенка, Зайки, Лягушонка и Дракончика.</div>`}
    </div>
  </div>`;
}
