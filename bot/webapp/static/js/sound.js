// Звуки без файлов (Web Audio), «повторюшка» с микрофона и озвучка текста смешным голосом.
import { storage } from "./lib.js";

let ctx = null;
export function audio() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
  }
  if (ctx.state === "suspended") ctx.resume();
  return ctx;
}

export const soundOn = () => storage("kulman.sound") !== false;
export const setSoundOn = (v) => storage("kulman.sound", v);

function tone(freq, dur, { type = "sine", vol = 0.2, to = null, delay = 0 } = {}) {
  const a = audio();
  if (!a) return;
  const t = a.currentTime + delay;
  const o = a.createOscillator();
  const g = a.createGain();
  o.type = type;
  o.frequency.setValueAtTime(freq, t);
  if (to) o.frequency.exponentialRampToValueAtTime(to, t + dur);
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(vol, t + 0.015);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  o.connect(g).connect(a.destination);
  o.start(t);
  o.stop(t + dur + 0.02);
}

function noise(dur, { vol = 0.15, filter = 1200, delay = 0 } = {}) {
  const a = audio();
  if (!a) return;
  const len = Math.floor(a.sampleRate * dur);
  const buf = a.createBuffer(1, len, a.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / len);
  const src = a.createBufferSource();
  src.buffer = buf;
  const f = a.createBiquadFilter();
  f.type = "lowpass";
  f.frequency.value = filter;
  const g = a.createGain();
  g.gain.value = vol;
  src.connect(f).connect(g).connect(a.destination);
  src.start(a.currentTime + delay);
}

const FX = {
  pop: () => tone(600, 0.08, { to: 900, type: "triangle" }),
  boing: () => tone(180, 0.35, { to: 520, type: "sine", vol: 0.25 }),
  giggle: () => [0, 0.09, 0.18, 0.27].forEach((d, i) => tone(700 + i * 90, 0.07, { delay: d, type: "triangle", vol: 0.15 })),
  laugh: () => [0, 0.12, 0.24, 0.36, 0.48].forEach((d, i) => tone(520 - i * 30, 0.09, { delay: d, type: "square", vol: 0.06, to: 620 - i * 30 })),
  purr: () => { for (let i = 0; i < 10; i++) noise(0.06, { delay: i * 0.07, vol: 0.12, filter: 260 }); },
  chomp: () => { noise(0.07, { vol: 0.25, filter: 1800 }); noise(0.07, { delay: 0.16, vol: 0.2, filter: 1500 }); },
  yuck: () => tone(300, 0.35, { to: 140, type: "sawtooth", vol: 0.08 }),
  love: () => [0, 0.12, 0.24].forEach((d, i) => tone([660, 880, 1046][i], 0.14, { delay: d, vol: 0.14 })),
  ouch: () => tone(900, 0.18, { to: 300, type: "square", vol: 0.07 }),
  dizzy: () => [0, 0.1, 0.2, 0.3, 0.4].forEach((d, i) => tone(i % 2 ? 500 : 700, 0.08, { delay: d, vol: 0.08 })),
  yawn: () => tone(420, 0.8, { to: 180, type: "sine", vol: 0.12 }),
  bubble: () => tone(400 + Math.random() * 500, 0.06, { to: 1200, vol: 0.1 }),
  coin: () => { tone(988, 0.08, { type: "square", vol: 0.06 }); tone(1319, 0.2, { delay: 0.08, type: "square", vol: 0.06 }); },
  fail: () => tone(330, 0.3, { to: 110, type: "triangle", vol: 0.15 }),
  win: () => [523, 659, 784, 1046].forEach((f, i) => tone(f, 0.16, { delay: i * 0.11, type: "triangle", vol: 0.14 })),
  tap: () => tone(1200, 0.03, { type: "triangle", vol: 0.05 }),
};

export function sfx(name) {
  if (!soundOn()) return;
  try { FX[name]?.(); } catch { /* без звука */ }
}

// ---------- «Повторюшка»: слушает, ждёт тишины и повторяет высоким голосом ----------

export function micSupported() {
  return !!(navigator.mediaDevices?.getUserMedia) && !!(window.AudioContext || window.webkitAudioContext);
}

export class Repeater {
  constructor({ onState, onLevel }) {
    this.onState = onState;      // "listening" | "hearing" | "talking" | "idle"
    this.onLevel = onLevel;      // 0..1 — для анимации рта
    this.active = false;
  }

  async start() {
    const a = audio();
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    this.source = a.createMediaStreamSource(this.stream);
    this.proc = a.createScriptProcessor(2048, 1, 1);
    this.chunks = [];
    this.pre = [];
    this.recording = false;
    this.silence = 0;
    this.active = true;
    this.busy = false;
    this.proc.onaudioprocess = (e) => this._process(e.inputBuffer.getChannelData(0), a.sampleRate);
    const mute = a.createGain();
    mute.gain.value = 0;
    this.source.connect(this.proc);
    this.proc.connect(mute).connect(a.destination);
    this.onState("listening");
  }

  _process(data, rate) {
    if (!this.active || this.busy) return;
    let sum = 0;
    for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
    const rms = Math.sqrt(sum / data.length);
    const copy = new Float32Array(data);
    const loud = rms > 0.035;
    if (!this.recording) {
      this.pre.push(copy);
      if (this.pre.length > 4) this.pre.shift();
      if (loud) { this.recording = true; this.chunks = [...this.pre]; this.silence = 0; this.onState("hearing"); }
      return;
    }
    this.chunks.push(copy);
    this.silence = loud ? 0 : this.silence + data.length / rate;
    const length = this.chunks.length * data.length / rate;
    if (this.silence > 0.7 || length > 8) this._playback(rate);
  }

  _playback(rate) {
    this.recording = false;
    this.busy = true;
    const a = audio();
    const total = this.chunks.reduce((n, c) => n + c.length, 0);
    const buf = a.createBuffer(1, total, rate);
    const out = buf.getChannelData(0);
    let off = 0;
    for (const c of this.chunks) { out.set(c, off); off += c.length; }
    this.chunks = [];
    const src = a.createBufferSource();
    src.buffer = buf;
    src.playbackRate.value = 1.65; // выше и быстрее — тот самый «мультяшный» голос
    const an = a.createAnalyser();
    an.fftSize = 512;
    const gain = a.createGain();
    gain.gain.value = 1.6;
    src.connect(gain).connect(an).connect(a.destination);
    const arr = new Uint8Array(an.fftSize);
    let raf;
    const tick = () => {
      an.getByteTimeDomainData(arr);
      let s = 0;
      for (const v of arr) s += ((v - 128) / 128) ** 2;
      this.onLevel(Math.min(1, Math.sqrt(s / arr.length) * 6));
      raf = requestAnimationFrame(tick);
    };
    this.onState("talking");
    tick();
    src.onended = () => {
      cancelAnimationFrame(raf);
      this.onLevel(0);
      setTimeout(() => { this.busy = false; if (this.active) this.onState("listening"); }, 250);
    };
    src.start();
  }

  stop() {
    this.active = false;
    try { this.proc?.disconnect(); this.source?.disconnect(); } catch { /* уже отключено */ }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.onLevel(0);
    this.onState("idle");
  }
}

// ---------- «Скажи»: текст смешным голосом ----------

export function speak(text, { onLevel, onEnd } = {}) {
  const synth = window.speechSynthesis;
  const voices = synth?.getVoices?.() || [];
  const ru = voices.find((v) => v.lang?.toLowerCase().startsWith("ru"));
  let timer;
  const wobble = () => { timer = setInterval(() => onLevel?.(0.3 + Math.random() * 0.7), 110); };
  const done = () => { clearInterval(timer); onLevel?.(0); onEnd?.(); };
  if (synth && ru && soundOn()) {
    const u = new SpeechSynthesisUtterance(text);
    u.voice = ru;
    u.lang = ru.lang;
    u.pitch = 2;
    u.rate = 1.15;
    u.onstart = wobble;
    u.onend = done;
    u.onerror = done;
    synth.cancel();
    synth.speak(u);
    return;
  }
  // запасной вариант: «звериный язык» — короткие писки на каждый слог
  const syll = Math.max(2, Math.min(30, (text.match(/[аеёиоуыэюяaeiou]/gi) || []).length));
  wobble();
  if (soundOn()) {
    for (let i = 0; i < syll; i++) tone(500 + Math.random() * 400, 0.06, { delay: i * 0.11, type: "triangle", vol: 0.08 });
  }
  setTimeout(done, syll * 110 + 150);
}
