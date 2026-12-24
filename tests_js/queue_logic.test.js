// Тесты queue_logic.js: состояние очереди, поиск шаблона, поиск кнопки «Создать транзакцию», подсветка созданных транзакций.
// Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const EXT = path.join(__dirname, "..", "extension");
const SOURCE = fs.readFileSync(path.join(EXT, "queue_logic.js"), "utf8") + "\nglobalThis.__c = {MHQ_TTL, MHQ_LAST_TTL, MHQ_LIST_URL, MHQ_PARTS};";
const ctx = vm.createContext({});
vm.runInContext(SOURCE, ctx);
const plain = x => (x !== null && typeof x === "object" ? JSON.parse(JSON.stringify(x)) : x);
const L = Object.fromEntries(Object.keys(ctx).filter(k => typeof ctx[k] === "function").map(k => [k, (...a) => plain(ctx[k](...a))]));
const C = plain(ctx.__c);

const item = (n, part, extra) => Object.assign({point: "tazovsky", point_name: "Тазовский", day: "2026-12-16", owner: "o" + n, label: "Бригада № " + n,
  company: "СПК «Тазовский»", part, template: "шаблон " + part}, extra || {});
const ITEMS = [item(1, "food"), item(1, "nonfood"), item(2, "food"), item(2, "nonfood")];
const T0 = 1_000_000;

// ---------- состояние ----------
test("новая очередь: все транзакции ждут, начинаем с поиска шаблона", () => {
  const st = L.mhqNewState({point: "tazovsky"}, ITEMS, {}, T0);
  assert.equal(st.stage, "templates"); assert.equal(st.idx, 0); assert.equal(st.items.length, 4);
  assert.ok(st.items.every(i => i.status === "wait" && i.pk === ""));
  assert.equal(L.mhqTotal(st), 4);
  assert.equal(L.mhqCurrent(st).part, "food");
});

test("проба: limit ограничивает очередь одной транзакцией", () => {
  let st = L.mhqNewState({}, ITEMS, {limit: 1}, T0);
  assert.equal(L.mhqTotal(st), 1);
  st = L.mhqOnDone(L.mhqOnCreated(st, "111", T0 + 1), T0 + 2);
  assert.equal(st.stage, "finish");
  assert.equal(L.mhqCurrent(st), null);
});

test("транзакция создана: запоминаем номер и переходим к «Весь день»", () => {
  const st = L.mhqOnCreated(L.mhqNewState({}, ITEMS, {}, T0), 13318495901, T0 + 5);
  assert.equal(st.stage, "fill"); assert.equal(st.items[0].pk, "13318495901"); assert.equal(st.items[0].status, "running");
  assert.equal(st.fillStarted, false); assert.equal(st.t, T0 + 5);
});

test("после «Весь день»: к следующему шаблону, а после последнего - завершение", () => {
  let st = L.mhqNewState({}, ITEMS.slice(0, 2), {}, T0);
  st = L.mhqOnDone(L.mhqOnCreated(st, "1", T0 + 1), T0 + 2);
  assert.equal(st.stage, "templates"); assert.equal(st.idx, 1); assert.equal(st.items[0].status, "done"); assert.equal(L.mhqCurrent(st).part, "nonfood");
  st = L.mhqOnDone(L.mhqOnCreated(st, "2", T0 + 3), T0 + 4);
  assert.equal(st.stage, "finish"); assert.equal(st.idx, 2); assert.deepEqual(st.items.map(i => i.status), ["done", "done"]);
});

test("состояние не изменяется на месте", () => {
  const st = L.mhqNewState({}, ITEMS, {}, T0);
  const copy = JSON.stringify(st);
  L.mhqOnCreated(st, "1", T0 + 1); L.mhqOnDone(st, T0 + 1); L.mhqPause(st, "x", T0 + 1);
  assert.equal(JSON.stringify(st), copy);
});

test("пауза и продолжение", () => {
  let st = L.mhqPause(L.mhqNewState({}, ITEMS, {}, T0), "шаблон не найден", T0 + 1);
  assert.equal(st.paused, "шаблон не найден");
  st = L.mhqResume(st, T0 + 2);
  assert.equal(st.paused, "");
  assert.equal(L.mhqPause(st, "", T0).paused, "остановлено");
});

test("очередь старше восьми часов считается брошенной", () => {
  const st = L.mhqNewState({}, ITEMS, {}, T0);
  assert.equal(L.mhqExpired(st, T0 + C.MHQ_TTL), false);
  assert.equal(L.mhqExpired(st, T0 + C.MHQ_TTL + 1), true);
  assert.equal(L.mhqExpired(null, T0), true);
});

test("текст прогресса", () => {
  let st = L.mhqNewState({}, ITEMS, {}, T0);
  assert.equal(L.mhqProgressText(st), "Транзакция 1 из 4: Заморозка пищевая · Бригада № 1 · 16.12.2026");
  st = L.mhqOnDone(L.mhqOnCreated(st, "1", T0), T0);
  assert.equal(L.mhqProgressText(st), "Транзакция 2 из 4: Заморозка непищевая · Бригада № 1 · 16.12.2026");
  st = L.mhqNewState({}, ITEMS.slice(0, 1), {}, T0);
  st = L.mhqOnDone(L.mhqOnCreated(st, "1", T0), T0);
  assert.equal(L.mhqProgressText(st), "Готово: 1 из 1");
});

// ---------- шаблон в списке ----------
const ROWS = [{name: "правильное пример", href: "a"}, {name: "заморозка пищ  2026 год", href: "b"}, {name: "свежее за 2026 год", href: "c"}];

test("шаблон находится по точному названию", () => {
  assert.equal(L.mhqFindTemplate(ROWS, "свежее за 2026 год").row.href, "c");
});

test("лишние пробелы и неразрывный пробел не мешают", () => {
  assert.equal(L.mhqFindTemplate(ROWS, "  заморозка пищ 2026\u00a0год ").row.href, "b");
});

test("похожее название - это другой шаблон: не найден", () => {
  const r = L.mhqFindTemplate(ROWS, "свежее за 2026");
  assert.equal(r.row, undefined); assert.match(r.error, /не найден/);
  assert.match(L.mhqFindTemplate(ROWS, "Свежее за 2026 год").error, /не найден/);        // регистр букв значим
});

test("два шаблона с одним названием - ошибка, а не выбор наугад", () => {
  const r = L.mhqFindTemplate([...ROWS, {name: "свежее за 2026 год", href: "d"}], "свежее за 2026 год");
  assert.match(r.error, /несколько \(2\)/);
});

test("пустое название шаблона - ошибка", () => {
  assert.match(L.mhqFindTemplate(ROWS, "  ").error, /не задано/);
  assert.match(L.mhqFindTemplate(ROWS, null).error, /не задано/);
});

// ---------- кнопка «Создать транзакцию» ----------
test("точное совпадение важнее похожих", () => {
  const c = [{text: "Добавить"}, {text: "Создать транзакцию по шаблону"}, {text: " Создать   транзакцию "}, {text: "Назад"}];
  assert.equal(L.mhqFindCreate(c), 2);
});

test("запасные варианты и отсутствие кнопки", () => {
  assert.equal(L.mhqFindCreate([{text: "Назад"}, {text: "Создать транзакцию по шаблону"}]), 1);
  assert.equal(L.mhqFindCreate([{text: "Назад"}, {text: "Добавить шаблон"}, {text: "Поиск"}]), -1);
  assert.equal(L.mhqFindCreate([{text: "Создать заявку"}]), 0);
  assert.equal(L.mhqFindCreate([]), -1);
});

// ---------- страницы списка ----------
test("следующая страница: ищется по подсказке и пропускает отключённую кнопку", () => {
  const b = [{title: "перейти на предыдущую страницу", disabled: true}, {title: "", disabled: false}, {title: "перейти на следующую страницу", disabled: false}];
  assert.equal(L.mhqNextPage(b), 2);
  b[2].disabled = true;
  assert.equal(L.mhqNextPage(b), -1);
});

// ---------- подсветка ----------
const DONE = L.mhqNewState({}, ITEMS, {}, T0);
function sessionWith(pks, doneCount) {
  let st = DONE;
  pks.forEach((pk, i) => { st = L.mhqOnCreated(st, pk, T0); if (i < doneCount) st = L.mhqOnDone(st, T0); });
  return st;
}

test("запоминаем только транзакции с номером; незавершённая помечается", () => {
  const st = sessionWith(["101", "102", "103"], 2);       // третья создана, но «Весь день» не закончен
  const last = L.mhqLast(st, T0);
  assert.deepEqual(last.items.map(i => [i.pk, i.ok]), [["101", true], ["102", true], ["103", false]]);
  assert.equal(last.items.length, 3);
});

test("цвет и подпись по части транзакции", () => {
  const last = L.mhqLast(sessionWith(["101", "102"], 2), T0);
  const h = L.mhqHighlights(last, ["tr999", "tr101", "tr102"]);
  assert.deepEqual(h.rows.map(r => [r.id, r.color]), [["tr101", C.MHQ_PARTS.food.color], ["tr102", C.MHQ_PARTS.nonfood.color]]);
  assert.equal(h.rows[0].text, "Заморозка пищевая · Бригада № 1 · 16.12.2026 · Тазовский (СПК «Тазовский»)");
  assert.deepEqual(h.missing, []);
});

test("цвета трёх частей различаются", () => {
  const colors = Object.values(C.MHQ_PARTS).map(p => p.color);
  assert.equal(new Set(colors).size, 3);
});

test("транзакция, которой нет в списке, попадает в «не найдены»; чужие строки не красятся", () => {
  const last = L.mhqLast(sessionWith(["101", "102"], 2), T0);
  const h = L.mhqHighlights(last, ["tr101", "tr555"]);
  assert.deepEqual(h.rows.map(r => r.id), ["tr101"]);
  assert.deepEqual(h.missing, ["102"]);
  assert.deepEqual(L.mhqHighlights(null, ["tr1"]), {rows: [], missing: []});
});

test("незавершённая транзакция подписана в списке", () => {
  const last = L.mhqLast(sessionWith(["101"], 0), T0);
  assert.match(L.mhqHighlights(last, ["tr101"]).rows[0].text, /НЕ ЗАВЕРШЕНА$/);
});

test("подпись: у Антипаюты и Гыды хозяйство в скобках не пишется", () => {
  const it = {part: "fresh", label: "Иванов", day: "2026-12-16", point: "antipauta", point_name: "Антипаюта", company: "ООО «Тазовские олени»"};
  assert.equal(L.mhqBadge(it), "Парное · Иванов · 16.12.2026 · Антипаюта");
});

test("легенда и срок хранения подсветки", () => {
  const last = L.mhqLast(sessionWith(["101"], 1), T0);
  assert.equal(L.mhqLegend(last).length, 1);
  assert.equal(L.mhqLastExpired(last, T0 + C.MHQ_LAST_TTL), false);
  assert.equal(L.mhqLastExpired(last, T0 + C.MHQ_LAST_TTL + 1), true);
  assert.equal(L.mhqLastExpired(null, T0), true);
});

test("адрес списка транзакций совпадает с пунктом меню «Транзакции»", () => {
  assert.equal(C.MHQ_LIST_URL, "/hs/operatorui?_action=listTransaction&formed=false&pageList=1&all=true&request=true&preview=true");
});

test("попытки создать транзакцию: считаются, сбрасываются после создания и после завершения", () => {
  let st = L.mhqNewState({}, ITEMS, {}, T0);
  assert.equal(st.createTries, 0);
  st = L.mhqCountCreateTry(L.mhqCountCreateTry(st, T0), T0);
  assert.equal(L.mhqTooManyTries(st), false);
  st = L.mhqCountCreateTry(st, T0);
  assert.equal(L.mhqTooManyTries(st), true);
  assert.equal(L.mhqOnCreated(st, "1", T0).createTries, 0);
  assert.equal(L.mhqOnDone(L.mhqOnCreated(st, "1", T0), T0).createTries, 0);
});

test("число строк на страницу списка шаблонов: по умолчанию 20, можно задать", () => {
  assert.equal(L.mhqNewState({}, ITEMS, {}, T0).rowsPerPage, 20);
  assert.equal(L.mhqNewState({}, ITEMS, {rowsPerPage: 50}, T0).rowsPerPage, 50);
});

test("«Весь день» нажат: флаг ставится один раз, переход между этапами снимает паузу", () => {
  let st = L.mhqOnCreated(L.mhqNewState({}, ITEMS, {}, T0), "7", T0);
  st = L.mhqStartedFill(st, T0 + 1);
  assert.equal(st.fillStarted, true);
  st = L.mhqToStage(L.mhqPause(st, "ошибка", T0 + 2), "templates", T0 + 3);
  assert.equal(st.stage, "templates"); assert.equal(st.paused, "");
});

test("значки состояния в списке очереди", () => {
  const st = L.mhqOnDone(L.mhqOnCreated(L.mhqNewState({}, ITEMS, {}, T0), "1", T0), T0);
  assert.deepEqual(st.items.map((it, i) => L.mhqMark(it, i === st.idx)), ["✔", "▶", "·", "·"]);
});

test("номер из адреса ссылки на транзакцию", () => {
  assert.equal(L.mhqPkFromUrl("https://mercury.vetrf.ru/hs/operatorui?_action=showTransactionForm&transactionPk=13297698100&pageList=1&input="), "13297698100");
  assert.equal(L.mhqPkFromUrl("operatorui?transactionPk=5"), "5");
  assert.equal(L.mhqPkFromUrl("operatorui?_action=listTransaction"), "");
  assert.equal(L.mhqPkFromUrl(null), "");
});

const H = ["Номер", "Дата создания", "Тип транзакции", "Статус", "Операции"];
test("список неотправленных: все строки с признаком «не отправлена»", () => {
  assert.equal(L.mhqIsUnsentList({headers: H, title: "", rows: [{unsent: true}, {unsent: true}]}), true);
});

test("список, который показывается при входе в «Транзакции» (те же столбцы), неотправленным не считается", () => {
  assert.equal(L.mhqIsUnsentList({headers: H, title: "Список неотправленных заявок", rows: [{unsent: false}, {unsent: false}]}), false);
  assert.equal(L.mhqIsUnsentList({headers: H, title: "", rows: [{unsent: true}, {unsent: false}]}), false);
});

test("пустой список: решает заголовок; без столбца «Статус» - не тот список", () => {
  assert.equal(L.mhqIsUnsentList({headers: H, title: "Список неотправленных заявок", rows: []}), true);
  assert.equal(L.mhqIsUnsentList({headers: H, title: "Список шаблонов транзакций", rows: []}), false);
  assert.equal(L.mhqIsUnsentList({headers: ["Название шаблона"], title: "неотправленных", rows: [{unsent: true}]}), false);
  assert.equal(L.mhqIsUnsentList(null), false);
});

test("живой вес в строке очереди: есть, нет, не нужен", () => {
  assert.deepEqual(L.mhqWeightNote({part: "fresh", live_weight: 3333.5}), {ok: true, text: "живой вес 3333,5 кг"});
  assert.deepEqual(L.mhqWeightNote({part: "fresh", live_weight: 3333}), {ok: true, text: "живой вес 3333 кг"});
  assert.equal(L.mhqWeightNote({part: "fresh", live_weight: null}).ok, false);
  assert.equal(L.mhqWeightNote({part: "fresh"}).ok, false);
  assert.equal(L.mhqWeightNote({part: "food", live_weight: null}), null);
  assert.equal(L.mhqWeightNote(null), null);
});
