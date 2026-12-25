importScripts("menu.js");
const API = "http://localhost:8000";

async function call(path, opts) {
  const r = await fetch(API + path, opts);
  const text = await r.text();
  try { return JSON.parse(text); }
  catch (e) { return {error: "Ответ сервиса не разобран (код " + r.status + "): " + text.slice(0, 200)}; }
}
const post = body => ({method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
const unwrap = r => (r && r.ok && r.data) ? r.data : r;

// ---- звуковой сигнал: звук играет скрытая страница offscreen.html (работает и без нажатия кнопки на странице) ----
async function ensureOffscreen() {
  const url = chrome.runtime.getURL("offscreen.html");
  try {
    if (chrome.runtime.getContexts) {
      const ctx = await chrome.runtime.getContexts({contextTypes: ["OFFSCREEN_DOCUMENT"], documentUrls: [url]});
      if (ctx.length) return;
    }
  } catch (e) {}
  try {
    await chrome.offscreen.createDocument({url: "offscreen.html", reasons: ["AUDIO_PLAYBACK"],
      justification: "Звуковой сигнал о завершении или ошибке заполнения транзакции"});
  } catch (e) {
    if (!/single offscreen|already exists/i.test(String(e))) throw e;
  }
}
async function playSound(kind) {
  // Включено ли звучание, решает кнопка «Звук» на странице сервиса (/admin); если сервис недоступен, звук включён
  try {
    const st = await call("/api/settings", {cache: "no-store", headers: {"X-Ext": "1"}});
    if (st && st.sound === false) return {ok: true, muted: true};
  } catch (e) {}
  // Свой звук из «Настройки → Оформление»: сервис знает, загружен ли файл, расширение играет его по адресу сервиса
  let url = "";
  try {
    const ap = await call("/api/appearance", {cache: "no-store"});
    const own = ap && ap.sounds && ap.sounds[kind];
    if (own) url = API + "/api/sound/" + kind + "?v=" + own.v;
  } catch (e) {}
  await ensureOffscreen();
  chrome.runtime.sendMessage({target: "offscreen", kind, url}).catch(() => {});
  return {ok: true};
}

// ---- сообщаем сервису версию расширения (для напоминаний на странице сервиса) ----
const EXT_VERSION = chrome.runtime.getManifest().version;
let lastHello = 0;
function hello() {
  if (Date.now() - lastHello < 60000) return;
  lastHello = Date.now();
  call("/api/ext_hello", post({version: EXT_VERSION})).catch(() => {});
}
hello();

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.target === "offscreen") return;
  hello();
  const routes = {
    sound: async () => playSound(msg.kind),
    raw_freeze_plan: async () => unwrap(await call("/api/raw_freeze_plan", post(msg.data))),
    raw_freeze_match: async () => unwrap(await call("/api/raw_freeze_match", post(msg.data))),
    raw_plan: async () => unwrap(await call("/api/raw_plan", post(msg.data))),
    check: async () => unwrap(await call("/api/check_card", post(msg.card))),
    check_template: async () => unwrap(await call("/api/check_template", post(msg.data))),
    template_extras: async () => unwrap(await call("/api/template_extras", post(msg.data))),
    expected: async () => unwrap(await call("/api/expected", post(msg.card))),
    mark_act: async () => unwrap(await call("/admin/api/mark-act", post(msg.data))),
    plan_done: async () => unwrap(await call("/api/plan_done", post(msg.data))),
    plan_queue: async () => unwrap(await call("/api/plan_queue")),
    acts: async () => unwrap(await call("/api/acts"))
  };
  if (routes[msg.type]) {
    routes[msg.type]().then(sendResponse).catch(e => sendResponse({error: "Сервис недоступен: " + e}));
    return true;
  }
});
