// Экран оформления: тема, цвет акцента, звуки.
import { html, useState, store, api, run, haptic, Icon, Header, Switch, storage } from "./lib.js";
import { THEMES, ACCENTS, currentPrefs, savePrefs, resolveTheme } from "./theme.js";
import { soundOn, setSoundOn, sfx } from "./sound.js";

export function SettingsScreen() {
  const [prefs, setPrefs] = useState(currentPrefs());
  const [sound, setSound] = useState(soundOn());
  const update = (patch) => {
    haptic("select");
    const p = savePrefs(patch);
    setPrefs(p);
    if (store.boot) Object.assign(store.boot.user, patch);
    run(() => api("/settings", { method: "POST", body: patch }));
  };
  const autoColors = THEMES.find((t) => t[0] === resolveTheme("auto"))[2];
  return html`<div class="fade-in">
    <${Header} title="Оформление" sub="Тема и цвета приложения" />

    <div class="label" style="margin-bottom:12px">Тема</div>
    <div class="grid2">${THEMES.map(([id, name, colors]) => {
      const [bg, card, text] = colors || autoColors;
      return html`<button class=${"theme-card" + (prefs.theme === id ? " on" : "")} onClick=${() => update({ theme: id })}>
        <div class="theme-preview" style=${{ background: bg, border: `1px solid ${card}` }}>
          <i style=${{ top: "10px", background: text, opacity: 0.85, width: "50%" }}></i>
          <i style=${{ top: "28px", background: card, height: "26px" }}></i>
          <b></b>
          ${id === "auto" && html`<span style=${{ position: "absolute", left: "50%", top: "50%", transform: "translate(-50%,-50%)", fontSize: "22px" }}>✨</span>`}
        </div>
        <div class="h3" style="font-size:14px">${name}</div>
      </button>`;
    })}</div>

    <div class="section">
      <div class="label" style="margin-bottom:12px">Цвет акцента</div>
      <div class="card"><div class="row" style="flex-wrap:wrap;gap:12px;justify-content:space-between">
        ${ACCENTS.map(([id, name, color]) => html`<button title=${name} class=${"accent-dot" + (prefs.accent === id ? " on" : "")}
          style=${{ background: color }} onClick=${() => update({ accent: id })}>${prefs.accent === id && html`<${Icon} name="check" />`}</button>`)}
      </div>
      <div class="small muted" style="margin-top:12px">${ACCENTS.find((a) => a[0] === prefs.accent)?.[1]} — кнопки, отметки, прогресс</div></div>
    </div>

    <div class="section">
      <div class="label" style="margin-bottom:12px">Питомец</div>
      <div class="card">
        <div class="row between"><div><div class="h3">Звуки</div><div class="tiny muted">голос питомца, игры, эффекты</div></div>
          <${Switch} on=${sound} onChange=${(v) => { setSoundOn(v); setSound(v); if (v) sfx("pop"); }} /></div>
      </div>
    </div>

    <div class="section card">
      <div class="label" style="margin-bottom:8px">Пример</div>
      <div class="row" style="gap:8px;flex-wrap:wrap">
        <button class="btn primary">Кнопка</button><span class="chip on">выбрано</span><span class="chip blue">метка</span><span class="chip hot">срочно</span>
      </div>
      <div class="progress" style="margin-top:14px"><i style="width:62%"></i></div>
    </div>
  </div>`;
}

// при загрузке: настройки с сервера важнее локальных (синхронизация между устройствами)
export function syncPrefsFromServer(user) {
  if (!user) return;
  const local = currentPrefs();
  if (user.theme !== local.theme || user.accent !== local.accent) {
    savePrefs({ theme: user.theme || "auto", accent: user.accent || "blue" });
  }
}

export { storage };
