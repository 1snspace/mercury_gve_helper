// ===== ГВЭ-помощник: поиск записи для ВСЭ в списке «Вырабатываемая продукция» =====
// Работает на странице журнала продукции (таблица table.emplist). Одна позиция за раз: акт -> очередь ВСЭ -> выбор позиции -> «Найти запись».
// К следующей позиции расширение само не переходит. Сам поиск делает сервис (POST /api/gve/vse/match), здесь только чтение строк и подсветка.
// Найденную позицию запоминает в chrome.storage (gve_vse_pick) для страниц записи и формы ВСЭ (gve_vse_form.js) и даёт обычную ссылку на запись.
(function () {
  const TABLE = "table.emplist";
  const LINK = "display:inline-block;padding:8px 14px;background:#7a2a1d;color:#fff;border-radius:6px;font-size:15px;text-decoration:none;margin:4px 0";
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const fmtDate = iso => String(iso || "").split("-").reverse().join(".");
  const clean = s => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
  const low = s => clean(s).toLowerCase().replace(/ё/g, "е");
  const store = keys => new Promise(r => chrome.storage.local.get(keys, r));
  const stash = obj => new Promise(r => chrome.storage.local.set(obj, r));

  function headerLabels() {
    const table = q(TABLE);
    return table ? Array.from(table.querySelectorAll("td.rtLabel")).map(td => clean(td.textContent)) : [];
  }

  const onPage = () => {
    const labels = headerLabels().map(low);
    return labels.some(l => l.includes("наименование продукции")) && labels.some(l => l.startsWith("маркировка")) && labels.some(l => l.startsWith("объем"));
  };

  // Колонки ищем по заголовкам таблицы, а не по номерам: порядок в Меркурии могут поменять
  function columnIndex(labels) {
    const find = word => labels.map(low).findIndex(l => l.includes(word));
    return {name: find("наименование"), volume: find("объем"), made: find("выработки"), marking: find("маркировка")};
  }

  // cells: массив текстов ячеек td.rtValue одной строки, pk: номер записи. -> строка для сервиса
  function rowData(cols, cells, pk) {
    const cell = i => (i >= 0 && i < cells.length ? clean(cells[i]) : "");
    return {pk: String(pk || ""), name: cell(cols.name), volume: cell(cols.volume), made: cell(cols.made), marking: cell(cols.marking)};
  }

  function pageRows() {
    const table = q(TABLE);
    if (!table) return [];
    const cols = columnIndex(headerLabels());
    const out = [];
    table.querySelectorAll("tr.first, tr.second").forEach(tr => {
      const cells = Array.from(tr.querySelectorAll("td.rtValue")).map(td => td.textContent);
      const box = tr.querySelector('input[name="realTrafficVUPk"]');
      const pk = box ? box.value : clean(cells[0]);
      const data = rowData(cols, cells, pk);
      if (data.pk) out.push({tr, data});
    });
    return out;
  }

  function severalPages() {
    return Array.from(document.querySelectorAll("#pageNavBlock .pagenav button")).filter(b => /^\d+$/.test(clean(b.textContent))).length > 1;
  }

  async function init() {
    const root = mhPanel("ГВЭ-помощник: ВСЭ", 400, `
      <div class="row">Акт: <select id="act" style="max-width:340px;width:100%"></select></div>
      <div class="row" id="scopeRow" style="display:none">Владелец: <select id="scope" style="max-width:300px"></select></div>
      <div class="row"><button id="reload">Обновить акты</button><button id="load">Загрузить очередь</button></div>
      <div class="row">Позиция: <select id="pos" style="max-width:340px;width:100%"></select></div>
      <div class="row"><button id="find">Найти запись</button><button id="unmark">Снять подсветку</button></div>
      <div class="row muted" id="msg"></div>
      <div class="row" id="open"></div>
      <div class="row" id="info">Очередь не загружена</div>`);
    const $ = id => root.getElementById(id);
    let acts = [], queue = null, marked = [];
    const msg = text => { $("msg").textContent = text; };

    function unmark() { marked.forEach(tr => { tr.style.backgroundColor = ""; }); marked = []; }
    function mark(rows, color) { rows.forEach(r => { r.tr.style.backgroundColor = color; marked.push(r.tr); }); }

    function fillScopes() {
      const act = acts.find(a => String(a.id) === $("act").value);
      const scopes = act ? act.scopes : [];
      $("scope").innerHTML = scopes.map(s => `<option value="${esc(s.key)}">${esc(s.label)}</option>`).join("");
      if (act) $("scope").value = act.default_scope;
      $("scopeRow").style.display = scopes.length > 1 ? "" : "none";
    }

    async function loadActs() {
      const res = await ask("gve_vse_acts", {});
      if (!res || res.error || !res.ok) { msg("Сервис недоступен: " + ((res && res.error) || "запустите его и нажмите «Обновить акты»")); return false; }
      acts = res.acts;
      $("act").innerHTML = acts.map(a => `<option value="${a.id}">${esc(a.label)}</option>`).join("");
      if (!acts.length) { msg("Загруженных актов нет: загрузите акт убойщика на сервисе."); return false; }
      fillScopes();
      return true;
    }

    function showInfo(item) {
      if (!queue) { $("info").textContent = "Очередь не загружена"; return; }
      const s = item && item.search;
      $("info").innerHTML = `<div class="line">Акт: ${esc(queue.act.label)}</div>
        <div class="line">Позиций в очереди: <b>${queue.items.length}</b></div>` + (s ? `
        <div class="line">Ищу: объём <b>${esc(s.volume)} ${esc(s.unit)}</b>, дата выработки ${esc(fmtDate(s.made))}</div>
        <div class="line">В наименовании: ${esc(s.name_has.join(", "))}${s.name_not.length ? "; без: " + esc(s.name_not.join(", ")) : ""}</div>
        ${s.marking ? `<div class="line">В маркировке: ${esc(s.marking)}</div>` : ""}` : "");
    }

    async function loadQueue() {
      if (!$("act").value) { msg("Сначала выбери акт"); return; }
      msg("Загружаю очередь…");
      const res = await ask("gve_vse_queue", {id: $("act").value, scope: $("scope").value});
      if (!res || res.error || !res.ok) { msg("Не удалось загрузить очередь: " + ((res && res.error) || "нет ответа")); return; }
      queue = res;
      unmark();
      $("open").innerHTML = "";
      $("pos").innerHTML = res.items.map((it, i) => `<option value="${i}">${i + 1}. ${esc(it.title)}: ${esc(it.search.volume)} ${esc(it.search.unit)}</option>`).join("");
      await stash({gve_vse_act: $("act").value, gve_vse_scope: $("scope").value});
      msg(res.items.length ? "Очередь загружена. Выбери позицию и нажми «Найти запись»." : "В акте нет продукции для ВСЭ.");
      showInfo(res.items[0]);
    }

    // Запоминаем найденную позицию и даём обычную ссылку на запись: открыть её нажатием должен человек
    async function rememberFound(pk, item, index) {
      await stash({gve_vse_pick: {pk: String(pk), at: Date.now(), act: queue.act.label, index, total: queue.items.length, item}});
      const url = location.origin + "/gve/operatorui?_action=showRealTrafficVUForm&trafficPk=" + encodeURIComponent(pk) + "&pageList=1&showAction=listProduced&stateMenu=2";
      $("open").innerHTML = `<a style="${LINK}" href="${esc(url)}">Открыть запись ${esc(pk)}</a>`;
    }

    async function findRecord() {
      if (!queue || !queue.items.length) { msg("Сначала загрузи очередь"); return; }
      const index = Number($("pos").value);
      const item = queue.items[index];
      if (!item) { msg("Выбери позицию"); return; }
      unmark();
      $("open").innerHTML = "";
      showInfo(item);
      const rows = pageRows();
      if (!rows.length) { msg("В списке нет строк. Открой «Журнал продукции» с неоформленной продукцией."); return; }
      const res = await ask("gve_vse_match", {data: {search: item.search, rows: rows.map(r => r.data)}});
      if (!res || res.error || !res.ok) { msg("Ошибка поиска: " + ((res && res.error) || "нет ответа")); return; }
      const byPk = pk => rows.filter(r => r.data.pk === pk);
      const pages = severalPages() ? " Внимание: в списке несколько страниц, поиск шёл только по текущей." : "";
      if (res.status === "found") {
        const hit = byPk(res.pk);
        mark(hit, "#fff3a0");
        if (hit[0]) hit[0].tr.scrollIntoView({block: "center"});
        const c = res.candidates[0];
        await rememberFound(res.pk, item, index);
        msg(`Найдена запись ${c.pk}: ${c.name}, ${c.volume}. Строка подсвечена.` + pages);
      } else if (res.status === "ambiguous") {
        res.candidates.forEach(c => mark(byPk(c.pk), "#ffd199"));
        msg("Остановлено: подходит несколько записей (" + res.candidates.map(c => c.pk).join(", ") + "). Они подсвечены, выбери нужную сам." + pages);
      } else {
        const near = (res.volume_only || []).map(c => c.pk);
        (res.volume_only || []).forEach(c => mark(byPk(c.pk), "#ffcccc"));
        msg("Запись не найдена." + (near.length ? " По объёму совпали, но не подошли по названию, маркировке или дате: " + near.join(", ") + "." : " Записей с таким объёмом нет.") + pages);
      }
    }

    $("act").onchange = fillScopes;
    $("pos").onchange = () => queue && showInfo(queue.items[Number($("pos").value)]);
    $("reload").onclick = loadActs;
    $("load").onclick = loadQueue;
    $("find").onclick = findRecord;
    $("unmark").onclick = () => { unmark(); $("open").innerHTML = ""; msg("Подсветка снята"); };

    if (await loadActs()) {
      const saved = await store(["gve_vse_act", "gve_vse_scope"]);
      if (saved.gve_vse_act && [...$("act").options].some(o => o.value === saved.gve_vse_act)) {
        $("act").value = saved.gve_vse_act;
        fillScopes();
        if (saved.gve_vse_scope && [...$("scope").options].some(o => o.value === saved.gve_vse_scope)) $("scope").value = saved.gve_vse_scope;
      }
    }
  }

  waitFor(onPage, 15000).then(found => { if (found) init(); });
})();
