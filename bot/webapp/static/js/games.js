// Мини-игры с питомцем. Монеты начисляет сервер (с дневным лимитом).
import { html, useState, useEffect, useRef, store, api, run, haptic, Header } from "./lib.js";
import { sfx } from "./sound.js";

export const PET_EMOJI = {
  cube: "🐱", cat: "🐱", dog: "🐶", fox: "🦊", capy: "🦫", panda: "🐼", penguin: "🐧", owl: "🦉",
  bunny: "🐰", frog: "🐸", dragon: "🐲",
};

export const GAME_LIST = [
  ["catch", "🧺", "Поймай вкусняшки", "Лови еду, уворачивайся от камней"],
  ["tower", "🏗", "Небоскрёб", "Ставь этажи ровно — кто выше?"],
  ["memory", "🃏", "Память", "Найди пары архитектурных карточек"],
  ["bubbles", "🫧", "Пузыри", "Лопай пузыри за 30 секунд"],
];

async function finish(game, score) {
  const r = await run(() => api("/pet/game", { method: "POST", body: { game, score } }));
  if (r) {
    if (r.earned) { sfx("coin"); haptic("success"); }
    store.toast(r.message);
  }
  return r;
}

function Result({ score, label, onAgain, earned }) {
  return html`<div class="card center fade-in" style="padding:28px 18px;margin-top:14px">
    <div class="label accent">${label}</div>
    <div class="big-num" style="margin-top:8px">${score}</div>
    ${earned != null && html`<div class="muted" style="margin-top:6px">${earned ? `+${earned} 🪙 питомцу` : "монеты на сегодня уже собраны или очков мало"}</div>`}
    <div class="grid2" style="margin-top:18px"><button class="btn" onClick=${() => store.pop()}>Выйти</button>
      <button class="btn primary" onClick=${onAgain}>Ещё раз</button></div>
  </div>`;
}

function useCanvas(draw, deps) {
  const ref = useRef(null);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth, h = c.clientHeight;
    c.width = w * dpr; c.height = h * dpr;
    const g = c.getContext("2d");
    g.scale(dpr, dpr);
    return draw(c, g, w, h);
  }, deps);
  return ref;
}

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

// ---------- Поймай вкусняшки ----------
export function CatchGame({ boot }) {
  const species = store.boot?.pet?.species || "cube";
  const [round, setRound] = useState(0);
  const [hud, setHud] = useState({ score: 0, lives: 3 });
  const [over, setOver] = useState(null);
  const ref = useCanvas((c, g, w, h) => {
    let x = w / 2, target = w / 2, score = 0, lives = 3, items = [], t0 = performance.now(), last = t0, raf, spawn = 0, dead = false;
    const GOOD = ["🍪", "🍎", "🐟", "🥕", "🍰", "⭐"];
    const move = (e) => { const r = c.getBoundingClientRect(); target = Math.max(30, Math.min(w - 30, (e.touches?.[0]?.clientX ?? e.clientX) - r.left)); };
    c.addEventListener("pointermove", move);
    c.addEventListener("pointerdown", move);
    const loop = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now;
      const speed = 1 + (now - t0) / 25000;
      spawn -= dt;
      if (spawn <= 0) {
        spawn = Math.max(0.35, 0.9 - (now - t0) / 60000);
        const bad = Math.random() < 0.22;
        items.push({ x: 20 + Math.random() * (w - 40), y: -20, v: (120 + Math.random() * 80) * speed, e: bad ? "🪨" : GOOD[Math.floor(Math.random() * GOOD.length)], bad });
      }
      x += (target - x) * Math.min(1, dt * 14);
      g.clearRect(0, 0, w, h);
      g.textAlign = "center"; g.textBaseline = "middle";
      g.font = "26px system-ui";
      for (const it of items) { it.y += it.v * dt; g.fillText(it.e, it.x, it.y); }
      g.font = "44px system-ui";
      g.fillText(PET_EMOJI[species] || "🐱", x, h - 40);
      g.font = "30px system-ui";
      g.fillText("🧺", x, h - 12);
      items = items.filter((it) => {
        if (it.y > h - 60 && it.y < h - 20 && Math.abs(it.x - x) < 36) {
          if (it.bad) { lives -= 1; sfx("ouch"); haptic("error"); } else { score += it.e === "⭐" ? 3 : 1; sfx("pop"); haptic("light"); }
          setHud({ score, lives });
          return false;
        }
        return it.y < h + 30;
      });
      if (lives <= 0 && !dead) {
        dead = true;
        sfx("fail");
        finish("catch", score).then((r) => setOver({ score, earned: r?.earned }));
        return;
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); c.removeEventListener("pointermove", move); c.removeEventListener("pointerdown", move); };
  }, [round]);
  const again = () => { setOver(null); setHud({ score: 0, lives: 3 }); setRound(round + 1); };
  return html`<div class="fade-in"><${Header} title="Поймай вкусняшки" sub="Води пальцем по полю. Камни 🪨 отнимают жизнь" />
    <div class="row between" style="margin-bottom:10px"><span class="chip blue">Очки: ${hud.score}</span><span class="chip">${"❤️".repeat(Math.max(0, hud.lives))}</span></div>
    ${over ? html`<${Result} score=${over.score} earned=${over.earned} label="Поймано" onAgain=${again} />`
      : html`<canvas ref=${ref} class="game-canvas" key=${round}></canvas>`}
  </div>`;
}

// ---------- Небоскрёб ----------
export function TowerGame() {
  const [round, setRound] = useState(0);
  const [floors, setFloors] = useState(0);
  const [over, setOver] = useState(null);
  const ref = useCanvas((c, g, w, h) => {
    const BH = 26;
    const accent = css("--accent") || "#4f8cff", hot = css("--hot") || "#ff5a36", line = css("--line-2");
    let stack = [{ x: w / 2 - 70, w: 140 }], cur = { x: 0, w: 140, dir: 1 }, speed = 160, raf, last = performance.now(), cam = 0, dead = false, falling = null;
    const drop = () => {
      if (dead) return;
      const top = stack[stack.length - 1];
      const l = Math.max(cur.x, top.x), r = Math.min(cur.x + cur.w, top.x + top.w);
      if (r - l <= 2) {
        dead = true; sfx("fail"); haptic("error");
        falling = { ...cur, y: stack.length, vy: 0 };
        const n = stack.length - 1;
        setTimeout(() => finish("tower", n).then((res) => setOver({ score: n, earned: res?.earned })), 700);
        return;
      }
      const perfect = Math.abs(cur.x - top.x) < 4;
      const nb = perfect ? { x: top.x, w: top.w } : { x: l, w: r - l };
      stack.push(nb);
      sfx(perfect ? "coin" : "tap"); haptic(perfect ? "medium" : "light");
      setFloors(stack.length - 1);
      cur = { x: cur.dir > 0 ? -nb.w : w, w: nb.w, dir: cur.dir > 0 ? 1 : -1 };
      cur.x = Math.random() < 0.5 ? -nb.w : w; cur.dir = cur.x < 0 ? 1 : -1;
      speed = Math.min(420, speed + 12);
    };
    c.addEventListener("pointerdown", drop);
    const loop = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now;
      if (!dead) {
        cur.x += cur.dir * speed * dt;
        if (cur.x > w - cur.w * 0.2) cur.dir = -1;
        if (cur.x < -cur.w * 0.8) cur.dir = 1;
      }
      const wantCam = Math.max(0, (stack.length + 2) * BH - h * 0.6);
      cam += (wantCam - cam) * Math.min(1, dt * 5);
      g.clearRect(0, 0, w, h);
      const yOf = (i) => h - (i + 1) * BH + cam;
      g.strokeStyle = line; g.beginPath(); g.moveTo(0, yOf(0) + BH); g.lineTo(w, yOf(0) + BH); g.stroke();
      stack.forEach((b, i) => {
        g.fillStyle = i === 0 ? "#555c66" : i % 2 ? accent : hot;
        g.globalAlpha = i === 0 ? 1 : 0.9;
        g.fillRect(b.x, yOf(i), b.w, BH - 3);
        g.globalAlpha = 0.35; g.fillStyle = "#fff";
        for (let wx = b.x + 8; wx < b.x + b.w - 10; wx += 18) if (i) g.fillRect(wx, yOf(i) + 7, 8, 9);
        g.globalAlpha = 1;
      });
      if (!dead) { g.fillStyle = stack.length % 2 ? accent : hot; g.fillRect(cur.x, yOf(stack.length), cur.w, BH - 3); }
      if (falling) { falling.vy += 900 * dt; falling.y -= falling.vy * dt / BH; g.fillStyle = "#888"; g.fillRect(falling.x, yOf(falling.y), falling.w, BH - 3); }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); c.removeEventListener("pointerdown", drop); };
  }, [round]);
  const again = () => { setOver(null); setFloors(0); setRound(round + 1); };
  return html`<div class="fade-in"><${Header} title="Небоскрёб" sub="Нажимай, чтобы поставить этаж ровно на предыдущий" />
    <div class="row between" style="margin-bottom:10px"><span class="chip blue">Этажей: ${floors}</span><span class="chip">идеально = 🪙 звук</span></div>
    ${over ? html`<${Result} score=${over.score} earned=${over.earned} label="Этажей построено" onAgain=${again} />`
      : html`<canvas ref=${ref} class="game-canvas" key=${round}></canvas>`}
  </div>`;
}

// ---------- Память ----------
const CARDS = ["🏛", "🏗", "🗼", "🏰", "🕌", "🌉", "🏠", "🏢"];
function shuffled() {
  const a = [...CARDS, ...CARDS].map((e, i) => ({ id: i, e, open: false, done: false }));
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
export function MemoryGame() {
  const [cards, setCards] = useState(shuffled);
  const [picked, setPicked] = useState([]);
  const [moves, setMoves] = useState(0);
  const [over, setOver] = useState(null);
  const flip = (c) => {
    if (c.open || c.done || picked.length === 2) return;
    sfx("tap"); haptic("select");
    const next = cards.map((x) => (x.id === c.id ? { ...x, open: true } : x));
    const p = [...picked, c];
    setCards(next); setPicked(p);
    if (p.length === 2) {
      setMoves(moves + 1);
      setTimeout(() => {
        const match = p[0].e === p[1].e;
        if (match) sfx("love"); else sfx("tap");
        const after = next.map((x) => (p.some((y) => y.id === x.id) ? { ...x, open: match, done: match } : x));
        setCards(after); setPicked([]);
        if (after.every((x) => x.done)) {
          const score = Math.max(4, 30 - (moves + 1 - 8) * 2);
          sfx("win");
          finish("memory", score).then((r) => setOver({ score, earned: r?.earned, moves: moves + 1 }));
        }
      }, match_delay(p));
    }
  };
  const again = () => { setCards(shuffled()); setPicked([]); setMoves(0); setOver(null); };
  return html`<div class="fade-in"><${Header} title="Память" sub="Открывай по две карточки и ищи пары" />
    <div class="row between" style="margin-bottom:10px"><span class="chip blue">Ходов: ${moves}</span><span class="chip">пар: ${cards.filter((c) => c.done).length / 2} / 8</span></div>
    ${over ? html`<${Result} score=${over.score} earned=${over.earned} label=${`Готово за ${over.moves} ходов · очки`} onAgain=${again} />`
      : html`<div class="memory">${cards.map((c) => html`<button class=${"mem-card" + (c.open || c.done ? " open" : "") + (c.done ? " done" : "")} onClick=${() => flip(c)}>
        <span>${c.open || c.done ? c.e : ""}</span></button>`)}</div>`}
  </div>`;
}
const match_delay = (p) => (p[0].e === p[1].e ? 250 : 750);

// ---------- Пузыри ----------
export function BubblesGame() {
  const [round, setRound] = useState(0);
  const [bubbles, setBubbles] = useState([]);
  const [score, setScore] = useState(0);
  const [time, setTime] = useState(30);
  const [over, setOver] = useState(null);
  const scoreRef = useRef(0);
  useEffect(() => {
    scoreRef.current = 0;
    let t = 30, id = 0;
    const spawn = setInterval(() => {
      setBubbles((b) => [...b.filter((x) => Date.now() - x.born < 4200), {
        id: id++, x: 5 + Math.random() * 80, size: 38 + Math.random() * 34, born: Date.now(),
        gold: Math.random() < 0.1, hue: Math.floor(Math.random() * 360),
      }]);
    }, 420);
    const clock = setInterval(() => {
      t -= 1; setTime(t);
      if (t <= 0) {
        clearInterval(spawn); clearInterval(clock); setBubbles([]); sfx("win");
        const s = scoreRef.current;
        finish("bubbles", s).then((r) => setOver({ score: s, earned: r?.earned }));
      }
    }, 1000);
    return () => { clearInterval(spawn); clearInterval(clock); };
  }, [round]);
  const pop = (b) => {
    sfx("bubble"); haptic("light");
    scoreRef.current += b.gold ? 5 : 1;
    setScore(scoreRef.current);
    setBubbles((all) => all.filter((x) => x.id !== b.id));
  };
  const again = () => { setOver(null); setScore(0); setTime(30); setRound(round + 1); };
  return html`<div class="fade-in"><${Header} title="Пузыри" sub="Лопай пузыри. Золотые — по 5 очков" />
    <div class="row between" style="margin-bottom:10px"><span class="chip blue">Очки: ${score}</span><span class="chip">⏱ ${time} с</span></div>
    ${over ? html`<${Result} score=${over.score} earned=${over.earned} label="Лопнуто" onAgain=${again} />`
      : html`<div class="game-canvas bubbles-field" key=${round}>${bubbles.map((b) => html`<button key=${b.id} class=${"bubble-b" + (b.gold ? " gold" : "")}
          style=${{ left: b.x + "%", width: b.size + "px", height: b.size + "px", "--h": b.hue }} onPointerDown=${() => pop(b)}></button>`)}</div>`}
  </div>`;
}

export const GAME_SCREENS = { catch: CatchGame, tower: TowerGame, memory: MemoryGame, bubbles: BubblesGame };
