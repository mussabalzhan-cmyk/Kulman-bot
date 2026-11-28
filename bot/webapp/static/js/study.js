// Учёба: дедлайны и этапы, расписание, предметы с силлабусом, чек-листы.
import {
  html, useState, useEffect, useMemo, store, api, run, haptic, Icon, Sheet, Check, Segmented, Progress, Empty,
  Spinner, Header, useApi, fmtDate, fmtShort, left, urgency, toLocalInput, fromLocalInput, atDays, nowSec, WEEK,
  plural, useTick,
} from "./lib.js";

// ---------- вкладка ----------

export function StudyTab({ boot }) {
  const [seg, setSeg] = useState(store.studySeg || "deadlines");
  const change = (v) => { store.studySeg = v; setSeg(v); };
  return html`<div class="fade-in">
    <${Header} title="Учёба" sub=${boot.week ? `${boot.week}-я учебная неделя · ${boot.parity}` : "Укажи начало семестра в боте: ⚙️ Настройки"} />
    <${Segmented} value=${seg} onChange=${change}
      options=${[["deadlines", "Сроки"], ["schedule", "Пары"], ["subjects", "Предметы"], ["lists", "Списки"]]} />
    <div style="margin-top:16px">
      ${seg === "deadlines" && html`<${DeadlineList} />`}
      ${seg === "schedule" && html`<${Schedule} />`}
      ${seg === "subjects" && html`<${Subjects} />`}
      ${seg === "lists" && html`<${ChecklistsBody} />`}
    </div>
  </div>`;
}

// ---------- дедлайны ----------

function DeadlineRow({ d }) {
  const u = d.status === "done" ? "ok" : urgency(d.due);
  return html`<div class="card click tight" onClick=${() => store.push(DeadlineScreen, { id: d.id })}>
    <div class="row top">
      <div class="emoji-box">${d.emoji}</div>
      <div class="grow">
        <div class="h3">${d.priority === 3 ? "❗ " : ""}${d.title}</div>
        <div class="tiny muted" style="margin-top:3px">${[d.subject, fmtDate(d.due)].filter(Boolean).join(" · ")}</div>
        ${d.stages_total > 0 && html`<div class="row" style="margin-top:10px"><div class="grow"><${Progress} value=${d.stages_done} total=${d.stages_total} /></div>
          <span class="tiny muted mono">${d.stages_done}/${d.stages_total}</span></div>`}
      </div>
    </div>
    <div style="margin-top:10px"><span class=${"chip " + u}>${d.status === "done" ? "✓ сдано" : left(d.due)}</span></div>
  </div>`;
}

function DeadlineList() {
  const [status, setStatus] = useState("active");
  const [data, reload] = useApi(`/deadlines?status=${status}`, [status]);
  useEffect(() => { store.reloadDeadlines = reload; }, [reload]);
  const items = data?.items || [];
  const now = nowSec();
  const groups = status === "done" ? [["Сданные", items]] : [
    ["Просрочено", items.filter((d) => d.due < now)],
    ["Ближайшие 3 дня", items.filter((d) => d.due >= now && d.due < now + 3 * 86400)],
    ["На этой неделе", items.filter((d) => d.due >= now + 3 * 86400 && d.due < now + 7 * 86400)],
    ["Позже", items.filter((d) => d.due >= now + 7 * 86400)],
  ];
  return html`
    <div class="chips"><button class=${"chip" + (status === "active" ? " on" : "")} onClick=${() => setStatus("active")}>Активные</button>
      <button class=${"chip" + (status === "done" ? " on" : "")} onClick=${() => setStatus("done")}>Сданные</button></div>
    ${!data ? html`<${Spinner} />` : !items.length ? html`<${Empty} big="✦" text=${status === "done" ? "Пока ничего не сдано — всё впереди" : "Нет активных дедлайнов. Нажми «+» или напиши боту: «Макет до 20.12»"} />`
      : groups.filter(([, g]) => g.length).map(([label, g]) => html`
      <div class="section"><div class="section-head"><div class="label">${label}</div><span class="tiny muted">${g.length}</span></div>
        ${g.map((d) => html`<${DeadlineRow} key=${d.id} d=${d} />`)}</div>`)}
    <button class="fab" onClick=${() => store.openSheet(html`<${AddDeadlineSheet} onDone=${reload} />`)}><${Icon} name="plus" /></button>`;
}

export function AddDeadlineSheet({ onDone, subjectId }) {
  const boot = store.boot;
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState("project");
  const [subject, setSubject] = useState(subjectId || "");
  const [due, setDue] = useState(toLocalInput(atDays(7)));
  const [stages, setStages] = useState(true);
  const [busy, setBusy] = useState(false);
  const bigKinds = ["project", "submit", "model", "drawings", "render", "sro", "review"];
  const save = async () => {
    if (!title.trim()) { store.toast("Напиши название", "err"); return; }
    setBusy(true);
    const r = await run(() => api("/deadlines", { method: "POST", body: {
      title, kind, subject_id: subject ? Number(subject) : null, due: fromLocalInput(due), stages: stages && bigKinds.includes(kind) } }));
    setBusy(false);
    if (r) { haptic("success"); store.closeSheet(); store.toast("Дедлайн добавлен"); onDone?.(); store.refresh(); }
  };
  return html`<${Sheet} title="Новый дедлайн">
    <label class="field"><span>Что сдаём</span><input value=${title} onInput=${(e) => setTitle(e.target.value)} placeholder="Например: эскиз фасада" autofocus /></label>
    <div class="field"><span>Тип работы</span><div class="chips scroll">${boot.kinds.map((k) => html`
      <button class=${"chip" + (k.code === kind ? " on" : "")} onClick=${() => setKind(k.code)}>${k.emoji} ${k.name}</button>`)}</div></div>
    ${boot.subjects.length > 0 && html`<label class="field"><span>Предмет</span>
      <select value=${subject} onChange=${(e) => setSubject(e.target.value)}><option value="">Без предмета</option>
        ${boot.subjects.map((s) => html`<option value=${s.id}>${s.name}</option>`)}</select></label>`}
    <label class="field"><span>Срок</span><input type="datetime-local" value=${due} onInput=${(e) => setDue(e.target.value)} /></label>
    <div class="chips" style="margin:-4px 0 16px">
      ${[["Завтра 9:00", atDays(1, 9, 0)], ["Через 3 дня", atDays(3)], ["Неделя", atDays(7)], ["2 недели", atDays(14)]].map(([l, ts]) => html`
        <button class="chip" onClick=${() => setDue(toLocalInput(ts))}>${l}</button>`)}
    </div>
    ${bigKinds.includes(kind) && html`<div class="row between card tight" style="margin-bottom:16px">
      <div><div class="h3">Разбить на этапы</div><div class="tiny muted">концепция → чертежи → макет → подача, со своими сроками</div></div>
      <button class=${"switch" + (stages ? " on" : "")} onClick=${() => setStages(!stages)}></button></div>`}
    <button class="btn primary block" disabled=${busy} onClick=${save}>Сохранить</button>
  </${Sheet}>`;
}

export function DeadlineScreen({ id }) {
  useTick(30000);
  const [data, reload] = useApi(`/deadlines/${id}`, [id]);
  const [newStage, setNewStage] = useState("");
  if (!data) return html`<${Spinner} />`;
  const d = data.item;
  const patch = async (body, msg) => { const r = await run(() => api(`/deadlines/${id}`, { method: "PATCH", body }), msg); if (r) reload(); return r; };
  const toggleStage = async (s) => {
    const r = await run(() => api(`/stages/${s.id}`, { method: "PATCH", body: { done: !s.done } }));
    if (r) { reload(); const all = r.item.stages.every((x) => x.done); if (all && r.item.status !== "done") store.toast("🎉 Все этапы готовы! Можно отмечать сдачу"); }
  };
  const addStage = async () => {
    if (!newStage.trim()) return;
    const r = await run(() => api(`/deadlines/${id}/stages`, { method: "POST", body: { title: newStage } }));
    if (r) { setNewStage(""); reload(); }
  };
  const s = d.due - nowSec();
  const days = Math.floor(Math.abs(s) / 86400), hours = Math.floor((Math.abs(s) % 86400) / 3600);
  return html`<div class="fade-in">
    <div style="padding:22px 0 0" class="row between">
      <span class=${"chip " + (d.status === "done" ? "ok" : urgency(d.due))}>${d.status === "done" ? "✓ сдано" : left(d.due)}</span>
      <span class="chip">${d.emoji} ${d.kind_name}</span>
    </div>
    <div class="hero" style="min-height:0;padding-bottom:0">
      <div class="hero-glow" style="height:260px"></div>
      <div class="label accent">${d.status === "done" ? "Работа сдана" : s < 0 ? "Просрочено на" : "Осталось"}</div>
      ${d.status !== "done" && html`<div class="count-row" style="margin-top:8px">
        <div class="count-num mono" style="font-size:84px">${days}</div><div class="count-unit">${plural(days, "день", "дня", "дней")}</div>
        <div class="count-num mono" style="font-size:84px;margin-left:8px">${String(hours).padStart(2, "0")}</div><div class="count-unit">ч</div></div>`}
      <h1 class="h1" style="margin-top:22px">${d.title}</h1>
      <div class="muted" style="margin-top:8px">${[d.subject, fmtDate(d.due)].filter(Boolean).join(" · ")}</div>
    </div>

    <div class="grid2" style="margin-top:20px">
      ${d.status === "done"
        ? html`<button class="btn" onClick=${() => patch({ status: "todo" }, "Вернул в работу")}>↩ Вернуть</button>`
        : html`<button class="btn primary" onClick=${async () => { const r = await patch({ status: "done" }); if (r) { haptic("success"); store.toast("✅ Сдано! Ты молодец"); } }}><${Icon} name="check" /> Сдано</button>`}
      <button class="btn" onClick=${() => store.openSheet(html`<${RescheduleSheet} d=${d} onDone=${reload} />`)}><${Icon} name="calendar" /> Перенести</button>
    </div>

    <div class="section">
      <div class="section-head"><div class="label">Этапы</div>
        ${d.stages_total > 0 && html`<span class="small" style="font-weight:700">${d.stages_done} из ${d.stages_total}</span>`}</div>
      <div class="card">
        ${d.stages_total > 0 && html`<div style="margin-bottom:6px"><${Progress} value=${d.stages_done} total=${d.stages_total} /></div>`}
        ${d.stages.map((st) => html`<${Check} key=${st.id} on=${st.done} text=${st.title}
          sub=${st.due ? (st.done ? fmtShort(st.due) : `до ${fmtDate(st.due)}${!st.done && st.due < nowSec() ? " · пора!" : ""}`) : ""}
          onToggle=${() => toggleStage(st)}
          extra=${html`<button class="faint" style="padding:4px" onClick=${async (e) => { e.stopPropagation(); const r = await run(() => api(`/stages/${st.id}`, { method: "DELETE" })); if (r) reload(); }}><${Icon} name="x" size="16" /></button>`} />`)}
        ${!d.stages_total && html`<div class="muted small" style="margin-bottom:12px">Большая работа пугает меньше, когда разбита на шаги.</div>
          <button class="btn block" style="margin-bottom:12px" onClick=${async () => { const r = await run(() => api(`/deadlines/${id}/template`, { method: "POST" })); if (r) reload(); }}>
            <${Icon} name="sparkles" /> Этапы по шаблону</button>`}
        <div class="pill-input" style="margin-top:8px"><input value=${newStage} placeholder="Свой этап…" onInput=${(e) => setNewStage(e.target.value)} onKeyDown=${(e) => e.key === "Enter" && addStage()} />
          <button class="btn" onClick=${addStage}><${Icon} name="plus" /></button></div>
      </div>
    </div>

    <div class="section">
      <div class="label" style="margin-bottom:12px">Детали</div>
      <div class="card">
        <div class="col" style="padding-bottom:12px;border-bottom:1px solid var(--line)"><span class="muted small">Приоритет</span>
          <div class="chips">${[[1, "низкий"], [2, "обычный"], [3, "высокий"]].map(([p, l]) => html`
            <button class=${"chip" + (d.priority === p ? " on" : "")} onClick=${() => patch({ priority: p })}>${l}</button>`)}</div></div>
        <div style="padding-top:12px">
          <div class="muted small" style="margin-bottom:8px">Заметка: формат листа, масштаб, требования</div>
          <${NoteEditor} value=${d.notes || ""} onSave=${(notes) => patch({ notes }, "Сохранено")} />
        </div>
      </div>
    </div>

    <button class="btn danger block ghost" style="margin-top:20px" onClick=${async () => {
      if (!(await confirmTg("Удалить дедлайн вместе с этапами?"))) return;
      const r = await run(() => api(`/deadlines/${id}`, { method: "DELETE" }), "Удалено");
      if (r) store.pop(); }}><${Icon} name="trash" /> Удалить</button>
  </div>`;
}

function NoteEditor({ value, onSave }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return html`<textarea value=${v} onInput=${(e) => setV(e.target.value)} onBlur=${() => v !== value && onSave(v)} placeholder="Например: А1, 1:100, сдать в папке" />`;
}

export function confirmTg(text) {
  return new Promise((resolve) => {
    if (window.Telegram?.WebApp?.showConfirm && window.Telegram.WebApp.initData) window.Telegram.WebApp.showConfirm(text, resolve);
    else resolve(window.confirm(text));
  });
}

function RescheduleSheet({ d, onDone }) {
  const [due, setDue] = useState(toLocalInput(Math.max(d.due, nowSec() + 3600)));
  const save = async (ts) => {
    const r = await run(() => api(`/deadlines/${d.id}`, { method: "PATCH", body: { due: ts } }), "Срок перенесён");
    if (r) { store.closeSheet(); onDone(); }
  };
  const base = Math.max(d.due, nowSec());
  return html`<${Sheet} title="Новый срок">
    <div class="chips" style="margin-bottom:14px">${[["+1 день", 1], ["+3 дня", 3], ["+неделя", 7]].map(([l, n]) => html`
      <button class="chip" onClick=${() => save(base + n * 86400)}>${l}</button>`)}</div>
    <label class="field"><span>Или выбери дату</span><input type="datetime-local" value=${due} onInput=${(e) => setDue(e.target.value)} /></label>
    <button class="btn primary block" onClick=${() => save(fromLocalInput(due))}>Перенести</button>
    <div class="tiny muted center" style="margin-top:12px">Переносить — нормально. Главное — двигаться дальше.</div>
  </${Sheet}>`;
}

// ---------- расписание ----------

function Schedule() {
  const [data] = useApi("/schedule");
  const [day, setDay] = useState(null);
  if (!data) return html`<${Spinner} />`;
  const wd = day ?? Math.min(data.today_wd, 6);
  const list = data.classes.filter((c) => c.weekday === wd && (!c.parity || !data.parity_now || c.parity === data.parity_now));
  const other = data.classes.filter((c) => c.weekday === wd && c.parity && data.parity_now && c.parity !== data.parity_now);
  return html`
    <div class="chips scroll">${WEEK.map((w, i) => html`<button class=${"chip" + (i === wd ? " on" : "")} onClick=${() => setDay(i)}>
      ${w}${i === data.today_wd ? " •" : ""}</button>`)}</div>
    <div class="section">
      ${!data.classes.length ? html`<${Empty} big="🕑" text="Расписания пока нет. Добавь пары в боте: кнопка «🕑 Расписание»." />`
        : !list.length ? html`<${Empty} text="В этот день пар нет 🌿" />`
        : html`<div class="card">${list.map((c) => html`<div class="list-item" style="cursor:default">
            <div style="width:64px" class="mono"><div class="h3">${c.start}</div><div class="tiny muted">${c.end || ""}</div></div>
            <div class="grow"><div class="h3">${c.subject || "Пара"}</div><div class="tiny muted">${c.room ? "ауд. " + c.room : ""}
              ${c.parity ? (c.parity === 1 ? " · числитель" : " · знаменатель") : ""}</div></div></div>`)}</div>`}
      ${other.length > 0 && html`<div class="tiny muted" style="margin-top:12px">Не на этой неделе: ${other.map((c) => `${c.start} ${c.subject}`).join(", ")}</div>`}
    </div>`;
}

// ---------- предметы ----------

function Subjects() {
  const [data] = useApi("/subjects");
  if (!data) return html`<${Spinner} />`;
  if (!data.items.length) return html`<${Empty} big="📚" text="Предметов пока нет. Добавь их в боте: «📚 Предметы» → «Типовые»." />`;
  return html`
    <div class="card row between">
      <div><div class="label">GPA за семестр</div><div class="tiny muted" style="margin-top:4px">итог = ${100 - data.exam_weight}% РД + ${data.exam_weight}% экзамен</div></div>
      <div class="big-num">${data.gpa ?? "—"}</div>
    </div>
    <div class="section">${data.items.map((s) => html`
      <div class="card click tight" onClick=${() => store.push(SubjectScreen, { id: s.id })}>
        <div class="row between">
          <div class="grow"><div class="h3">${s.name}</div>
            <div class="tiny muted" style="margin-top:3px">${s.credits} кр.${s.teacher ? " · " + s.teacher : ""}${s.active ? ` · дедлайнов: ${s.active}` : ""}</div></div>
          ${s.letter ? html`<div class="center"><div class="h2">${s.letter}</div><div class="tiny muted">${s.final}</div></div>`
            : s.admission != null ? html`<span class="chip blue">РД ${s.admission}</span>` : ""}
        </div>
        ${s.has_syllabus && html`<div style="margin-top:8px"><span class="chip">📄 силлабус</span></div>`}
      </div>`)}</div>`;
}

function SubjectScreen({ id }) {
  const [data, reload] = useApi(`/subjects/${id}`, [id]);
  const [q, setQ] = useState("");
  const [showText, setShowText] = useState(false);
  if (!data) return html`<${Spinner} />`;
  const s = data.item;
  const save = async (field, value) => {
    const r = await run(() => api(`/subjects/${id}`, { method: "PATCH", body: { [field]: value } }));
    if (r) reload();
  };
  const lines = (s.syllabus_text || "").split("\n").filter((l) => l.trim());
  const found = q.trim().length >= 2 ? lines.filter((l) => l.toLowerCase().includes(q.toLowerCase())).slice(0, 40) : [];
  const mark = (line) => {
    const i = line.toLowerCase().indexOf(q.toLowerCase());
    return i < 0 ? line : html`${line.slice(0, i)}<mark>${line.slice(i, i + q.length)}</mark>${line.slice(i + q.length)}`;
  };
  return html`<div class="fade-in">
    <${Header} title=${s.name} sub=${`${s.credits} кредитов${s.teacher ? " · " + s.teacher : ""}`} />

    <div class="label" style="margin-bottom:12px">Баллы</div>
    <div class="card">
      <div class="grid3">${[["rk1", "РК1"], ["rk2", "РК2"], ["exam", "Экзамен"]].map(([k, l]) => html`
        <label class="field" style="margin:0"><span>${l}</span>
          <input type="number" inputmode="decimal" min="0" max="100" value=${s[k] ?? ""} placeholder="—"
            onChange=${(e) => save(k, e.target.value === "" ? null : Number(e.target.value))} /></label>`)}</div>
      ${s.admission != null && html`<div class="kv" style="margin-top:12px"><span class="muted">Рейтинг допуска</span>
        <b class=${s.admission >= 50 ? "" : "strike"}>${s.admission} ${s.admission >= 50 ? "✓" : "— нет допуска"}</b></div>`}
      ${s.letter && html`<div class="kv"><span class="muted">Итог</span><b>${s.final} · ${s.letter} · GPA ${s.gpa?.toFixed(2)}</b></div>`}
      ${s.needed.length > 0 && html`<div style="margin-top:12px"><div class="label" style="margin-bottom:6px">Нужно на экзамене</div>
        ${s.needed.filter((n, i, arr) => i === 0 || arr[i - 1].need !== 50).map((n) => html`<div class="kv"><span>${n.letter} <span class="muted">(${n.min}+)</span></span>
          <b>${n.need == null ? "недостижимо" : "≥ " + n.need}</b></div>`)}</div>`}
    </div>

    <div class="section">
      <div class="section-head"><div class="label">Силлабус</div>
        ${s.has_syllabus && html`<button class="chip" onClick=${() => run(() => api(`/subjects/${id}/send-syllabus`, { method: "POST" }), "Файл отправлен в чат с ботом")}>📄 Файл в чат</button>`}</div>
      ${!s.has_syllabus_text ? html`<div class="card"><div class="muted small">Пришли файл силлабуса (PDF или DOCX) боту в чат и выбери этот предмет — здесь появятся контрольные точки, критерии и поиск по тексту.</div></div>` : html`
        ${s.checkpoints.length > 0 && html`<div class="card"><div class="h3" style="margin-bottom:6px">Контрольные точки</div>
          ${s.checkpoints.map((c) => html`<div class="kv"><span>${c.emoji} ${c.title}</span><span class="muted small">${c.due ? fmtShort(c.due) : ""}${c.week ? ` · ${c.week} нед.` : ""}</span></div>`)}</div>`}
        ${s.criteria.length > 0 && html`<div class="card"><div class="h3" style="margin-bottom:6px">Оценивание и требования</div>
          ${s.criteria.map((c) => html`<div class="small" style="padding:7px 0;border-bottom:1px solid var(--line)">${c}</div>`)}</div>`}
        <div class="card">
          <div class="pill-input"><input value=${q} onInput=${(e) => setQ(e.target.value)} placeholder="Поиск: макет, критерии, РК…" /></div>
          ${found.map((l) => html`<div class="small" style="padding:8px 0;border-bottom:1px solid var(--line)">${mark(l)}</div>`)}
          ${q.trim().length >= 2 && !found.length && html`<div class="muted small" style="margin-top:10px">Ничего не нашлось</div>`}
          <button class="btn ghost block" style="margin-top:8px" onClick=${() => setShowText(!showText)}>${showText ? "Скрыть текст" : "Показать весь текст"}</button>
          ${showText && html`<div class="small" style="white-space:pre-wrap;max-height:60vh;overflow:auto">${s.syllabus_text}</div>`}
        </div>`}
    </div>

    <div class="section">
      <div class="section-head"><div class="label">Дедлайны</div>
        <button class="chip" onClick=${() => store.openSheet(html`<${AddDeadlineSheet} subjectId=${id} onDone=${reload} />`)}>+ Добавить</button></div>
      ${s.deadlines.length ? s.deadlines.map((d) => html`<${DeadlineRow} key=${d.id} d=${d} />`) : html`<div class="muted small">Активных дедлайнов нет</div>`}
    </div>
  </div>`;
}

// ---------- чек-листы ----------

export function ChecklistsScreen() {
  return html`<div class="fade-in"><${Header} title="Чек-листы" sub="Чтобы ничего не забыть на просмотр и пары" /><${ChecklistsBody} /></div>`;
}

function ChecklistsBody() {
  const [data, reload] = useApi("/checklists");
  if (!data) return html`<${Spinner} />`;
  return html`
    ${!data.items.length && html`<${Empty} big="🎒" text="Создай список вещей — например, к просмотру или на живопись." />`}
    ${data.items.map((c) => {
      const done = c.items.filter((i) => i.checked).length;
      return html`<div class="card click" onClick=${() => store.push(ChecklistScreen, { id: c.id })}>
        <div class="row"><div class="emoji-box">${c.icon || "🗒"}</div>
          <div class="grow"><div class="h3">${c.title}</div><div class="tiny muted">${done} из ${c.items.length}</div></div>
          ${done === c.items.length && c.items.length > 0 ? html`<span class="chip ok">готово</span>` : html`<${Icon} name="chevron" size="18" />`}</div>
        <div style="margin-top:12px"><${Progress} value=${done} total=${c.items.length} ok=${done === c.items.length} /></div>
      </div>`;
    })}
    <button class="btn primary block" style="margin-top:14px" onClick=${() => store.openSheet(html`<${NewChecklistSheet} templates=${data.templates} onDone=${reload} />`)}>
      <${Icon} name="plus" /> Новый список</button>`;
}

function NewChecklistSheet({ templates, onDone }) {
  const [title, setTitle] = useState("");
  const create = async (body) => {
    const r = await run(() => api("/checklists", { method: "POST", body }));
    if (r) { store.closeSheet(); onDone(); store.push(ChecklistScreen, { id: r.item.id }); }
  };
  return html`<${Sheet} title="Новый чек-лист">
    <div class="label" style="margin-bottom:10px">Готовые шаблоны</div>
    <div class="grid2">${templates.map((t) => html`<button class="tile" style="min-height:0" onClick=${() => create({ template: t.key })}>
      <div style="font-size:24px">${t.icon}</div><div class="tile-title">${t.title}</div></button>`)}</div>
    <div class="label" style="margin:18px 0 10px">Или свой</div>
    <div class="pill-input"><input value=${title} onInput=${(e) => setTitle(e.target.value)} placeholder="Например: История архитектуры — экзамен" />
      <button class="btn primary" onClick=${() => title.trim() && create({ title })}>OK</button></div>
  </${Sheet}>`;
}

function ChecklistScreen({ id }) {
  const [data, setData] = useState(null);
  const [text, setText] = useState("");
  const load = async () => { const r = await run(() => api("/checklists")); if (r) setData(r.items.find((c) => c.id === id) || null); };
  useEffect(() => { load(); }, [id]);
  if (!data) return html`<${Spinner} />`;
  const act = async (path, opts) => { const r = await run(() => api(path, opts)); if (r?.item) setData(r.item); return r; };
  const done = data.items.filter((i) => i.checked).length;
  return html`<div class="fade-in">
    <${Header} title=${`${data.icon || ""} ${data.title}`} sub=${`${done} из ${data.items.length} собрано`} />
    <${Progress} value=${done} total=${data.items.length} ok=${done === data.items.length} />
    <div class="card" style="margin-top:16px">
      ${data.items.map((i) => html`<${Check} key=${i.id} on=${i.checked} text=${i.text}
        onToggle=${() => act(`/checklist-items/${i.id}`, { method: "PATCH", body: { checked: !i.checked } })}
        extra=${html`<button class="faint" style="padding:4px" onClick=${(e) => { e.stopPropagation(); act(`/checklist-items/${i.id}`, { method: "DELETE" }); }}><${Icon} name="x" size="16" /></button>`} />`)}
      <div class="pill-input" style="margin-top:10px"><input value=${text} placeholder="Добавить пункт…" onInput=${(e) => setText(e.target.value)}
        onKeyDown=${async (e) => { if (e.key === "Enter" && text.trim()) { await act(`/checklists/${id}/add`, { method: "POST", body: { text } }); setText(""); } }} />
        <button class="btn" onClick=${async () => { if (text.trim()) { await act(`/checklists/${id}/add`, { method: "POST", body: { text } }); setText(""); } }}><${Icon} name="plus" /></button></div>
    </div>
    ${done === data.items.length && data.items.length > 0 && html`<div class="notice" style="margin-top:14px">🎒 Всё собрано. Удачи на просмотре!</div>`}
    <div class="grid2" style="margin-top:16px">
      <button class="btn" onClick=${() => act(`/checklists/${id}/reset`, { method: "POST" })}><${Icon} name="refresh" /> Сбросить</button>
      <button class="btn danger" onClick=${async () => { if (await confirmTg("Удалить список?")) { const r = await act(`/checklists/${id}/delete`, { method: "POST" }); if (r) store.pop(); } }}><${Icon} name="trash" /> Удалить</button>
    </div>
  </div>`;
}
