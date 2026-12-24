// Тесты weight_logic.js: когда вписывать живой вес на странице добавления сырья, а когда оставить ввод человеку.
// Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "extension", "weight_logic.js"), "utf8") + "\nglobalThis.__c = {MHW_WAIT_HEADS_MS};";
const ctx = vm.createContext({});
vm.runInContext(SOURCE, ctx);
const plain = x => (x !== null && typeof x === "object" ? JSON.parse(JSON.stringify(x)) : x);
const L = Object.fromEntries(Object.keys(ctx).filter(k => typeof ctx[k] === "function").map(k => [k, (...a) => plain(ctx[k](...a))]));
const WAIT = ctx.__c.MHW_WAIT_HEADS_MS;

const R = {tx: "13185703320", heads: 13, weight: 3333.5, owner: "Тэсида К. Д.", stage: "opened"};
const page = o => Object.assign({tx: "13185703320", field: "", heads: "13", waitedMs: 0, doneTx: null}, o || {});

test("числа из полей формы: пробелы, запятая, пусто", () => {
  assert.equal(L.mhwNum("3 333,5"), 3333.5);
  assert.equal(L.mhwNum("13"), 13);
  assert.equal(L.mhwNum("1\u00a0234"), 1234);
  assert.equal(L.mhwNum(""), null);
  assert.equal(L.mhwNum("  "), null);
  assert.equal(L.mhwNum("abc"), null);
  assert.equal(L.mhwNum(null), null);
});

test("всё готово: вес вписывается, как есть (точка, без пробелов)", () => {
  assert.deepEqual(L.mhwDecide(R, page()), {action: "fill", value: "3333.5"});
  assert.deepEqual(L.mhwDecide(Object.assign({}, R, {weight: 3333}), page()), {action: "fill", value: "3333"});
});

test("записи журнала ещё не выбрано: ждём", () => {
  assert.deepEqual(L.mhwDecide(R, page({field: null, heads: null})), {action: "wait"});
});

test("веса на /plan нет: ввод вручную, ждать выбора записи не нужно", () => {
  for (const w of [null, undefined]) {
    const d = L.mhwDecide(Object.assign({}, R, {weight: w}), page({field: null}));
    assert.equal(d.action, "manual"); assert.match(d.reason, /не введён на странице \/plan/);
  }
});

test("вес 0 - это не «нет веса»: не вписываем молча, а передаём как есть", () => {
  assert.deepEqual(L.mhwDecide(Object.assign({}, R, {weight: 0}), page()), {action: "fill", value: "0"});
});

test("в поле уже есть вес: не затираем", () => {
  assert.deepEqual(L.mhwDecide(R, page({field: "3333,5"})), {action: "skip"});
  const d = L.mhwDecide(R, page({field: "3000"}));
  assert.equal(d.action, "manual"); assert.match(d.reason, /уже указан вес 3000 кг, по плану 3333,5 кг/);
});

test("число голов в форме ещё не то: ждём, потом ввод вручную", () => {
  assert.deepEqual(L.mhwDecide(R, page({heads: "20", waitedMs: 1000})), {action: "wait"});
  const d = L.mhwDecide(R, page({heads: "20", waitedMs: WAIT}));
  assert.equal(d.action, "manual"); assert.match(d.reason, /в форме \(20\) не совпадает с актом \(13\)/);
  assert.match(L.mhwDecide(R, page({heads: "", waitedMs: WAIT})).reason, /\(нет\)/);
});

test("голов по акту нет: сверку пропускаем", () => {
  assert.deepEqual(L.mhwDecide(Object.assign({}, R, {heads: null}), page({heads: "7"})), {action: "fill", value: "3333.5"});
});

test("чужая транзакция и уже сделанная страница: молча пропускаем", () => {
  assert.deepEqual(L.mhwDecide(R, page({tx: "999"})), {action: "skip"});
  assert.deepEqual(L.mhwDecide(R, page({doneTx: "13185703320"})), {action: "skip"});
  assert.deepEqual(L.mhwDecide(R, page({doneTx: "111"})), {action: "fill", value: "3333.5"});
  assert.deepEqual(L.mhwDecide(null, page()), {action: "skip"});
});

test("кнопка «Сохранить» отличается от «Сохранить и добавить еще»", () => {
  const b = [{onclick: 'submitVetDocument("addNextVetDocument")'}, {onclick: 'submitVetDocument("addVetDocument")'}, {onclick: "window.location.href='x'"}];
  assert.equal(L.mhwSaveButtonIndex(b), 1);
  assert.equal(L.mhwSaveButtonIndex([{onclick: "submitVetDocument('addVetDocument')"}]), 0);
  assert.equal(L.mhwSaveButtonIndex([{onclick: 'submitVetDocument("addNextVetDocument")'}]), -1);
  assert.equal(L.mhwSaveButtonIndex([]), -1);
  assert.equal(L.mhwSaveButtonIndex([{}]), -1);
});

test("ошибки формы без повторов и пустых", () => {
  assert.deepEqual(L.mhwErrors(["", "  поле обязательно\u00a0для заполнения ", "поле обязательно для заполнения", null, "некорректное значение"]),
    ["поле обязательно для заполнения", "некорректное значение"]);
  assert.deepEqual(L.mhwErrors(null), []);
});
