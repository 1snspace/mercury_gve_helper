const API = "http://localhost:8000";
const NAMES = {antipauta: "Антипаюта", tazovsky: "Тазовский", gyda: "Гыда"};
const OWNER_TABS = [["all", "Все"], ["spk", "Бригады СПК"], ["private", "Частники"]];
const TYPE_NAME = {spk: "бригада СПК", private: "частник"};
let acts = [], point = null, owner = "all", selectedId = null, selectedScope = null, openAct = null;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

async function loadActs() {
  try {
    acts = await (await fetch(API + "/api/acts")).json();
    return true;
  } catch (e) {
    $("current").innerHTML = '<span class="err">Сервис не запущен. Запустите его: python run.py</span>';
    return false;
  }
}

function showCurrent() {
  chrome.storage.local.get(["mh_act_id", "mh_act_scope", "mh_act_label"], v => {
    selectedId = v.mh_act_id || null;
    selectedScope = v.mh_act_scope || null;
    $("current").innerHTML = selectedId
      ? `Сейчас выбран: <b>${esc(v.mh_act_label || selectedId)}</b> <button id="reset">Сбросить</button>`
      : '<span class="warn">Акт не выбран</span>';
    const rb = $("reset");
    if (rb) rb.onclick = () => chrome.storage.local.remove(["mh_act_id", "mh_act_scope", "mh_act_label", "mh_point"], showCurrent);
        if (rb) rb.onclick = () => chrome.storage.local.remove(["mh_act_id", "mh_act_scope", "mh_act_label", "mh_point"], showCurrent);
    refreshMarks();
    if (point) render();
  });
}

function choose(a, scope) {
  const label = a.label + (scope.key.startsWith("__total__") || !scope.label ? "" : " · " + scope.label);
  chrome.storage.local.set({mh_act_id: a.id, mh_act_scope: scope.key, mh_act_label: label, mh_point: a.point}, () => {
    showCurrent();
    $("acts-title").innerHTML = '<span class="ok">✔ Выбрано — страница Меркурия обновится сама</span>';
    $("tabs").style.display = "none";
    $("acts").innerHTML = "";
    setTimeout(() => window.close(), 900);
  });
}

function typeMatch(s) {
  return owner === "all" || s.owner_type === owner;
}

function render() {
  $("view-points").style.display = "none";
  $("view-acts").style.display = "";
  const tabs = $("tabs");
  if (point === "tazovsky") {
    tabs.style.display = "";
    tabs.innerHTML = OWNER_TABS.map(([k, t]) => `<button data-o="${k}" class="${k === owner ? "on" : ""}">${t}</button>`).join("");
    tabs.querySelectorAll("button").forEach(b => b.onclick = () => { owner = b.dataset.o; render(); });
  } else tabs.style.display = "none";

  if (openAct) {            // шаг 3: выбор владельца внутри акта
    const a = openAct;
    $("acts-title").textContent = a.label + ": выберите владельца";
    const list = a.scopes.filter(s => s.key.startsWith("__total__") ? owner === "all" : typeMatch(s));
    $("acts").innerHTML = list.length
      ? list.map((s, i) => `<button class="act ${a.id === selectedId && s.key === selectedScope ? "sel" : ""}" data-i="${i}">${esc(s.label)}` +
          `${TYPE_NAME[s.owner_type] ? ` <span class="muted">· ${TYPE_NAME[s.owner_type]}</span>` : ""}</button>`).join("")
      : '<p class="muted">В этом акте нет подходящих владельцев.</p>';
    $("acts").querySelectorAll("button").forEach(b => b.onclick = () => choose(a, list[+b.dataset.i]));
    return;
  }
  $("acts-title").textContent = NAMES[point] + ": выберите акт";
  const list = acts.filter(a => a.point === point && (point !== "tazovsky" || owner === "all" || a.scopes.some(s => s.owner_type === owner)));
  $("acts").innerHTML = list.length
    ? list.map(a => `<button class="act ${a.id === selectedId ? "sel" : ""}" data-id="${a.id}">${esc(a.label)}` +
        `<br><span class="muted">${esc(a.scopes.filter(s => !s.key.startsWith("__total__")).map(s => s.label).join(", "))}</span>` +
        `<br><span class="muted">загружен ${esc(a.uploaded_at)}</span></button>`).join("")
    : '<p class="muted">Актов этого убойника пока нет. Добавьте акт ниже.</p>';
  $("acts").querySelectorAll("button").forEach(b => b.onclick = () => {
    const a = acts.find(x => x.id === +b.dataset.id);
    if (a.scopes.length > 1) { openAct = a; render(); return; }
    choose(a, a.scopes.find(s => s.key === a.default_scope) || a.scopes[0]);
  });
}

document.querySelectorAll("[data-point]").forEach(b => b.onclick = async () => {
  point = b.dataset.point; owner = "all"; openAct = null;
  if (await loadActs()) render();
});
$("back").onclick = () => {
  if (openAct) { openAct = null; render(); return; }
  point = null; $("view-acts").style.display = "none"; $("view-points").style.display = "";
};

$("upload").onclick = async () => {
  const f = $("file").files[0], msg = $("upload-msg");
  if (!f) { msg.innerHTML = '<span class="err">Выберите файл xlsx</span>'; return; }
  const fd = new FormData();
  fd.append("file", f);
  fd.append("act_date", $("udate").value);
  fd.append("point", $("upoint").value);
  msg.innerHTML = '<span class="muted">Загружаю…</span>';
  try {
    const res = await (await fetch(API + "/api/upload_act", {method: "POST", body: fd})).json();
    if (res.error) { msg.innerHTML = `<span class="err">${esc(res.error)}</span>`; return; }
    const notes = (res.notes || []).slice(0, 3).map(n => `<div class="warn">${esc(n)}</div>`).join("");
    msg.innerHTML = `<div class="ok">✔ Добавлен: ${esc(res.label)} (вариантов данных: ${res.owners})</div>${notes}`;
    await loadActs();
    if (point) render();
  } catch (e) { msg.innerHTML = '<span class="err">Сервис недоступен: запустите python run.py</span>'; }
};

const STATE_NAME = {closed: "день закрыт", half: "день закрыт наполовину", open: "день не закрыт"};
let marks = {slaughtered: false, frozen: false};

function paintMarks(state) {
  $("m-slaughtered").classList.toggle("on", marks.slaughtered);
  $("m-frozen").classList.toggle("on", marks.frozen);
  $("m-slaughtered").textContent = (marks.slaughtered ? "✔ " : "") + "Забиты";
  $("m-frozen").textContent = (marks.frozen ? "✔ " : "") + "Заморожены";
  $("marks-day").textContent = "Отметки по выбранному владельцу: " + (STATE_NAME[state] || "");
}

async function refreshMarks() {
  const box = $("marks");
  if (!selectedId) { box.style.display = "none"; return; }
  try {
    const q = new URLSearchParams({actId: selectedId, actScope: selectedScope || ""});
    const r = await (await fetch(API + "/admin/api/mark-act?" + q)).json();
    if (!r.ok) { box.style.display = "none"; return; }
    marks = {slaughtered: !!r.slaughtered, frozen: !!r.frozen};
    paintMarks(r.state);
    box.style.display = "";
  } catch (e) { box.style.display = "none"; }
}

async function toggleMark(field) {
  const msg = $("marks-msg");
  msg.textContent = "";
  try {
    const body = {actId: selectedId, actScope: selectedScope, [field]: !marks[field]};
    const r = await (await fetch(API + "/admin/api/mark-act", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})).json();
    if (!r.ok) { msg.innerHTML = '<span class="err">' + esc(r.error || "Не удалось сохранить") + "</span>"; return; }
    marks = {slaughtered: !!r.slaughtered, frozen: !!r.frozen};
    paintMarks(r.state);
  } catch (e) { msg.innerHTML = '<span class="err">Сервис недоступен</span>'; }
}

$("m-slaughtered").onclick = () => toggleMark("slaughtered");
$("m-frozen").onclick = () => toggleMark("frozen");

(async () => { if (await loadActs()) showCurrent(); })();