// Тесты offscreen.js: свой звук с адреса сервиса, иначе встроенный. Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

global.setTimeout = () => 0;            // таймер остановки звука не задерживает тесты
const played = [], fetched = [];
let fetchImpl = async () => ({ok: false});
global.fetch = (url, opts) => { fetched.push(url); return fetchImpl(url, opts); };
global.Audio = class { constructor(src) { this.src = src; this.volume = 1; } play() { played.push(this.src); return Promise.resolve(); } pause() {} addEventListener() {} };
global.URL.createObjectURL = blob => "blob:" + (blob.tag || "builtin");
const off = require(path.join(__dirname, "..", "extension", "offscreen.js"));
const reset = impl => { played.length = 0; fetched.length = 0; fetchImpl = impl; };
const blobOf = tag => ({tag, size: 1});

test("звук с адреса сервиса играет без обращения к файлам расширения", async () => {
  reset(async url => ({ok: true, blob: async () => blobOf("server")}));
  await off.play("done", "http://localhost:8000/api/sound/done?v=5");
  assert.deepEqual(fetched, ["http://localhost:8000/api/sound/done?v=5"]);
  assert.deepEqual(played, ["blob:server"]);
});

test("сервис не отвечает или файла нет: играет встроенный сигнал", async () => {
  for (const impl of [async () => { throw new Error("нет связи"); }, async () => ({ok: false})]) {
    reset(impl);
    await off.play("error", "http://localhost:8000/api/sound/error?v=1");
    assert.equal(played.length, 1);
    assert.equal(played[0], "blob:builtin");
  }
});

test("адреса нет: играет встроенный сигнал, файлы расширения не ищутся", async () => {
  reset(async () => ({ok: true, blob: async () => blobOf("own")}));
  await off.play("done", "");
  assert.deepEqual(fetched, []);
  assert.deepEqual(played, ["blob:builtin"]);
  assert.equal(off.loadCustom, undefined);
});

test("звук с сервиса не воспроизводится: играет встроенный, а не молчит", async () => {
  reset(async () => ({ok: true, blob: async () => blobOf("broken")}));
  const orig = global.Audio;
  global.Audio = class extends orig { play() { if (this.src === "blob:broken") return Promise.reject(new Error("формат")); return super.play(); } };
  try {
    await off.play("done", "http://localhost:8000/api/sound/done?v=2");
  } finally { global.Audio = orig; }
  assert.deepEqual(played, ["blob:builtin"]);
});
