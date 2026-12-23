// Тесты error_watch.js: когда расширение подаёт звуковой сигнал об ошибке, а когда молчит.
// Запуск: node --test tests_js/   (из корня проекта; Node 18 и новее)
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(path.join(__dirname, "..", "extension", "error_watch.js"), "utf8");

class Node_ {
  constructor(classes = "", text = "", kids = [], id = "") {
    this.nodeType = 1;
    this.cl = classes.split(" ").filter(Boolean);
    this.text = text;
    this.kids = kids;
    this.id = id;
    this.parent = null;
    kids.forEach(k => { k.parent = this; });
    this.classList = {contains: c => this.cl.includes(c)};
  }
  get textContent() { return this.text; }
  get parentElement() { return this.parent; }
  querySelectorAll() { const out = []; const walk = n => n.kids.forEach(k => { out.push(k); walk(k); }); walk(this); return out; }
  closest(sel) { for (let n = this; n; n = n.parent) if (sel === "#body" && n.id === "body") return n; return null; }
}

// Окружение страницы: sessionStorage, часы, MutationObserver, фоновый запрос звука.
function setup(initial = {}) {
  const store = {...initial};
  const env = {clock: 1_000_000, sounds: [], observers: [], timers: [], store};
  const root = {};
  const host = {shadowRoot: root};
  env.body = {children: [host]};
  env.root = root;
  const ctx = vm.createContext({
    sessionStorage: {
      getItem: k => (k in store ? store[k] : null),
      setItem: (k, v) => { store[k] = String(v); },
      removeItem: k => { delete store[k]; },
    },
    Date: {now: () => env.clock},
    Element: Node_,
    MutationObserver: class { constructor(cb) { this.cb = cb; env.observers.push(this); } observe(target) { this.target = target; } },
    document: {body: env.body, addEventListener() {}},
    setTimeout: (fn, ms) => { env.timers.push({fn, ms}); return env.timers.length; },
    ask: (type, payload) => { env.sounds.push(payload.kind); },
  });
  vm.runInContext(SOURCE + ";globalThis.__t={mhMarkRun,mhEndRun,mhBeep,mhRunActive}", ctx);
  env.t = ctx.__t;
  env.fire = (node, observerIndex = 0) => env.observers[observerIndex].cb([{addedNodes: [node]}]);
  env.panelObserver = () => env.observers.find(o => o.target === root);
  env.add = node => env.panelObserver().cb([{addedNodes: [node]}]);
  return env;
}

test("без запущенного прогона ошибки молчат", () => {
  const env = setup();
  env.add(new Node_("xhead error", "✖ ошибка"));
  assert.deepEqual(env.sounds, []);
});

test("во время прогона ошибка даёт сигнал «error»", () => {
  const env = setup();
  env.t.mhMarkRun();
  env.add(new Node_("xhead error", "✖ Окно упаковки не открылось"));
  assert.deepEqual(env.sounds, ["error"]);
});

test("второй сигнал в пределах 4 секунд подавляется, через 4 секунды играет снова", () => {
  const env = setup();
  env.t.mhMarkRun();
  env.add(new Node_("xhead error", "✖ раз"));
  env.clock += 3999;
  env.add(new Node_("xhead error", "✖ два"));
  assert.equal(env.sounds.length, 1);
  env.clock += 2;
  env.add(new Node_("xhead error", "✖ три"));
  assert.equal(env.sounds.length, 2);
});

test("результаты проверки (#body) не считаются ошибкой остановки: их разбирает «Весь день»", () => {
  const env = setup();
  env.t.mhMarkRun();
  const inner = new Node_("line error", "✖ ошибка проверки");
  env.add(new Node_("", "", [inner], "body"));
  assert.deepEqual(env.sounds, []);
});

test("обычное предупреждение молчит, остановка с ⏸ и «выберите вручную» даёт сигнал", () => {
  const env = setup();
  env.t.mhMarkRun();
  env.add(new Node_("xhead warn", "Нет в акте, удаляю строку (3 из 20): Язык"));
  assert.deepEqual(env.sounds, []);
  env.add(new Node_("xhead warn", "⏸ Карточка «Язык» не сохранена"));
  assert.deepEqual(env.sounds, ["error"]);
  env.clock += 5000;
  env.add(new Node_("xhead warn", "Продукция не найдена, выберите вручную"));
  assert.deepEqual(env.sounds, ["error", "error"]);
});

test("ручная остановка пользователем молчит", () => {
  const env = setup();
  env.t.mhMarkRun();
  env.add(new Node_("xhead warn", "Остановлено. Очередь сброшена."));
  assert.deepEqual(env.sounds, []);
});

test("после окончания прогона сигналов нет", () => {
  const env = setup();
  env.t.mhMarkRun();
  env.t.mhEndRun();
  env.add(new Node_("xhead error", "✖ поздно"));
  assert.deepEqual(env.sounds, []);
});

test("прогон считается активным 15 минут", () => {
  const env = setup();
  env.t.mhMarkRun();
  env.clock += 15 * 60 * 1000 - 1;
  assert.equal(env.t.mhRunActive(), true);
  env.clock += 2;
  assert.equal(env.t.mhRunActive(), false);
});

test("страница с ключом очереди сама помечает прогон активным", () => {
  const env = setup({mh_day: "{}"});
  assert.equal(env.t.mhRunActive(), true);
});

test("текстовый узел проверяется по родительскому элементу", () => {
  const env = setup();
  env.t.mhMarkRun();
  const parent = new Node_("xhead error", "✖ ошибка");
  env.panelObserver().cb([{addedNodes: [{nodeType: 3, parentElement: parent}]}]);
  assert.deepEqual(env.sounds, ["error"]);
});

test("зависшая автоочередь: сигнал через 2 минуты, если ключ очереди ещё на месте", () => {
  const env = setup({mh_fill_queue: "{}"});
  const timer = env.timers.find(t => t.ms === 120000);
  assert.ok(timer, "таймер на 2 минуты не создан");
  timer.fn();
  assert.deepEqual(env.sounds, ["error"]);
});

test("очередь завершилась до таймера: сигнала нет", () => {
  const env = setup({mh_fill_queue: "{}"});
  const timer = env.timers.find(t => t.ms === 120000);
  delete env.store.mh_fill_queue;
  timer.fn();
  assert.deepEqual(env.sounds, []);
});

test("без автоочереди таймер зависания не создаётся", () => {
  const env = setup({mh_day: "{}"});
  assert.equal(env.timers.length, 0);
});

test("панель, добавленная позже, тоже отслеживается", () => {
  const env = setup();
  env.t.mhMarkRun();
  const lateRoot = {};
  const before = env.observers.length;
  const bodyObserver = env.observers.find(o => o.target === env.body);
  bodyObserver.cb([{addedNodes: [{shadowRoot: lateRoot}]}]);
  assert.equal(env.observers.length, before + 1);
  const late = env.observers[env.observers.length - 1];
  assert.equal(late.target, lateRoot);
  late.cb([{addedNodes: [new Node_("xhead error", "✖ в новой панели")]}]);
  assert.deepEqual(env.sounds, ["error"]);
});
