// ===== ГВЭ-помощник: ВСЭ, шаг 1: запись журнала и форма «Добавление ветсанэкспертизы» =====
// Работает на страницах showRealTrafficVUForm (запись журнала) и addExpertiseForm (добавление ВСЭ).
// Позицию берёт из chrome.storage: её кладёт туда gve_vse.js, когда запись найдена. Расширение только сверяет данные с актом,
// подсвечивает поля и даёт ссылки. Сохранение формы и все переходы выполняет человек.
(function () {
  const RECORD = "showRealTrafficVUForm", ADD = "addExpertiseForm";
  const params = new URLSearchParams(location.search);
  const action = params.get("_action") || "";
  if (action !== RECORD && action !== ADD) return;

  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const clean = s => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
  const low = s => clean(s).toLowerCase().replace(/ё/g, "е");
  const fmtDate = iso => String(iso || "").split("-").reverse().join(".");
  const num = s => { const m = String(s == null ? "" : s).replace(/\s/g, "").replace(",", ".").match(/-?\d+(\.\d+)?/); return m ? parseFloat(m[0]) : NaN; };
  const same = (a, b) => Math.abs(a - b) < 0.05;
  const store = keys => new Promise(r => chrome.storage.local.get(keys, r));
  const stash = obj => new Promise(r => chrome.storage.local.set(obj, r));
  const GOOD = "3px solid #1a7f37", BAD = "3px solid #c62828";
  const BTN = "display:inline-block;padding:8px 14px;background:#7a2a1d;color:#fff;border-radius:6px;font-size:15px;text-decoration:none;margin:4px 0";

  // Значение из пары «подпись: значение» (td.label и следующая за ней td)
  function labelValue(start) {
    for (const td of document.querySelectorAll("td.label")) {
      if (low(td.textContent).startsWith(start)) { const v = td.nextElementSibling; return v ? clean(v.textContent) : ""; }
    }
    return "";
  }

  function setField(el, value) {
    if (!el) return;
    const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
    if (descriptor && descriptor.set) descriptor.set.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event("input", {bubbles: true}));
    el.dispatchEvent(new Event("change", {bubbles: true}));
    el.dispatchEvent(new Event("blur", {bubbles: true}));
  }

  // Запись журнала: сверка с актом и ссылка «Добавить» из блока «Ветсанэкспертиза».
  // pk из этой ссылки запоминается: на форме добавления pk в адресе не равен номеру записи журнала.
  function recordChecks(add, s, pick) {
    const vol = labelValue("объем:"), made = labelValue("дата выработки"), name = labelValue("наименование продукции");
    if (name) add("info", "Продукция: " + name);
    if (vol) add(same(num(vol), s.volume) ? "ok" : "error", `Объём в записи: ${vol}; по акту: ${s.volume} ${s.unit}.`);
    if (made) add(made.startsWith(fmtDate(s.made)) ? "ok" : "error", `Дата выработки в записи: ${made}; в акте: ${fmtDate(s.made)}.`);
    const done = Array.from(document.querySelectorAll('a[href*="_action=showVetSanExpertiseForm"]'));
    if (done.length) {
      const numbers = done.map(a => { const td = a.closest("tr") && a.closest("tr").querySelector("td.tbody"); return td ? clean(td.textContent) : ""; }).filter(Boolean);
      add("warn", "ВСЭ по этой записи уже добавлено" + (numbers.length ? ": " + numbers.join(", ") : "") + ". Проверьте, нужна ли ещё одна.");
    }
    const title = Array.from(document.querySelectorAll("h4.fieldSetTitle")).find(h => low(h.textContent).startsWith("ветсанэкспертиза"));
    const link = title && title.querySelector('a[href*="_action=addExpertiseForm"]');
    if (!link) { add("error", "Ссылка «Добавить» в блоке «Ветсанэкспертиза» не найдена."); return {}; }
    link.style.outline = GOOD;
    const addPk = new URL(link.href, location.href).searchParams.get("pk") || "";
    stash({gve_vse_add: {trafficPk: String(pick.pk), pk: addPk}});
    return {html: `<a style="${BTN}" href="${esc(link.href)}">Открыть форму добавления ВСЭ</a>`};
  }

  // Форма «Добавление ветсанэкспертизы»: Меркурий сам ставит максимальные значения, расширение сверяет объём с актом
  function addChecks(add, s, item, rerender) {
    const w = q('input[name="weight"]'), n = q('input[name="quantity"]');
    if (!w) { add("error", "Поле «Объём продукции, подвергнутый экспертизе» не найдено."); return {}; }
    const name = labelValue("наименование продукции");
    if (name) add("info", "Продукция: " + name);
    const ok = same(num(w.value), s.volume);
    w.style.outline = ok ? GOOD : BAD;
    add(ok ? "ok" : "error", `Объём в форме: ${w.value}; по акту: ${s.volume} ${s.unit}.`);
    if (n) add("info", `Кол-во упаковок в форме: ${n.value}; в акте: ${item.qty == null ? "—" : item.qty}.`);
    add("info", "Проверьте значения и нажмите «Сохранить» сами.");
    if (ok) return {};
    return {html: '<button id="setw">Поставить объём из акта</button>',
      bind: root => { root.getElementById("setw").onclick = () => { setField(w, String(s.volume)); rerender(); }; }};
  }

  async function init() {
    const pick = (await store(["gve_vse_pick"])).gve_vse_pick;
    const root = mhPanel("ГВЭ-помощник: ВСЭ", 400, '<div class="row" id="info"></div><div class="row" id="go"></div>');
    const $ = id => root.getElementById(id);
    if (!pick || !pick.item) {
      $("info").innerHTML = '<div class="line warn">Позиция не выбрана. Откройте «Журнал продукции», найдите запись кнопкой «Найти запись» и перейдите по ссылке «Открыть запись».</div>';
      return;
    }
    const item = pick.item, s = item.search;
    const added = (await store(["gve_vse_add"])).gve_vse_add || {};
    const urlPk = String(params.get("pk") || "");
    const anchor = String(params.get("anchor") || "").replace(/^td/, "");
    const head = `<div class="line">Акт: ${esc(pick.act)}</div>
      <div class="line">Позиция <b>${pick.index + 1} из ${pick.total}</b>: ${esc(item.title)}</div>
      <div class="line">По акту: объём <b>${esc(s.volume)} ${esc(s.unit)}</b>, дата выработки ${esc(fmtDate(s.made))}</div>`;

    // Запись совпадает, если: это запись журнала с нужным trafficPk; или на форме добавления pk равен pk ссылки
    // «Добавить», запомненного для этой же записи; или anchor (td<номер>) равен номеру записи.
    const mineNow = action === RECORD ? String(params.get("trafficPk") || "") === String(pick.pk)
      : (!!urlPk && added.trafficPk === String(pick.pk) && added.pk === urlPk) || anchor === String(pick.pk) || urlPk === String(pick.pk);
    const shown = action === RECORD ? String(params.get("trafficPk") || "") : (anchor || urlPk);

    function render() {
      const lines = [];
      const add = (cls, text) => lines.push(`<div class="line ${cls}">${esc(text)}</div>`);
      add(mineNow ? "ok" : "error", mineNow ? `Запись ${pick.pk} совпадает с найденной.` : `Это не найденная запись: ожидалась ${pick.pk}, открыта ${shown || "—"}. Открывайте форму ссылкой «Открыть форму добавления ВСЭ» со страницы записи.`);
      const go = action === RECORD ? recordChecks(add, s, pick) : addChecks(add, s, item, render);
      $("info").innerHTML = head + lines.join("");
      $("go").innerHTML = go.html || "";
      if (go.bind) go.bind(root);
    }
    render();
  }

  waitFor(() => q("td.label"), 15000).then(found => { if (found) init(); });
})();
