// Тесты offscreen.js: свой звук приходит от фоновой страницы готовым (data:), иначе встроенный; причина перехода уходит в журнал. Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

global.setTimeout = () => 0;            // таймер остановки звука не задерживает тесты
const played = [], notes = [], fetched = [];
global.fetch = url => { fetched.push(url); return Promise.reject(new Error("сеть скрытой странице не нужна")); };
global.chrome = {runtime: {sendMessage: m => { notes.push(m); return Promise.resolve(); }}};
global.Audio = class { constructor(src) { this.src = src; this.volume = 1; } play() { played.push(this.src); return Promise.resolve(); } pause() {} addEventListener() {} };
global.URL.createObjectURL = () => "blob:builtin";
const off = require(path.join(__dirname, "..", "extension", "offscreen.js"));
const reset = () => { played.length = 0; notes.length = 0; fetched.length = 0; };

test("свой звук играет из готового адреса data: без обращения к сети", async () => {
  reset();
  await off.play("done", "data:audio/mpeg;base64,AAAA");
  assert.deepEqual(played, ["data:audio/mpeg;base64,AAAA"]);
  assert.deepEqual(fetched, []);
  assert.deepEqual(notes, []);
});

test("звука нет: играет встроенный сигнал, файлы расширения и сеть не трогаются", async () => {
  reset();
  await off.play("error", "");
  assert.deepEqual(played, ["blob:builtin"]);
  assert.deepEqual(fetched, []);
  assert.equal(off.loadCustom, undefined);
});

test("свой звук не воспроизводится: играет встроенный, а причина уходит в журнал", async () => {
  reset();
  const orig = global.Audio;
  global.Audio = class extends orig { play() { if (this.src.startsWith("data:")) return Promise.reject(new Error("формат")); return super.play(); } };
  try {
    await off.play("done", "data:audio/mp4;base64,BBBB");
  } finally { global.Audio = orig; }
  assert.deepEqual(played, ["blob:builtin"]);
  assert.equal(notes.length, 1);
  assert.equal(notes[0].type, "sound_note");
  assert.equal(notes[0].kind, "done");
  assert.match(notes[0].why, /формат/);
});
