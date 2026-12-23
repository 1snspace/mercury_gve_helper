// Тесты raw_logic.js: устойчивость добавления сырья (список записей журнала, клики по строкам, автоповтор).
// Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const EXT = path.join(__dirname, "..", "extension");
const SOURCE = fs.readFileSync(path.join(EXT, "raw_logic.js"), "utf8");

// Окружение: управляемые часы; sleep двигает время и даёт сценарию «сработать»
function load(onSleep) {
  const env = {clock: 0, sleeps: []};
  const ctx = vm.createContext({
    Date: {now: () => env.clock},
    sleep: async ms => { env.clock += ms; env.sleeps.push(ms); if (onSleep) onSleep(env); },
    mhClean: s => String(s || "").replace(/\s+/g, " ").trim(),
  });
  vm.runInContext(SOURCE + ";globalThis.__L={mhRawRows,mhRawSignature,mhRawLooksFiltered,mhRawStableTable,mhRawFindRow,mhRawOpenRow,mhRawHeal,mhRawDiag,MH_RAW_HEAL_MAX}", ctx);
  env.L = ctx.__L;
  return env;
}

const tr = (id, date, extra = {}) => ({
  clicks: 0, click() { this.clicks++; if (extra.onClick) extra.onClick(); },
  getAttribute: n => (n === "onclick" ? (id == null ? "" : `chooseTraffic(${id})`) : null),
  querySelectorAll: () => [{textContent: "Оленина"}, {textContent: "12 кг"}, {textContent: date ? `Выработана ${date}` : ""}],
});
const table = (...rows) => ({rows, querySelectorAll: sel => (sel === "tr.active" ? rows : [])});
const plain = x => JSON.parse(JSON.stringify(x));

test("строки списка: номер записи и дата; строки без chooseTraffic пропускаются", () => {
  const {L} = load();
  const rows = L.mhRawRows(table(tr(101, "10.12.2026"), tr(null, "10.12.2026"), tr(102, "")));
  assert.deepEqual(plain(rows), [{id: "101", date: "10.12.2026"}, {id: "102", date: ""}]);
});

test("подпись списка и проверка «похож на результат поиска»", () => {
  const {L} = load();
  assert.equal(L.mhRawSignature([{id: "1"}, {id: "7"}]), "1,7");
  assert.equal(L.mhRawLooksFiltered([{date: "10.12.2026"}, {date: ""}], "10.12.2026"), true);
  assert.equal(L.mhRawLooksFiltered([{date: "10.12.2026"}, {date: "09.12.2026"}], "10.12.2026"), false);
  assert.equal(L.mhRawLooksFiltered([{date: "09.12.2026"}], ""), true);            // поиск без даты: проверять нечего
  assert.equal(L.mhRawLooksFiltered([], "10.12.2026"), true);
});

test("устойчивый список: возвращается после паузы без изменений", async () => {
  const tbl = table(tr(1, "10.12.2026"), tr(2, "10.12.2026"));
  const env = load();
  const got = await env.L.mhRawStableTable(() => tbl, {expectDate: "10.12.2026"});
  assert.equal(got, tbl);
  assert.ok(env.clock >= 700 && env.clock < 1500, "ждали около 0,7 с тишины, а не дольше: " + env.clock);
});

test("пока Меркурий подменяет список, ждём: берём уже последнюю, отфильтрованную таблицу", async () => {
  const unfiltered = table(tr(1, "01.12.2026"), tr(2, "02.12.2026"), tr(3, "10.12.2026"));
  const filtered = table(tr(3, "10.12.2026"));
  let current = unfiltered;
  const env = load(e => { if (e.clock >= 1000) current = filtered; });          // через секунду Меркурий дорисовал результат поиска
  const got = await env.L.mhRawStableTable(() => current, {expectDate: "10.12.2026"});
  assert.equal(got, filtered);
});

test("таблица, которая никак не успокаивается, не вешает скрипт: через maxMs берётся то, что есть", async () => {
  let n = 0;
  const env = load();
  const got = await env.L.mhRawStableTable(() => table(tr(++n, "10.12.2026")), {maxMs: 2000});
  assert.ok(got);
  assert.ok(env.clock <= 2200);
});

test("пока таблицы нет, ждём и не падаем", async () => {
  const tbl = table(tr(5, ""));
  let current = null;
  const env = load(e => { if (e.clock >= 450) current = tbl; });
  assert.equal(await env.L.mhRawStableTable(() => current, {}), tbl);
});

test("строка находится по точному номеру записи: 12 не путается с 123", () => {
  const {L} = load();
  const a = tr(123, ""), b = tr(12, "");
  const doc = {querySelectorAll: sel => (sel === "#list tr.active" ? [a, b] : [])};
  assert.equal(L.mhRawFindRow("12", doc, "#list"), b);
  assert.equal(L.mhRawFindRow("123", doc, "#list"), a);
  assert.equal(L.mhRawFindRow("999", doc, "#list"), null);
});

const deps = (over = {}) => {
  const calls = {page: [], waits: []};
  return {calls, d: Object.assign({
    findRow: () => null, runInPage: code => calls.page.push(code),
    waitFor: async (fn, ms) => { calls.waits.push(ms); return fn(); }, formReady: () => null}, over)};
};

test("форма открылась с первой попытки: один клик, страница не трогается", async () => {
  const {L} = load();
  const row = tr(5, "");
  const {d, calls} = deps({findRow: () => row, formReady: () => (row.clicks ? {ok: 1} : null)});
  assert.ok(await L.mhRawOpenRow("5", d));
  assert.equal(row.clicks, 1);
  assert.deepEqual(calls.page, []);
});

test("первый клик «в пустоту» (строка заменена): вторая попытка находит строку заново", async () => {
  const {L} = load();
  const stale = tr(5, ""), fresh = tr(5, "");
  let lookups = 0;
  const {d, calls} = deps({findRow: () => (++lookups === 1 ? stale : fresh), formReady: () => (fresh.clicks ? {ok: 1} : null)});
  assert.ok(await L.mhRawOpenRow("5", d));
  assert.equal(stale.clicks, 1);
  assert.equal(fresh.clicks, 1);
  assert.deepEqual(calls.page, []);
  assert.deepEqual(calls.waits, [6000, 5000]);
});

test("строки в списке нет: вызываем функцию страницы chooseTraffic напрямую", async () => {
  const {L} = load();
  let opened = false;
  const {d, calls} = deps({findRow: () => null, formReady: () => (opened ? {ok: 1} : null),
    runInPage: code => { calls.page.push(code); opened = true; }});
  assert.ok(await L.mhRawOpenRow("77", d));
  assert.deepEqual(calls.page, ["try { chooseTraffic(77); } catch (e) {}"]);
});

test("форма так и не открылась: ровно три попытки, последняя прямым вызовом, результат null", async () => {
  const {L} = load();
  const row = tr(5, "");
  const {d, calls} = deps({findRow: () => row});
  assert.equal(await L.mhRawOpenRow("5", d), null);
  assert.equal(row.clicks, 2);
  assert.equal(calls.page.length, 1);
  assert.deepEqual(calls.waits, [6000, 5000, 5000]);
});

test("автоповтор: не больше двух раз на позицию, счётчик сбрасывается на следующей", () => {
  const {L} = load();
  const st = {};
  assert.equal(L.MH_RAW_HEAL_MAX, 2);
  assert.equal(L.mhRawHeal(st, 0), true);
  assert.equal(L.mhRawHeal(st, 0), true);
  assert.equal(L.mhRawHeal(st, 0), false);
  assert.deepEqual(plain(st.heal), {idx: 0, n: 2});
  assert.equal(L.mhRawHeal(st, 1), true);                       // другая позиция - счёт заново
  assert.deepEqual(plain(st.heal), {idx: 1, n: 1});
  assert.equal(L.mhRawHeal({}, 0, 0), false);
});

test("сводка: что видел скрипт", () => {
  const {L} = load();
  const text = L.mhRawDiag([{left: 12.5, date: "10.12.2026"}, {left: null, date: "09.12.2026"}], "12,5", "10.12.2026");
  assert.equal(text, "Скрипт видел записей: 2, за 10.12.2026: 1. Остатки: 12.5 (10.12.2026), ? (09.12.2026). Нужно: 12,5 кг.");
  assert.equal(L.mhRawDiag([], "5", ""), "Скрипт видел записей: 0. Нужно: 5 кг.");
  const many = Array.from({length: 15}, (_, i) => ({left: i, date: ""}));
  assert.match(L.mhRawDiag(many, "1", ""), /…\. Нужно/);
});

test("template_cleanup.js вызывает только объявленные в raw_logic.js функции mhRaw*", () => {
  const used = new Set(fs.readFileSync(path.join(EXT, "template_cleanup.js"), "utf8").match(/\bmhRaw[A-Za-z]+/g) || []);
  const defined = new Set([...SOURCE.matchAll(/(?:function|const)\s+(mhRaw[A-Za-z]+)/g)].map(m => m[1]));
  assert.deepEqual([...used].filter(n => !defined.has(n)), []);
  assert.ok(used.size >= 5, "template_cleanup.js должен использовать raw_logic.js (применён ли raw_heal_patch.py?)");
});
