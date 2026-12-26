// ===== ГВЭ-помощник: автозаполнение бирок, пола, возраста и веса оленей из загруженной описи =====
// Перенесено из gve_helper (ext/content.js и ext/panel.js). Отличия: опись выбирается из уже загруженных на сервисе
// (вкладки убойников и «Все загруженные описи»), а не загружается в панели; обмен с сервисом идёт через background.js.
// Одна группа описи = одна страница животных в Меркурии. Расширение заполняет строки, проверяет их человек.
(function () {
  const ADD_ROW = "a.manual-add.animal-list-action-link";
  const ROW_SELECTORS = ["#tbodyAnimalList tr.animal-list-row", "#tbodyAnimalList tr"];
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const fmtDate = iso => String(iso || "").split("-").reverse().join(".");
  const store = keys => new Promise(r => chrome.storage.local.get(keys, r));
  const stash = obj => new Promise(r => chrome.storage.local.set(obj, r));
  const unstash = keys => new Promise(r => chrome.storage.local.remove(keys, r));
  const onPage = () => !!(q("#tbodyAnimalList") || q(ADD_ROW));

  function findRows() {
    for (const selector of ROW_SELECTORS) {
      const rows = Array.from(document.querySelectorAll(selector)).filter(r => r.querySelector("input, select, textarea"));
      if (rows.length) return rows;
    }
    return [];
  }

  function findField(row, keys) {
    const fields = Array.from(row.querySelectorAll("input, select, textarea"));
    for (const key of keys) {
      const found = fields.find(el =>
        ((el.name || "") + " " + (el.id || "") + " " + (el.className || "") + " " + (el.placeholder || "")).toLowerCase().includes(key));
      if (found) return found;
    }
    return null;
  }

  function getFields(row) {
    return {
      num: findField(row, ["animalmarkingnumber", "markingnumber", "номер см", "marking"]),
      sex: findField(row, ["animalsex", "animal_sex", "пол", "sex"]),
      age: findField(row, ["animalage", "animal_age", "возраст", "age"]),
      weight: findField(row, ["animalweight", "animal_weight", "вес", "weight"])
    };
  }

  function mercuryRows() {
    return findRows().map(row => {
      const f = getFields(row);
      return {
        ident: f.num ? f.num.value.trim() : "",
        ves: f.weight ? (parseFloat(f.weight.value.replace(",", ".")) || 0) : 0
      };
    }).filter(r => r.ident || r.ves);
  }

  function setField(el, value) {
    if (!el) return;
    const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
    if (descriptor && descriptor.set) descriptor.set.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event("input", {bubbles: true}));
    el.dispatchEvent(new Event("change", {bubbles: true}));
    el.dispatchEvent(new Event("blur", {bubbles: true}));
  }

  async function init() {
    const root = mhPanel("ГВЭ-помощник: опись", 360, `
      <div class="row"><select id="grp" style="max-width:340px;width:100%"></select></div>
      <div class="row"><button id="reload">Обновить список</button></div>
      <div class="row">Вес по акту, кг: <input id="act" placeholder="Например: 8543" style="width:110px"></div>
      <div class="row"><button id="check">Проверить</button><button id="fill">Заполнить</button><button id="verify">Сверить</button><button id="clear">Очистить</button></div>
      <div class="row muted" id="msg"></div>
      <div class="row" id="info">Данные не загружены</div>`);
    const $ = id => root.getElementById(id);
    let current = null, running = false;
    const msg = text => { $("msg").textContent = text; };

    function actWeight() { return parseFloat(String($("act").value).replace(",", ".")) || 0; }

    function showInfo() {
      if (!current) { $("info").textContent = "Данные не загружены"; return; }
      const group = current.group, animals = current.animals, rows = mercuryRows();
      const males = animals.filter(a => a.sex === "м").length;
      const females = animals.filter(a => a.sex === "ж").length;
      const calc = animals.reduce((s, a) => s + (parseFloat(a.weight) || 0), 0);
      const act = actWeight();
      const mercurySum = rows.reduce((s, r) => s + r.ves, 0);
      const problems = [];
      if (rows.length !== animals.length) problems.push(`строк в Меркурии ${rows.length}, в описи ${animals.length}`);
      else if (!animals.every((a, i) => rows[i].ident === a.tag)) problems.push("номера бирок не совпадают");
      if (calc && Math.abs(mercurySum - calc) >= 0.5) problems.push(`вес в Меркурии ${mercurySum} кг, расчётный ${calc} кг`);
      const deviation = act && calc ? ((calc - act) / act * 100).toFixed(2) : null;
      $("info").innerHTML = `
        <div class="line">Дата описи: ${esc(group.inventory_date || fmtDate(group.date) || "—")}</div>
        <div class="line">Владелец: ${esc(group.owner)}</div>
        <div class="line">Лист Excel: ${esc(group.sheet_name)}</div>
        <div class="line">Количество оленей: <b>${animals.length}</b></div>
        <div class="line">Самцы: ${males} / Самки: ${females}</div>
        <div class="line">Вес по акту: ${act ? act + " кг" : "не указан"}</div>
        <div class="line">Расчётная сумма: ${calc ? calc + " кг" : "не рассчитана"}</div>
        ${deviation !== null ? `<div class="line">Отклонение: ${deviation}%</div>` : ""}
        <div class="line">Заполнено в Меркурии: ${rows.length} из ${animals.length}, ${mercurySum} кг</div>
        <div class="line ${problems.length ? "error" : "ok"}">Соответствие: ${problems.length ? "нет — " + esc(problems.join("; ")) : "да"}</div>
        ${current.warning ? '<div class="line warn">Внимание: отклонение суммы весов от веса по акту превышает допустимое.</div>' : ""}`;
    }

    async function loadGroups() {
      const res = await ask("gve_groups", {});
      const select = $("grp");
      if (!res || res.error || !res.ok) {
        select.innerHTML = "";
        msg("Сервис недоступен: " + ((res && res.error) || "запустите его и нажмите «Обновить список»"));
        return false;
      }
      select.innerHTML = res.groups.map(g =>
        `<option value="${g.inventory_id}:${g.group_index}">${esc(g.point_name)} ${esc(fmtDate(g.date))} — ${esc(g.sheet_name)} — ${esc(g.owner)} (${g.animal_count})</option>`).join("");
      if (!res.groups.length) { msg("Загруженных описей нет: загрузите опись на вкладке убойника."); return false; }
      return true;
    }

    async function selectGroup(value) {
      const [inv, index] = String(value).split(":");
      msg("Загружаю животных…");
      const res = await ask("gve_animals", {inv, index});
      if (!res || res.error || !res.ok) { msg("Не удалось загрузить группу: " + ((res && res.error) || "нет ответа")); return; }
      current = {group: res.group, animals: res.animals, warning: false};
      await stash({gve_group: value});
      msg("Выбрано: " + res.group.owner + ", оленей: " + res.animals.length);
      showInfo();
    }

    async function calculate() {
      if (!current) { msg("Сначала выбери опись"); return; }
      const total = actWeight();
      if (!total || total <= 0) { msg("Введи общий вес по акту"); return; }
      msg("Рассчитываю веса…");
      const res = await ask("gve_calc", {data: {inventory_id: current.group.inventory_id, group_index: current.group.group_index, total_weight: total}});
      if (!res || res.error || !res.ok) { msg("Ошибка: " + ((res && res.error) || "нет ответа")); return; }
      current.animals.forEach((a, i) => { a.weight = res.weights[i]; });
      current.warning = !!res.warning;
      await stash({gve_act: $("act").value});
      msg(`Веса рассчитаны. Сумма: ${res.calculated_total_weight} кг, отклонение: ${res.deviation_percent}%`);
      showInfo();
    }

    async function addMissingRows(need, addBtn) {
      for (let i = 0; i < need; i++) {
        const before = findRows().length;
        addBtn.click();
        await sleep(900);
        if (findRows().length <= before) {
          msg("Остановлено: строка не добавилась. Добавлено " + i + " из " + need + ". Вероятно, селектор строк или кнопки не совпадает.");
          return false;
        }
        if (i % 5 === 0 || i === need - 1) msg("Добавляю строки: " + (i + 1) + " из " + need);
      }
      return true;
    }

    async function fillAnimals() {
      if (running) { msg("Заполнение уже идёт"); return; }
      if (!current) { msg("Сначала выбери опись"); return; }
      const animals = current.animals;
      if (!animals.length || !animals.every(a => parseFloat(a.weight) > 0)) { msg("Сначала введи вес по акту и нажми «Проверить»"); return; }
      running = true;
      try {
        let rows = findRows();
        const need = animals.length - rows.length;
        if (need > 0) {
          const addBtn = q(ADD_ROW);
          if (!addBtn) { msg("Кнопка добавления строки не найдена. Заполнение остановлено."); return; }
          msg("Нужно добавить строк: " + need);
          if (!(await addMissingRows(need, addBtn))) return;
          rows = findRows();
          if (rows.length < animals.length) { msg("После добавления строк меньше, чем животных: " + rows.length + " из " + animals.length); return; }
        }
        const fillSum = animals.reduce((s, a) => s + (parseFloat(a.weight) || 0), 0);
        msg("Подготовка: " + animals.length + " строк, сумма к заполнению: " + fillSum + " кг");
        let filled = 0;
        for (let i = 0; i < animals.length; i++) {
          const a = animals[i], row = rows[i];
          if (!row) { msg("Строка " + (i + 1) + " не найдена. Заполнено " + filled + " из " + animals.length); return; }
          const f = getFields(row);
          if (!f.num || !f.weight) { msg("В строке " + (i + 1) + " не найдены поля номера или веса. Заполнение остановлено."); return; }
          setField(f.num, a.tag);
          if (f.sex) setField(f.sex, a.sex === "м" ? "1" : "2");
          if (f.age) setField(f.age, a.age);
          setField(f.weight, a.weight);
          filled++;
          if (filled % 10 === 0 || filled === animals.length) msg("Заполнено: " + filled + " из " + animals.length);
          await sleep(120);
        }
        msg("Заполнено строк: " + filled + ". Нажми «Сверить» и проверь значения в Меркурии.");
        ask("gve_status", {data: {inventory_id: current.group.inventory_id, group_index: current.group.group_index,
          row_numbers: animals.map(a => a.row_number), filled: true}});
        showInfo();
      } finally {
        running = false;
      }
    }

    function verify() {
      if (!current) { msg("Сначала выбери опись"); return; }
      const rows = findRows();
      let errors = 0;
      rows.forEach((row, i) => {
        const a = current.animals[i];
        if (!a) return;
        const f = getFields(row);
        const ident = f.num ? f.num.value.trim() : "";
        const ves = f.weight ? (parseFloat(f.weight.value.replace(",", ".")) || 0) : 0;
        if (ident !== a.tag || Math.abs(ves - (parseFloat(a.weight) || 0)) >= 0.01) { row.style.backgroundColor = "#ffcccc"; errors++; }
        else row.style.backgroundColor = "";
      });
      msg(errors ? "Проверка: не совпадает строк: " + errors : "Проверка пройдена");
      showInfo();
    }

    $("grp").onchange = e => selectGroup(e.target.value);
    $("reload").onclick = async () => { if (await loadGroups()) await selectGroup($("grp").value); };
    $("check").onclick = calculate;
    $("fill").onclick = fillAnimals;
    $("verify").onclick = verify;
    $("clear").onclick = async () => {
      await unstash(["gve_group", "gve_act"]);
      current = null;
      $("act").value = "";
      $("info").textContent = "Данные не загружены";
      msg("Выбор сброшен");
    };

    const saved = await store(["gve_group", "gve_act"]);
    if (saved.gve_act) $("act").value = saved.gve_act;
    if (await loadGroups()) {
      const want = saved.gve_group;
      if (want && [...$("grp").options].some(o => o.value === want)) $("grp").value = want;
      await selectGroup($("grp").value);
    }
  }

  waitFor(onPage, 15000).then(found => { if (found) init(); });
})();
