// ===== Меркурий-помощник: общие функции =====
const q = s => document.querySelector(s);
const num = s => { const v = parseFloat(String(s || "").replace(/\s/g, "").replace(",", ".")); return isNaN(v) ? null : v; };
const selText = s => { const e = q(s); return e && e.selectedIndex >= 0 ? e.options[e.selectedIndex].text.trim() : null; };
const fire = (el, types) => (types || ["input", "change"]).forEach(t => el.dispatchEvent(new Event(t, {bubbles: true})));
const setVal = (el, v) => { el.value = v; fire(el); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const low = t => String(t || "").toLowerCase().replace(/ё/g, "е");
const ask = (type, payload) => new Promise(r => {
  try {
    chrome.runtime.sendMessage(Object.assign({type}, payload), res => {
      r(res || {error: "Нет ответа от расширения. Перезагрузите страницу (Cmd+R)."});
    });
  } catch (e) {
    r({error: "Расширение обновилось. Перезагрузите страницу (Cmd+R) и повторите."});
  }
});
async function waitFor(fn, ms) {
  const end = Date.now() + (ms || 4000);
  while (Date.now() < end) { const v = fn(); if (v) return v; await sleep(60); }
  return null;
}
function runInPage(code) {
  const s = document.createElement("script");
  s.textContent = code;
  (document.head || document.documentElement).appendChild(s);
  s.remove();
}

// Выбранный в окне расширения акт и владелец (значок расширения вверху браузера)
const MH = {actId: null, actScope: null, actLabel: "", point: null};
function loadMhState(cb) {
  chrome.storage.local.get(["mh_act_id", "mh_act_scope", "mh_act_label", "mh_point"], v => {
    MH.actId = v.mh_act_id || null; MH.actScope = v.mh_act_scope || null; MH.actLabel = v.mh_act_label || "";
    MH.point = v.mh_point || null;
    if (cb) cb();
  });
}
function watchMhState(cb) {
  chrome.storage.onChanged.addListener((ch, area) => {
    if (area === "local" && (ch.mh_act_id || ch.mh_act_scope || ch.mh_act_label)) loadMhState(cb);
  });
}
const actLabelHtml = () => MH.actId
  ? `Акт: <b>${MH.actLabel}</b> <span class="muted">(сменить — значок расширения)</span>`
  : '<span class="warn">Акт не выбран. Нажмите значок расширения вверху браузера, выберите убойник и акт.</span>';

// Панель в Shadow DOM: стили сайта Меркурия на неё не влияют
function mhPanel(title, width, html) {
  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;top:60px;right:10px;z-index:2147483647;";
  const root = host.attachShadow({mode: "open"});
  root.innerHTML = `<style>
    .box{width:${width}px;max-height:78vh;overflow:auto;background:#fff;border:2px solid #7a2a1d;border-radius:6px;font:13px Arial,sans-serif;color:#222;box-shadow:0 2px 8px #0005}
    .head{background:#7a2a1d;color:#fff;padding:6px 8px;cursor:pointer}
    .row{padding:6px 8px 0}
    button{font:13px Arial,sans-serif;padding:2px 8px;margin:2px 2px 2px 0;cursor:pointer}
    select{font:13px Arial,sans-serif;max-width:230px}
    .ok{color:#1a7f37}.error{color:#c62828}.warn{color:#b26a00}.info{color:#555}.muted{color:#888;font-size:12px}
    .line{margin:3px 0}
  </style><div class="box"><div class="head" id="head">${title} ▾</div><div id="content">${html}</div></div>`;
  document.body.appendChild(host);
  const content = root.getElementById("content");
  root.getElementById("head").onclick = () => content.style.display = content.style.display === "none" ? "" : "none";
  return root;
}
const ICONS = {ok: "✔", error: "✖", warn: "⚠", info: "ℹ"};
const issuesHtml = list => (list || []).map(i => `<div class="line ${i.level}">${ICONS[i.level]} ${i.message}</div>`).join("");

// ===== Страница карточки продукции =====
(function () {
    const form = document.querySelector('form[name="contractAddForm"]');
  if (!form || !form.querySelector('[name="inputWeight"]') || !document.querySelector("#productNameList")) return;

  const root = mhPanel("Меркурий-помощник", 380, `
    <div class="row" id="actlabel"></div>
    <div class="row">Категория туш: <select id="cat"><option value="">—</option><option value="free">свободная реализация</option>
      <option value="finnoz">финноз</option><option value="provarka">проварка</option><option value="util">утиль</option></select>
      <button id="check">Проверить</button></div>
    <div class="row"><button id="fill">Заполнить по акту</button> <button id="fillpack">Упаковка и маркировка</button></div>
    <div class="row" id="info"></div><div class="row" id="body"></div>`);
  const $ = id => root.getElementById(id);
  const catSel = $("cat"), info = $("info"), body = $("body");

  function readDate(rowId) {
    const row = document.getElementById(rowId);
    if (!row) return null;
    const blk = row.querySelector(".start-date-block");
    if (blk) {
      const d = blk.querySelector('input[name="day"]').value;
      const m = blk.querySelector('select[name="month"]').value;
      const y = blk.querySelector('input[name="year"]').value;
      if (d && m !== "-1" && y) return {day: +d, month: +m + 1, year: +y};
    }
    try {
      const h = row.querySelector('input[type="hidden"]');
      const s = JSON.parse(decodeURIComponent(h.value)).startDate;
      return {day: s.day, month: s.month + 1, year: s.year};
    } catch (e) { return null; }
  }
  function setDateRow(rowId, d) {
    const row = document.getElementById(rowId);
    const blk = row && row.querySelector(".start-date-block");
    if (!blk || !d) return false;
    const rad = row.querySelector('input[type="radio"]');
    if (rad && !rad.checked) rad.click();
    setVal(blk.querySelector('input[name="day"]'), String(d.day));
    const m = blk.querySelector('select[name="month"]');
    m.value = String(d.month - 1); fire(m);
    setVal(blk.querySelector('input[name="year"]'), String(d.year));
    return true;
  }
  function readPackings() {
    try {
      const arr = JSON.parse(decodeURIComponent(q("#packingEecListJson").value));
      return arr.map(p => ({name: p.name, quantity: p.quantity,
        marking: (p.markingList || []).map(m => ({view: m.view}))}));
    } catch (e) { return []; }
  }
  function enterprise() {
    for (const td of document.querySelectorAll("td.label")) {
      if (td.textContent.includes("Название предприятия")) return td.nextElementSibling.textContent.trim();
    }
    const l = q("#loggedas"); return l ? l.textContent : "";
  }
  function syncCategory() {
    const t = low((q('[name="notice"]') || {}).value);
    const c = /утилиз|утиль/.test(t) ? "util" : /финноз/.test(t) ? "finnoz" : /проварк/.test(t) ? "provarka" : /свобод/.test(t) ? "free" : "";
    if (c) catSel.value = c;
  }
  function readCard() {
    syncCategory();
    const radio = n => { const e = q(`input[name="${n}"]:checked`); return e ? e.value : null; };
    const perishable = radio("perishable");
    return {
      enterprise: enterprise(),
      productName: selText("#productNameList") || (q("#productName") || {}).value || "",
      subProduct: selText("#subProduct") || "",
      volume: num((q('[name="inputWeight"]') || {}).value),
      unit: selText("#unit"),
      perishable: perishable === null ? null : perishable === "true",
      madeDate: readDate("PRODUCTION_DATE"),
      untilDate: readDate("BEST_BEFORE_DATE"),
      actId: MH.actId,
      actScope: MH.actScope,
      point: MH.point,
      category: catSel.value || null,
      packings: readPackings(),
      purpose: selText("#intended-use"),
      vse: radio("vetExpertise") ? +radio("vetExpertise") : null,
      notice: (q('[name="notice"]') || {}).value || ""
    };
  }

  function applyFill(f) {
    const done = [];
    const w = q('[name="inputWeight"]');
    if (f.volume && w) { setVal(w, f.volume); done.push("объём " + f.volume); }
    const u = q("#unit");
    if (f.unit && u) {
      const o = [...u.options].find(o => o.text.trim().toLowerCase().startsWith(f.unit));
      if (o) { u.value = o.value; fire(u); done.push("единица " + f.unit); }
    }
    if (f.perishable !== null && f.perishable !== undefined) {
      const r = q(`input[name="perishable"][value="${f.perishable}"]`);
      if (r) { if (!r.checked) r.click(); done.push(f.perishable ? "скоропортящаяся" : "нескоропортящаяся"); }
    }
    if (setDateRow("PRODUCTION_DATE", f.made)) done.push(`дата выработки ${f.made.day}.${f.made.month}.${f.made.year}`);
    if (f.until && setDateRow("BEST_BEFORE_DATE", f.until)) done.push(`срок годности ${f.until.day}.${f.until.month}.${f.until.year}`);
    if (f.vse) {
      const r = q(`input[name="vetExpertise"][value="${f.vse}"]`);
      if (r) { r.click(); done.push("ВСЭ " + f.vse); }
    }
    const n = q('[name="notice"]');
    if (f.notice && n && !n.value.trim()) { setVal(n, f.notice); done.push("примечание"); }
    return done;
  }

  const PURPOSE = {
    people: t => /^для переработки/.test(t) && /людям/.test(t) && !/обеззараж/.test(t),
    food: t => /^в пищу/.test(t) && !/переработк/.test(t),
    deactivate: t => /обеззараживанием/.test(t) && /людям/.test(t),
    animals: t => /^для переработки/.test(t) && /животным/.test(t),
    feed: t => /^в корм животным/.test(t),
    util: t => /утилизации/.test(t),
    technical: t => /технических целей/.test(t)
  };
  const PACK = {
    ne: {pred: t => /\(ne\)/.test(t), key: "неупак"},
    sack: {pred: t => /мешок/.test(t) && /полимерной/.test(t) && /5\s*[нh]/.test(t), key: "мешок"},
    vp: {pred: t => /\(vp\)/.test(t) || /вакуум/.test(t), key: "вакуум"}
  };
  const say = (html, cls) => info.insertAdjacentHTML("beforeend", `<div class="line ${cls || "ok"}">${html}</div>`);

  async function setPlainSelect(el, pred) {
    const o = await waitFor(() => [...el.options].find(o => pred(low(o.text.trim()))), 3000);
    if (!o) return null;
    el.value = o.value; fire(el);
    return o.text.trim();
  }
  async function pickSelect2(el, pred, key) {
    const o = [...el.options].find(o => pred(low(o.text.trim())));
    if (o) { el.value = o.value; fire(el); return o.text.trim(); }
    const selection = el.nextElementSibling && el.nextElementSibling.querySelector(".select2-selection");
    if (!selection) return null;
    selection.dispatchEvent(new MouseEvent("mousedown", {bubbles: true, button: 0}));
    const input = await waitFor(() => document.querySelector(".select2-container--open .select2-search__field, .select2-dropdown .select2-search__field"), 2500);
    if (input) { input.value = key; fire(input, ["input"]); input.dispatchEvent(new KeyboardEvent("keyup", {bubbles: true})); }
    const li = await waitFor(() => [...document.querySelectorAll(".select2-results__option")].find(li => pred(low(li.textContent.trim()))), 6000);
    if (!li) return null;
    const text = li.textContent.trim();
    li.dispatchEvent(new MouseEvent("mouseup", {bubbles: true, button: 0}));
    li.dispatchEvent(new MouseEvent("click", {bubbles: true, button: 0}));
    await sleep(120);
    return text;
  }
  async function doPurpose(key) {
    const el = q("#intended-use");
    if (!key || !el) return;
    const text = await setPlainSelect(el, PURPOSE[key]);
    if (text) say("Предназначение: " + text);
    else say("Предназначение: нужный пункт не найден в списке, выберите вручную", "warn");
  }

  // Добавляет блок маркировки в окне упаковки (ссылка «Добавить» — javascript:addMarking())
  async function ensureMarkingRow(dlg) {
    if (q("#markingList li")) return true;
    const link = [...dlg.querySelectorAll("a")].find(a => (a.getAttribute("href") || "").includes("addMarking"));
    if (link) link.click();
    if (await waitFor(() => q("#markingList li"), 1500)) return true;
    return !!(await waitFor(() => q("#markingList li"), 2000));
  }

  async function doPacking(p) {
    if (!p) { say("Упаковка для этой продукции не нужна", "info"); return; }
    const view = q("#packingComponentView");
    const items = view ? view.querySelectorAll("li[id^='pack_']") : [];
    if (items.length > 1) { say("В карточке несколько упаковок — удалите лишние вручную, затем повторите", "warn"); return; }
    if (items.length === 1) { const ed = items[0].querySelector("a.icon-link.edit"); if (ed) ed.click(); }
    else { const add = [...document.querySelectorAll("a")].find(a => (a.getAttribute("href") || "").includes("openAddBlock")); if (add) add.click(); }
    const dlg = await waitFor(() => { const d = q("#packingBlock"); return d && d.offsetParent ? d : null; }, 5000);
    if (!dlg) { say("Окно упаковки не открылось", "error"); return; }
    await sleep(150);
    const lvl = await setPlainSelect(q("#levelList"), t => t.startsWith(low(p.level)));
    const spec = PACK[p.type];
    const pk = await pickSelect2(q("#packingList"), spec.pred, spec.key);
    if (!pk) { say("Тип упаковки не найден в списке — выберите вручную. Окно оставлено открытым.", "error"); return; }
    if (p.count) { const qn = q("#packingQuantity"); qn.value = String(p.count); fire(qn); }
    if (p.marking) {
      if (!(await ensureMarkingRow(dlg))) {
        say("Не удалось добавить маркировку автоматически: нажмите «Добавить» рядом с «Сведения о маркировке», введите текст «" + p.marking + "» и сохраните окно. Остальное уже заполнено.", "error");
        return;
      }
      const mi = await waitFor(() => q('#markingList input[id^="markingName_"]'), 3000);
      if (!mi) { say("Поле названия маркировки не найдено. Окно оставлено открытым.", "error"); return; }
      mi.value = p.marking; fire(mi);
      const ts = q('#markingList select[id^="markingTypeList_"]');
      if (ts && !ts.value) await pickSelect2(ts, t => t.includes("не определен"), "не определ");
    }
    if (!p.count || !p.marking) {
      say(`Окно упаковки заполнено не полностью (${!p.count ? "количество" + (p.range ? " " + p.range.join("–") : "") : "маркировка"} — вручную). Проверьте и нажмите «Сохранить» в окне.`, "warn");
      return;
    }
    q("#savePacking").click();
    await waitFor(() => { const d = q("#packingBlock"); return !(d && d.offsetParent); }, 1500);
    await sleep(100);
    say(`Упаковка: ${lvl || ""}, ${pk}, ${p.count} шт., маркировка «${p.marking}»`);
  }

  $("fill").onclick = async () => {
    info.innerHTML = '<div class="line info">Выполняю…</div>';
    try {
      const res = await ask("expected", {card: readCard()});
      if (!res || res.error) { info.innerHTML = `<div class="line error">${res ? res.error : "Нет ответа от сервиса (запущен ли он?)"}</div>`; return; }
      if (!res.fields) {
        info.innerHTML = `<div class="line error">Сервис ответил без полей. Вот что пришло:<br><code>${JSON.stringify(res).slice(0, 600)}</code></div>`;
        return;
      }
      const done = applyFill(res.fields);
      info.innerHTML = `<div class="line ok">Заполнено (${res.label}): ${done.join(", ")}</div>` +
        (res.warnings || []).map(w => `<div class="line warn">⚠ ${w}</div>`).join("") +
        `<div class="line info">Вручную: ${(res.hints || []).join("; ")}</div>`;
      await doPurpose(res.purpose);
    } catch (e) { say("Ошибка заполнения: " + e, "error"); }
    setTimeout(run, 300);
  };
  $("fillpack").onclick = async () => {
    info.innerHTML = '<div class="line info">Выполняю…</div>';
    try {
      const res = await ask("expected", {card: readCard()});
      if (!res || res.error) { info.innerHTML = `<div class="line error">${res ? res.error : "Нет ответа от сервиса (запущен ли он?)"}</div>`; return; }
      info.innerHTML = "";
      await doPacking(res.packing);
    } catch (e) { say("Ошибка заполнения упаковки: " + e, "error"); }
    setTimeout(run, 500);
  };
  $("check").onclick = () => run();
  catSel.onchange = () => run();

  function render(res) {
    if (!res || res.error) { body.innerHTML = `<div class="line error">${res ? res.error : "нет ответа"}</div>`; return; }
    body.innerHTML = `<div class="line info">Пункт: ${res.point || "не определён"} · ${res.frozen ? "заморозка" : "свежее"}</div>` + issuesHtml(res.issues);
  }
  async function run() { $("actlabel").innerHTML = actLabelHtml(); render(await ask("check", {card: readCard()})); }
  let timer;
  function schedule() { clearTimeout(timer); timer = setTimeout(run, 800); }
  form.addEventListener("change", schedule);
  form.addEventListener("input", schedule);

  loadMhState(() => setTimeout(run, 800));
  watchMhState(run);
})();

// ===== Страница «Просмотр шаблона транзакции» =====
(function () {
  const h4s = [...document.querySelectorAll("h4.fieldSetTitle")];
  const txt = h => (h.textContent || "").replace(/\s+/g, " ").trim();
  const hProd = h4s.find(h => txt(h).includes("Вырабатываемая продукция"));
  const hRaw = h4s.find(h => txt(h).includes("Сырье"));
    if (!hProd || !hRaw || document.querySelector("#productNameList")) return;

  const toNum = s => parseFloat(String(s).replace(/[\s\u00a0]/g, "").replace(",", "."));
  const LINE = /^(.+?)\s+-\s+(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*(кг|шт)\.?$/i;
  const HEADS = /(\d+)\s+голов[а-я]*\s*,\s*суммарный вес животных\s*-\s*(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*кг/gi;
  const clean = t => String(t || "").replace(/\s+/g, " ").trim();

  const root = mhPanel("Меркурий-помощник: шаблон", 410, `
    <div class="row" id="actlabel"></div>
    <div class="row"><button id="check">Проверить шаблон</button></div>
    <div class="row" id="body"></div>`);
  const $ = id => root.getElementById(id);
  const body = $("body");

  function readTemplate() {
    const lines = [];
    const tbl = hProd.nextElementSibling;
    if (tbl) {
      for (const td of tbl.querySelectorAll("td")) {
        if (td.querySelector("table")) continue;
        const first = (td.innerText || "").split("\n").map(clean).find(x => x);
        const m = first && first.match(LINE);
        if (m) lines.push({name: m[1], volume: toNum(m[2]), unit: m[3].toLowerCase()});
      }
    }
    const rawLines = [];
    let heads = null, weight = null;
    const rawTbl = hRaw.nextElementSibling;
    if (rawTbl) {
      for (const li of rawTbl.querySelectorAll("li")) {
        const a = li.querySelector("a");
        const m = clean((a || li).textContent).match(LINE);
        if (m) rawLines.push({name: m[1], volume: toNum(m[2]), unit: m[3].toLowerCase()});
      }
      for (const m of clean(rawTbl.innerText).matchAll(HEADS)) {
        heads = (heads || 0) + parseInt(m[1], 10);
        weight = (weight || 0) + toNum(m[2]);
      }
    }
    const ea = [...document.querySelectorAll("a")].find(a => /showEnterpriseAjax/.test(a.getAttribute("href") || ""));
    return {enterprise: ea ? ea.textContent.trim() : "", actId: MH.actId, actScope: MH.actScope, point: MH.point,
            raw: {heads, weight, lines: rawLines}, lines};
  }
  function render(res) {
    if (!res || res.error) { body.innerHTML = `<div class="line error">${res ? res.error : "нет ответа"}</div>`; return; }
    const cnt = l => (res.issues || []).filter(i => i.level === l).length;
    body.innerHTML = `<div class="line info">Пункт: ${res.point || "не определён"} · ${res.frozen ? "заморозка" : "свежее"}<br>` +
      `<b class="error">ошибок: ${cnt("error")}</b> · <span class="warn">предупреждений: ${cnt("warn")}</span> · <span class="ok">верно: ${cnt("ok")}</span></div>` + issuesHtml(res.issues);
  }
  async function run() {
    $("actlabel").innerHTML = actLabelHtml();
    const data = readTemplate();
    if (!data.lines.length) { body.innerHTML = '<div class="line warn">⚠ Не нашёл строки вырабатываемой продукции на странице</div>'; return; }
    render(await ask("check_template", {data}));
  }
  $("check").onclick = () => run();
  loadMhState(() => setTimeout(run, 800));
  watchMhState(run);
})();
