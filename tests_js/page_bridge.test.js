// Тесты page_bridge.js: нажатие на ссылку javascript:функция(...) из скрипта расширения вызывает функцию страницы с теми же аргументами.
// Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "extension", "page_bridge.js"), "utf8");

function setup() {
  const calls = [], warns = [];
  let handler = null;
  const win = {
    addEventListener: (type, fn) => { if (type === "click") handler = fn; },
    openAddBlock: (...a) => calls.push(["openAddBlock", ...a]),
    addMarking: (...a) => calls.push(["addMarking", ...a]),
    onEnterMenu: (...a) => calls.push(["onEnterMenu", ...a]),
    evil: (...a) => calls.push(["evil", ...a])
  };
  vm.runInContext(SOURCE, vm.createContext({window: win, console: {warn: m => warns.push(String(m))}}));
  const click = (href, opts) => {
    const o = Object.assign({trusted: false, onclick: false}, opts);
    let prevented = false;
    const a = {hasAttribute: n => n === "onclick" && o.onclick, getAttribute: () => href};
    handler({isTrusted: o.trusted, target: {closest: () => (href === null ? null : a)}, preventDefault: () => { prevented = true; }});
    return prevented;
  };
  return {calls, warns, click, win};
}

test("меню «Транзакции»: onEnterMenu(false, 3, true) вызывается с теми же аргументами", () => {
  const b = setup();
  assert.equal(b.click("javascript:onEnterMenu(false, 3, true);"), true);
  assert.deepEqual(b.calls, [["onEnterMenu", false, 3, true]]);
});

test("пустая строка в аргументах: onEnterMenu(true, \"\", true)", () => {
  const b = setup();
  b.click('javascript:onEnterMenu(true, "", true);');
  b.click("javascript:onEnterMenu(false, '', true)");
  assert.deepEqual(b.calls, [["onEnterMenu", true, "", true], ["onEnterMenu", false, "", true]]);
});

test("прежние ссылки без аргументов работают как раньше", () => {
  const b = setup();
  b.click("javascript:openAddBlock();");
  b.click("javascript:addMarking()");
  assert.deepEqual(b.calls, [["openAddBlock"], ["addMarking"]]);
});

test("функции не из списка не вызываются и нажатие не перехватывается", () => {
  const b = setup();
  assert.equal(b.click("javascript:evil(1);"), false);
  assert.equal(b.click("javascript:alert(1)"), false);
  assert.deepEqual(b.calls, []);
});

test("сложные аргументы не принимаются: ни вызова, ни перехвата", () => {
  const b = setup();
  for (const href of ["javascript:onEnterMenu(document.cookie)", "javascript:onEnterMenu(a.b, 1)", "javascript:onEnterMenu(f(1))", "javascript:onEnterMenu(false, 3 + 1)"]) {
    assert.equal(b.click(href), false, href);
  }
  assert.deepEqual(b.calls, []);
});

test("настоящие нажатия, ссылки с onclick и обычные адреса не трогаются", () => {
  const b = setup();
  assert.equal(b.click("javascript:onEnterMenu(false, 3, true);", {trusted: true}), false);
  assert.equal(b.click("javascript:onEnterMenu(false, 3, true);", {onclick: true}), false);
  assert.equal(b.click("https://mercury.vetrf.ru/hs/operatorui?_action=home"), false);
  assert.equal(b.click(null), false);
  assert.deepEqual(b.calls, []);
});

test("функции нет на странице: предупреждение, а не ошибка", () => {
  const b = setup();
  delete b.win.onEnterMenu;
  assert.equal(b.click("javascript:onEnterMenu(false, 3, true);"), true);
  assert.match(b.warns[0], /не найдена/);
});

test("ошибка внутри функции страницы не ломает расширение", () => {
  const b = setup();
  b.win.onEnterMenu = () => { throw new Error("boom"); };
  assert.doesNotThrow(() => b.click("javascript:onEnterMenu(true, \"\", true);"));
  assert.match(b.warns[0], /завершилась ошибкой/);
});

test("повторное подключение не вешает второй обработчик", () => {
  const calls = [];
  const win = {addEventListener: () => calls.push(1), onEnterMenu() {}};
  const ctx = vm.createContext({window: win, console});
  vm.runInContext(SOURCE, ctx); vm.runInContext(SOURCE, ctx);
  assert.equal(calls.length, 1);
});
