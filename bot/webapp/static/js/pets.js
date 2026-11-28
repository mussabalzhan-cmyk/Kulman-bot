// Виды питомцев и их рисунки (SVG) с эмоциями, морганием и говорящим ртом.
import { html } from "./lib.js";
import { PET_COLORS } from "./data.js";

const INK = "#24222c";
const PINK = "#ff8fa3";

// у кого можно менять цвет — у остальных свой природный окрас
export const SPECIES = {
  cube: { name: "Кубик", desc: "архитектурный кот-кубик", tint: true },
  cat: { name: "Котик", desc: "любит рыбку и лежать на чертежах", tint: true },
  dog: { name: "Щенок", desc: "верный друг на ночных подачах", tint: true },
  fox: { name: "Лисёнок", desc: "хитро находит аналоги", tint: false },
  capy: { name: "Капибара", desc: "спокойствие перед любым просмотром", tint: false },
  panda: { name: "Панда", desc: "ест бамбук и не паникует", tint: false },
  penguin: { name: "Пингвин", desc: "строгий, как комиссия", tint: false },
  owl: { name: "Совёнок", desc: "для ночных сов-архитекторов", tint: false },
  bunny: { name: "Зайка", desc: "быстро бегает до копицентра", tint: true },
  frog: { name: "Лягушонок", desc: "обожает брокколи", tint: true },
  dragon: { name: "Дракончик", desc: "защищает твой макет", tint: true },
};

function palette(pet) {
  const def = { cube: "sand", cat: "peach", dog: "sand", bunny: "lilac", frog: "mint", dragon: "mint" };
  const sp = SPECIES[pet.species] ? pet.species : "cube";
  const key = SPECIES[sp].tint ? (pet.color && pet.color !== "sand" ? pet.color : (def[sp] || "sand")) : null;
  if (sp === "frog" && (!pet.color || pet.color === "sand")) return ["#8fd16a", "#5fae45"];
  return key ? PET_COLORS[key] : null;
}

// ---------- глаза и рот ----------

function Eye({ x, y, r, expr, side, white }) {
  switch (expr) {
    case "happy": case "laugh":
      return html`<path d=${`M${x - r} ${y + 2}q${r} ${-r * 1.7} ${2 * r} 0`} stroke=${INK} stroke-width="3.2" fill="none" stroke-linecap="round"/>`;
    case "sleepy":
      return html`<path d=${`M${x - r} ${y}q${r} ${r * 0.9} ${2 * r} 0`} stroke=${INK} stroke-width="3" fill="none" stroke-linecap="round"/>`;
    case "love":
      return html`<path d=${`M${x} ${y + r}l${-r} ${-r}a${r / 2} ${r / 2} 0 0 1 ${r} ${-r * 0.9}a${r / 2} ${r / 2} 0 0 1 ${r} ${r * 0.9}z`} fill="#ff3b6b"/>`;
    case "dizzy":
      return html`<g stroke=${INK} stroke-width="3" stroke-linecap="round"><path d=${`M${x - r} ${y - r}l${2 * r} ${2 * r}M${x + r} ${y - r}l${-2 * r} ${2 * r}`}/></g>`;
    case "yuck":
      return html`<path d=${side < 0 ? `M${x - r} ${y - r}l${2 * r} ${r}l${-2 * r} ${r}` : `M${x + r} ${y - r}l${-2 * r} ${r}l${2 * r} ${r}`} stroke=${INK} stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`;
    case "wink":
      if (side > 0) return html`<path d=${`M${x - r} ${y + 1}q${r} ${-r * 1.4} ${2 * r} 0`} stroke=${INK} stroke-width="3" fill="none" stroke-linecap="round"/>`;
      break;
    default:
  }
  const big = expr === "surprised" ? 1.35 : 1;
  const look = expr === "listen" ? -2 : expr === "sad" ? 1 : 0;
  return html`<g class=${["surprised", "listen"].includes(expr) ? "" : "blink"}>
    ${white && html`<circle cx=${x} cy=${y} r=${r * 1.55 * big} fill="#fff"/>`}
    <ellipse cx=${x} cy=${y + look} rx=${r * 0.82 * big} ry=${r * big} fill=${INK}/>
    <circle cx=${x + r * 0.3} cy=${y - r * 0.35 + look} r=${r * 0.32} fill="#fff"/>
  </g>`;
}

function Brows({ ex, y, r, expr }) {
  if (!["sad", "angry", "listen"].includes(expr)) return null;
  const tilt = expr === "angry" ? 4 : -4;
  return html`<g stroke=${INK} stroke-width="2.6" stroke-linecap="round">
    <path d=${`M${ex[0] - r} ${y - r * 2.1 - tilt}L${ex[0] + r} ${y - r * 2.1 + tilt}`}/>
    <path d=${`M${ex[1] - r} ${y - r * 2.1 + tilt}L${ex[1] + r} ${y - r * 2.1 - tilt}`}/></g>`;
}

function Mouth({ x, y, expr, open, style }) {
  if (open > 0.05) {
    const ry = 3 + open * 9;
    return html`<ellipse cx=${x} cy=${y + ry / 2} rx=${6 + open * 3} ry=${ry} fill="#5a1f2c"/>
      <ellipse cx=${x} cy=${y + ry * 1.1} rx=${4 + open * 2} ry=${ry * 0.45} fill=${PINK}/>`;
  }
  switch (expr) {
    case "laugh": case "eat":
      return html`<path d=${`M${x - 11} ${y}h22q0 14 -11 14t-11 -14z`} fill="#5a1f2c" class=${expr === "eat" ? "chew" : ""}/>
        <path d=${`M${x - 6} ${y + 9}q6 -5 12 0q-6 5 -12 0`} fill=${PINK}/>`;
    case "surprised": case "listen":
      return html`<ellipse cx=${x} cy=${y + 3} rx="5" ry=${expr === "listen" ? 3 : 6} fill="#5a1f2c"/>`;
    case "sad": case "dizzy":
      return html`<path d=${`M${x - 8} ${y + 6}q8 -7 16 0`} stroke=${INK} stroke-width="3" fill="none" stroke-linecap="round"/>`;
    case "yuck":
      return html`<path d=${`M${x - 9} ${y + 3}q9 -5 18 0`} stroke=${INK} stroke-width="3" fill="none" stroke-linecap="round"/>
        <path d=${`M${x + 1} ${y + 2}q4 9 9 2z`} fill=${PINK}/>`;
    case "sleepy":
      return html`<path d=${`M${x - 4} ${y + 3}h8`} stroke=${INK} stroke-width="3" stroke-linecap="round"/>`;
    default:
  }
  if (style === "cat") {
    return html`<path d=${`M${x - 9} ${y}q4.5 6 9 0q4.5 6 9 0`} stroke=${INK} stroke-width="2.8" fill="none" stroke-linecap="round"/>`;
  }
  return html`<path d=${`M${x - 9} ${y}q9 10 18 0`} stroke=${INK} stroke-width="3" fill="none" stroke-linecap="round"/>`;
}

// ---------- тела видов ----------
// каждая функция возвращает { back, front, eyes:[x,y,r], mouth:[x,y], top, neck, style, white }

function cube([c1, c2]) {
  return {
    back: html`<path d="M36 44 L44 16 L62 38 Z" fill=${c2}/><path d="M124 44 L116 16 L98 38 Z" fill=${c2}/>
      <rect x="26" y="32" width="108" height="104" rx="38" fill=${c1}/>
      <rect x="26" y="96" width="108" height="40" rx="20" fill=${c2} opacity=".35"/>
      <rect x="42" y="130" width="22" height="13" rx="6" fill=${c2}/><rect x="96" y="130" width="22" height="13" rx="6" fill=${c2}/>`,
    eyes: [[60, 76], [100, 76], 6.5], mouth: [80, 94], top: 32, neck: 116,
  };
}

function cat([c1, c2]) {
  return {
    back: html`<path d="M118 124q34 -6 26 -40q-3 -10 -10 -6q6 22 -18 32z" fill=${c2}/>
      <ellipse cx="80" cy="126" rx="42" ry="22" fill=${c2}/>
      <path d="M38 52 L42 12 L74 36 Z" fill=${c1}/><path d="M122 52 L118 12 L86 36 Z" fill=${c1}/>
      <path d="M44 42 L46 22 L62 36 Z" fill=${PINK} opacity=".7"/><path d="M116 42 L114 22 L98 36 Z" fill=${PINK} opacity=".7"/>
      <ellipse cx="80" cy="76" rx="50" ry="44" fill=${c1}/>
      <ellipse cx="58" cy="140" rx="12" ry="7" fill=${c1}/><ellipse cx="102" cy="140" rx="12" ry="7" fill=${c1}/>`,
    front: html`<path d="M76 88h8l-4 5z" fill=${PINK}/>
      <g stroke=${INK} stroke-width="1.4" opacity=".55" stroke-linecap="round"><path d="M46 90l-18 -3M46 95l-18 3M114 90l18 -3M114 95l18 3"/></g>`,
    eyes: [[62, 74], [98, 74], 6.5], mouth: [80, 96], top: 34, neck: 112, style: "cat",
  };
}

function dog([c1, c2]) {
  return {
    back: html`<ellipse cx="80" cy="128" rx="40" ry="20" fill=${c1}/>
      <path d="M110 126q26 -4 24 -28" stroke=${c2} stroke-width="9" fill="none" stroke-linecap="round"/>
      <circle cx="80" cy="76" r="46" fill=${c1}/>
      <ellipse cx="34" cy="78" rx="14" ry="30" fill=${c2} transform="rotate(14 34 78)"/>
      <ellipse cx="126" cy="78" rx="14" ry="30" fill=${c2} transform="rotate(-14 126 78)"/>
      <ellipse cx="100" cy="62" rx="16" ry="14" fill=${c2} opacity=".45"/>
      <ellipse cx="80" cy="98" rx="24" ry="17" fill="#fff" opacity=".55"/>
      <ellipse cx="60" cy="142" rx="12" ry="7" fill=${c2}/><ellipse cx="100" cy="142" rx="12" ry="7" fill=${c2}/>`,
    front: html`<ellipse cx="80" cy="88" rx="8" ry="6" fill=${INK}/><ellipse cx="78" cy="86" rx="2.5" ry="1.6" fill="#fff" opacity=".7"/>`,
    eyes: [[62, 70], [98, 70], 6.5], mouth: [80, 98], top: 30, neck: 114,
  };
}

function fox() {
  const o = "#f0843a", d = "#c9622a";
  return {
    back: html`<path d="M114 128q40 -2 34 -44q-4 -14 -14 -4q6 30 -24 34z" fill=${o}/><path d="M138 86q10 -10 8 -2q-2 8 -8 6z" fill="#fff"/>
      <ellipse cx="80" cy="128" rx="38" ry="20" fill=${d}/>
      <path d="M34 58 L36 10 L72 38 Z" fill=${o}/><path d="M126 58 L124 10 L88 38 Z" fill=${o}/>
      <path d="M42 46 L42 22 L62 38 Z" fill="#3a2418"/><path d="M118 46 L118 22 L98 38 Z" fill="#3a2418"/>
      <ellipse cx="80" cy="78" rx="50" ry="42" fill=${o}/>
      <path d="M32 82q22 6 34 0q6 30 14 32q8 -2 14 -32q12 6 34 0q-10 36 -48 38q-38 -2 -48 -38z" fill="#fff"/>
      <ellipse cx="60" cy="142" rx="10" ry="6" fill="#3a2418"/><ellipse cx="100" cy="142" rx="10" ry="6" fill="#3a2418"/>`,
    front: html`<ellipse cx="80" cy="96" rx="5" ry="4" fill=${INK}/>`,
    eyes: [[60, 74], [100, 74], 6], mouth: [80, 103], top: 34, neck: 116, style: "cat",
  };
}

function capy() {
  const b = "#a8744a", d = "#8a5c37";
  return {
    back: html`<rect x="22" y="36" width="116" height="104" rx="44" fill=${b}/>
      <circle cx="44" cy="40" r="9" fill=${d}/><circle cx="116" cy="40" r="9" fill=${d}/>
      <rect x="46" y="80" width="68" height="48" rx="24" fill="#c08c60"/>
      <rect x="36" y="132" width="24" height="12" rx="6" fill=${d}/><rect x="100" y="132" width="24" height="12" rx="6" fill=${d}/>`,
    front: html`<ellipse cx="72" cy="94" rx="3" ry="4" fill=${INK}/><ellipse cx="88" cy="94" rx="3" ry="4" fill=${INK}/>`,
    eyes: [[56, 66], [104, 66], 5], mouth: [80, 110], top: 36, neck: 122,
  };
}

function panda() {
  return {
    back: html`<ellipse cx="80" cy="128" rx="42" ry="22" fill="#2b2b33"/>
      <circle cx="40" cy="38" r="15" fill="#2b2b33"/><circle cx="120" cy="38" r="15" fill="#2b2b33"/>
      <circle cx="80" cy="78" r="48" fill="#f7f7f5"/>
      <ellipse cx="60" cy="76" rx="13" ry="16" fill="#2b2b33" transform="rotate(-25 60 76)"/>
      <ellipse cx="100" cy="76" rx="13" ry="16" fill="#2b2b33" transform="rotate(25 100 76)"/>
      <ellipse cx="58" cy="142" rx="13" ry="7" fill="#2b2b33"/><ellipse cx="102" cy="142" rx="13" ry="7" fill="#2b2b33"/>`,
    front: html`<ellipse cx="80" cy="92" rx="6" ry="4.5" fill=${INK}/>`,
    eyes: [[61, 76], [99, 76], 5], mouth: [80, 100], top: 30, neck: 120, white: true,
  };
}

function penguin() {
  const n = "#22304a";
  return {
    back: html`<ellipse cx="80" cy="84" rx="52" ry="62" fill=${n}/>
      <ellipse cx="30" cy="96" rx="10" ry="26" fill=${n} transform="rotate(20 30 96)"/>
      <ellipse cx="130" cy="96" rx="10" ry="26" fill=${n} transform="rotate(-20 130 96)"/>
      <path d="M80 50c-26 -16 -44 8 -38 28c4 14 10 18 8 34c0 18 14 28 30 28s30 -10 30 -28c-2 -16 4 -20 8 -34c6 -20 -12 -44 -38 -28z" fill="#fff"/>
      <ellipse cx="62" cy="144" rx="13" ry="6" fill="#ffa23a"/><ellipse cx="98" cy="144" rx="13" ry="6" fill="#ffa23a"/>`,
    front: html`<path d="M71 84h18l-9 9z" fill="#ffa23a"/>`,
    eyes: [[64, 72], [96, 72], 5.5], mouth: [80, 100], top: 24, neck: 112,
  };
}

function owl() {
  const b = "#8b6a4f", l = "#e9d8bf";
  return {
    back: html`<ellipse cx="80" cy="88" rx="54" ry="58" fill=${b}/>
      <path d="M34 46 L36 16 L58 38 Z" fill=${b}/><path d="M126 46 L124 16 L102 38 Z" fill=${b}/>
      <circle cx="58" cy="72" r="20" fill=${l}/><circle cx="102" cy="72" r="20" fill=${l}/>
      <ellipse cx="80" cy="116" rx="30" ry="24" fill=${l} opacity=".8"/>
      <g stroke=${b} stroke-width="2" fill="none" opacity=".7"><path d="M64 108l6 5 6-5M84 108l6 5 6-5M74 120l6 5 6-5"/></g>
      <path d="M58 144h12M90 144h12" stroke="#f0a43a" stroke-width="6" stroke-linecap="round"/>`,
    front: html`<path d="M74 84h12l-6 10z" fill="#f0a43a"/>`,
    eyes: [[58, 72], [102, 72], 7.5], mouth: [80, 100], top: 30, neck: 118, white: true,
  };
}

function bunny([c1, c2]) {
  return {
    back: html`<ellipse cx="60" cy="34" rx="12" ry="34" fill=${c1} transform="rotate(-8 60 34)"/>
      <ellipse cx="100" cy="34" rx="12" ry="34" fill=${c1} transform="rotate(8 100 34)"/>
      <ellipse cx="60" cy="36" rx="6" ry="24" fill=${PINK} opacity=".6" transform="rotate(-8 60 36)"/>
      <ellipse cx="100" cy="36" rx="6" ry="24" fill=${PINK} opacity=".6" transform="rotate(8 100 36)"/>
      <ellipse cx="80" cy="128" rx="38" ry="20" fill=${c2}/>
      <circle cx="80" cy="84" r="44" fill=${c1}/>
      <ellipse cx="60" cy="142" rx="14" ry="7" fill=${c1}/><ellipse cx="100" cy="142" rx="14" ry="7" fill=${c1}/>`,
    front: html`<ellipse cx="80" cy="94" rx="5" ry="3.5" fill=${PINK}/><rect x="76" y="104" width="4" height="6" rx="1" fill="#fff"/><rect x="80.5" y="104" width="4" height="6" rx="1" fill="#fff"/>`,
    eyes: [[62, 80], [98, 80], 6.5], mouth: [80, 99], top: 46, neck: 120, style: "cat",
  };
}

function frog([c1, c2]) {
  return {
    back: html`<ellipse cx="80" cy="128" rx="44" ry="20" fill=${c2}/>
      <circle cx="52" cy="54" r="22" fill=${c1}/><circle cx="108" cy="54" r="22" fill=${c1}/>
      <ellipse cx="80" cy="92" rx="58" ry="42" fill=${c1}/>
      <ellipse cx="80" cy="112" rx="34" ry="18" fill="#fff" opacity=".35"/>
      <ellipse cx="52" cy="142" rx="16" ry="7" fill=${c2}/><ellipse cx="108" cy="142" rx="16" ry="7" fill=${c2}/>`,
    front: html`<circle cx="74" cy="84" r="1.8" fill=${INK}/><circle cx="86" cy="84" r="1.8" fill=${INK}/>`,
    eyes: [[52, 52], [108, 52], 7], mouth: [80, 96], top: 38, neck: 122, white: true,
  };
}

function dragon([c1, c2]) {
  return {
    back: html`<path d="M34 80 Q2 40 10 96 Q20 86 30 100z" fill=${c2} opacity=".9"/><path d="M126 80 Q158 40 150 96 Q140 86 130 100z" fill=${c2} opacity=".9"/>
      <path d="M112 128q34 4 38 -24l-10 2q-4 16 -28 12z" fill=${c2}/>
      <ellipse cx="80" cy="126" rx="40" ry="22" fill=${c1}/>
      <ellipse cx="80" cy="128" rx="24" ry="16" fill="#fff3c4" opacity=".75"/>
      <path d="M54 40 L50 14 L66 34 Z" fill="#ffd34d"/><path d="M106 40 L110 14 L94 34 Z" fill="#ffd34d"/>
      <circle cx="80" cy="76" r="44" fill=${c1}/>
      <path d="M70 34l5 -9 5 9 5 -9 5 9z" fill=${c2}/>
      <ellipse cx="60" cy="142" rx="12" ry="7" fill=${c2}/><ellipse cx="100" cy="142" rx="12" ry="7" fill=${c2}/>`,
    front: html`<circle cx="74" cy="90" r="2" fill=${INK}/><circle cx="86" cy="90" r="2" fill=${INK}/>`,
    eyes: [[62, 72], [98, 72], 7], mouth: [80, 100], top: 32, neck: 116,
  };
}

const BODIES = { cube, cat, dog, fox, capy, panda, penguin, owl, bunny, frog, dragon };

// ---------- аксессуары ----------
function Accessories({ eq, b }) {
  const [[lx, ly], [rx], r] = b.eyes;
  const dy = b.top - 32;
  const gr = Math.max(11, r * 1.9);
  return html`
    ${eq.has("face_glasses") && html`<g fill="none" stroke="#1d1d24" stroke-width="3"><circle cx=${lx} cy=${ly} r=${gr}/><circle cx=${rx} cy=${ly} r=${gr}/>
      <path d=${`M${lx + gr} ${ly}H${rx - gr}`}/></g>`}
    ${eq.has("neck_scarf") && html`<g transform=${`translate(0 ${b.neck - 112})`}><path d="M34 104q46 16 92 0v12q-46 14 -92 0z" fill="#e2483d"/><rect x="96" y="110" width="12" height="24" rx="4" fill="#c63a31"/></g>`}
    ${eq.has("neck_bow") && html`<g transform=${`translate(0 ${b.neck - 112})`}><path d="M80 110 62 102v18zM80 110l18 -8v18z" fill="#1f2a44"/><circle cx="80" cy="110" r="5" fill="#2c3b5e"/></g>`}
    <g transform=${`translate(0 ${dy})`}>
      ${eq.has("hat_beret") && html`<ellipse cx="72" cy="30" rx="40" ry="11" fill="#2c2c3a" transform="rotate(-8 72 30)"/><rect x="70" y="12" width="5" height="9" rx="2" fill="#2c2c3a"/>`}
      ${eq.has("hat_helmet") && html`<path d="M36 38q0-30 44-30t44 30z" fill="#ffc83d"/><rect x="30" y="35" width="100" height="8" rx="4" fill="#f0b21f"/><rect x="76" y="8" width="8" height="28" rx="3" fill="#f0b21f"/>`}
      ${eq.has("hat_crown") && html`<path d="M52 34 56 8l12 14 12-18 12 18 12-14 4 26z" fill="#ffd34d" stroke="#e6a817" stroke-width="2"/>`}
    </g>`;
}

export function PetSVG({ pet, expr, mouth = 0, cls = "", onClick, onPointerDown }) {
  const sp = BODIES[pet.species] ? pet.species : "cube";
  const b = BODIES[sp](palette(pet) || ["#f2c58b", "#d99c58"]);
  const eq = new Set(pet.equipped || []);
  const mood = pet.mood;
  const e = expr || (mood === "sleepy" ? "sleepy" : mood === "sad" || mood === "hungry" ? "sad" : mood === "happy" ? "happy" : "normal");
  const [[lx, ly], [rx, ry], r] = b.eyes;
  const blush = eq.has("face_blush") || ["happy", "laugh", "love"].includes(e);
  return html`<svg viewBox="0 0 160 160" class=${cls} onClick=${onClick} onPointerDown=${onPointerDown}>
    <ellipse cx="80" cy="150" rx="46" ry="6" fill="rgba(0,0,0,.18)"/>
    ${b.back}
    ${blush && html`<ellipse cx=${lx - 4} cy=${ly + r * 2.6} rx="8" ry="4.5" fill="#ff7b8f" opacity=".5"/><ellipse cx=${rx + 4} cy=${ry + r * 2.6} rx="8" ry="4.5" fill="#ff7b8f" opacity=".5"/>`}
    <${Eye} x=${lx} y=${ly} r=${r} expr=${e} side=${-1} white=${b.white} />
    <${Eye} x=${rx} y=${ry} r=${r} expr=${e} side=${1} white=${b.white} />
    <${Brows} ex=${[lx, rx]} y=${ly} r=${r} expr=${e} />
    ${b.front}
    <${Mouth} x=${b.mouth[0]} y=${b.mouth[1]} expr=${e} open=${mouth} style=${b.style} />
    <${Accessories} eq=${eq} b=${b} />
    ${e === "sleepy" && html`<text x="128" y="30" font-size="18" font-weight="800" fill="var(--muted)" class="zzz">z</text><text x="142" y="16" font-size="13" font-weight="800" fill="var(--muted)" class="zzz">z</text>`}
    ${e === "dizzy" && html`<g class="spin" style="transform-origin:80px 22px"><text x="58" y="28" font-size="14">⭐</text><text x="88" y="20" font-size="12">✨</text></g>`}
  </svg>`;
}
