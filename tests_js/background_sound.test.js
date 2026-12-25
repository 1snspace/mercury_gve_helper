// Тесты звука в background.js: свой файл забирает фоновая страница и отдаёт скрытой готовым адресом data:. Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function load(fetchImpl) {
  const sent = [], warns = [];
  const ctx = {
    importScripts() {}, console: {warn: m => warns.push(m), log() {}}, setTimeout, btoa: s => Buffer.from(s, "binary").toString("base64"),
    Uint8Array, JSON, Date, Promise, String, Math, URL,
    fetch: fetchImpl,
    chrome: {
      runtime: {getManifest: () => ({version: "t"}), getURL: p => "chrome-extension://x/" + p, getContexts: async () => [{}],
        sendMessage: m => { sent.push(m); return Promise.resolve(); }, onMessage: {addListener() {}}},
      offscreen: {createDocument: async () => {}}
    }
  };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(__dirname, "..", "extension", "background.js"), "utf8") + "\n;this.playSound = playSound;", ctx);
  return {play: ctx.playSound, sent, warns};
}
const json = o => ({ok: true, status: 200, text: async () => JSON.stringify(o)});

test("загруженный в настройках звук уходит скрытой странице готовым адресом data:", async () => {
  const urls = [];
  const bytes = Buffer.from("ID3 тест");
  const {play, sent, warns} = load(async url => {
    urls.push(url);
    if (url.includes("/api/settings")) return json({sound: true});
    if (url.includes("/api/appearance")) return json({sounds: {done: {v: 7}}});
    return {ok: true, status: 200, headers: {get: () => "audio/mpeg"}, arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length)};
  });
  const r = await play("done");
  assert.equal(r.own, true);
  assert.ok(urls.includes("http://localhost:8000/api/sound/done?v=7"));
  assert.equal(sent.length, 1);
  assert.equal(sent[0].target, "offscreen");
  assert.equal(sent[0].src, "data:audio/mpeg;base64," + bytes.toString("base64"));
  assert.deepEqual(warns, []);
});

test("свой звук не загружен или сервис не отдал файл: причина в журнале, скрытая страница играет встроенный", async () => {
  for (const impl of [
    async url => url.includes("/api/appearance") ? json({sounds: {}}) : json({sound: true}),
    async url => url.includes("/api/sound/") ? {ok: false, status: 404} : url.includes("/api/appearance") ? json({sounds: {error: {v: 1}}}) : json({})
  ]) {
    const {play, sent, warns} = load(impl);
    const r = await play("error");
    assert.equal(r.own, false);
    assert.equal(sent[0].src, "");
    assert.equal(warns.length, 1);
    assert.match(warns[0], /error/);
  }
});

test("звук выключен кнопкой «Звук»: ничего не играет", async () => {
  const {play, sent} = load(async () => json({sound: false}));
  const r = await play("done");
  assert.equal(r.muted, true);
  assert.equal(sent.length, 0);
});
