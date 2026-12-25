// Тесты очереди: «▶ Продолжить» после ручного исправления и подпись кнопки запуска. Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ctx = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname, "..", "extension", "queue_logic.js"), "utf8"), ctx);
const plain = x => (x !== null && typeof x === "object" ? JSON.parse(JSON.stringify(x)) : x);
const L = Object.fromEntries(Object.keys(ctx).filter(k => typeof ctx[k] === "function").map(k => [k, (...a) => plain(ctx[k](...a))]));

const T0 = 1700000000000;
const ITEMS = [{part: "fresh", label: "Бригада № 5", day: "2026-12-10"}, {part: "fresh", label: "Частник", day: "2026-12-10"}];
const filling = () => L.mhqStartedFill(L.mhqOnCreated(L.mhqNewState({}, ITEMS, {}, T0), "777", T0 + 1), T0 + 2);

test("пауза на заполнении: «Продолжить» снимает флаг, и автозаполнение запустится заново", () => {
  const paused = L.mhqPause(filling(), "в шаблоне нет нужной продукции", T0 + 3);
  assert.equal(paused.fillStarted, true);                           // из-за этого флага шаг раньше молча ничего не делал
  const st = L.mhqResume(paused, T0 + 4);
  assert.equal(st.paused, ""); assert.equal(st.fillStarted, false); assert.equal(st.stage, "fill"); assert.equal(st.idx, 0);
  assert.equal(st.items[0].pk, "777"); assert.equal(st.items[0].status, "running");
});

test("«Продолжить» сбрасывает счётчик нажатий «Создать транзакцию»", () => {
  const st = L.mhqResume(Object.assign({}, L.mhqNewState({}, ITEMS, {}, T0), {stage: "create", createTries: 3, paused: "кнопку нажимали несколько раз"}), T0 + 1);
  assert.equal(st.createTries, 0); assert.equal(st.paused, "");
});

test("«Продолжить» не меняет состояние на месте", () => {
  const st = L.mhqPause(filling(), "x", T0 + 3);
  const copy = JSON.stringify(st);
  L.mhqResume(st, T0 + 4);
  assert.equal(JSON.stringify(st), copy);
});

test("куда перейти после «Продолжить»", () => {
  const st = L.mhqResume(L.mhqPause(filling(), "x", T0 + 3), T0 + 4);
  assert.equal(L.mhqRetryTarget(st, "777", true), "");                                   // уже на нужной транзакции
  assert.equal(L.mhqRetryTarget(st, "", false), "/hs/operatorui?_action=showTransactionForm&transactionPk=777&pageList=&all=true");   // на списке или карточке
  assert.equal(L.mhqRetryTarget(st, "555", true), "/hs/operatorui?_action=showTransactionForm&transactionPk=777&pageList=&all=true");   // чужая транзакция
  assert.equal(L.mhqRetryTarget(Object.assign({}, st, {stage: "templates"}), "", false), "");
  assert.equal(L.mhqRetryTarget(L.mhqNewState({}, ITEMS, {}, T0), "", false), "");       // ещё нет номера транзакции
  assert.equal(L.mhqRetryTarget(null, "", false), "");
});

test("подпись кнопки запуска: зарезка или заморозка", () => {
  assert.equal(L.mhqStartLabel({mode_title: "Зарезка"}), "▶ Весь день: зарезка");
  assert.equal(L.mhqStartLabel({mode_title: "Заморозка"}), "▶ Весь день: заморозка");
  assert.equal(L.mhqStartLabel({mode_title: "  Заморозка "}), "▶ Весь день: заморозка");
  assert.equal(L.mhqStartLabel({}), "▶ Весь день");
  assert.equal(L.mhqStartLabel(null), "▶ Весь день");
});

test("адрес транзакции экранирует номер", () => {
  assert.equal(L.mhqTxUrl(""), "");
  assert.equal(L.mhqTxUrl("1&x=2"), "/hs/operatorui?_action=showTransactionForm&transactionPk=1%26x%3D2&pageList=&all=true");
});
