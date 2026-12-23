// ===== Меркурий-помощник: надёжная работа со списком записей журнала (добавление сырья) =====
// Меркурий дорисовывает список записей сам, в том числе уже после нашего поиска, поэтому ссылка на строку, найденную сразу
// после «Найти», бывает устаревшей: скрипт «не видит» нужный вес или кликает по строке, которой уже нет на странице
// («форма записи не открылась»). Здесь: ожидание устойчивого списка, повторный поиск строки по номеру записи перед кликом,
// сводка «что видел скрипт» и автоповтор с обновлением страницы (то, что раньше приходилось делать вручную).
// Подключается в manifest.json после content.js и до template_cleanup.js. Использует: sleep, mhClean (content.js, template_cleanup.js).
// Тесты: tests_js/raw_logic.test.js.

const MH_RAW_HEAL_MAX = 2;          // сколько раз подряд на одной позиции обновлять страницу, прежде чем остановиться

// Строки списка записей: [{id, date}]
function mhRawRows(tbl) {
  return [...tbl.querySelectorAll("tr.active")].map(tr => {
    const m = (tr.getAttribute("onclick") || "").match(/chooseTraffic\((\d+)\)/);
    const tds = tr.querySelectorAll("td");
    const date = (mhClean(tds[2] ? tds[2].textContent : "").match(/\d{2}\.\d{2}\.\d{4}/) || [""])[0];
    return {id: m && m[1], date};
  }).filter(r => r.id);
}

const mhRawSignature = rows => rows.map(r => r.id).join(",");

// Похож ли список на результат нашего поиска: при поиске по дате в нём не должно быть записей других дат
function mhRawLooksFiltered(rows, expectDate) {
  return !expectDate || rows.every(r => !r.date || r.date === expectDate);
}

// Ждём, пока список перестанет меняться (и будет похож на результат поиска), и возвращаем актуальную таблицу
async function mhRawStableTable(getTable, opts) {
  const o = Object.assign({quietMs: 700, maxMs: 6000, pollMs: 150, expectDate: ""}, opts || {});
  const t0 = Date.now();
  let sig = null, since = Date.now();
  while (Date.now() - t0 < o.maxMs) {
    const tbl = getTable();
    const rows = tbl ? mhRawRows(tbl) : null;
    const s = rows ? mhRawSignature(rows) : null;
    if (s !== sig) { sig = s; since = Date.now(); }
    else if (rows && Date.now() - since >= o.quietMs && mhRawLooksFiltered(rows, o.expectDate)) return tbl;
    await sleep(o.pollMs);
  }
  return getTable();
}

// Актуальная строка списка по номеру записи (не ссылка, найденная раньше)
function mhRawFindRow(id, doc, listSelector) {
  const needle = "chooseTraffic(" + id + ")";
  return [...doc.querySelectorAll(listSelector + " tr.active")].find(tr => (tr.getAttribute("onclick") || "").includes(needle)) || null;
}

// Открывает форму записи: до трёх попыток, строка каждый раз ищется заново, последняя попытка вызывает функцию страницы напрямую
async function mhRawOpenRow(id, d) {
  for (let attempt = 1; attempt <= 3; attempt++) {
    const tr = d.findRow(id);
    if (tr && attempt < 3) tr.click();
    else d.runInPage(`try { chooseTraffic(${Number(id)}); } catch (e) {}`);
    const form = await d.waitFor(d.formReady, attempt === 1 ? 6000 : 5000);
    if (form) return form;
  }
  return null;
}

// Можно ли ещё раз обновить страницу для этой позиции; счётчик хранится в очереди и сбрасывается на следующей позиции
function mhRawHeal(state, idx, max) {
  const limit = max == null ? MH_RAW_HEAL_MAX : max;
  if (!state.heal || state.heal.idx !== idx) state.heal = {idx, n: 0};
  if (state.heal.n >= limit) return false;
  state.heal.n++;
  return true;
}

// Что видел скрипт: rows - [{left, date}]
function mhRawDiag(rows, needText, date) {
  const shown = rows.slice(0, 12).map(r => `${r.left == null ? "?" : r.left}${r.date ? " (" + r.date + ")" : ""}`).join(", ");
  const same = rows.filter(r => !r.date || r.date === date).length;
  return `Скрипт видел записей: ${rows.length}` + (date ? `, за ${date}: ${same}` : "") +
    (rows.length ? `. Остатки: ${shown}${rows.length > 12 ? "…" : ""}` : "") + `. Нужно: ${needText} кг.`;
}
