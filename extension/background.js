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

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  const routes = {
    raw_freeze_plan: async () => unwrap(await call("/api/raw_freeze_plan", post(msg.data))),
    raw_freeze_match: async () => unwrap(await call("/api/raw_freeze_match", post(msg.data))),
    raw_plan: async () => unwrap(await call("/api/raw_plan", post(msg.data))),
    check: async () => unwrap(await call("/api/check_card", post(msg.card))),
    check_template: async () => unwrap(await call("/api/check_template", post(msg.data))),
    template_extras: async () => unwrap(await call("/api/template_extras", post(msg.data))),
    expected: async () => unwrap(await call("/api/expected", post(msg.card))),
    mark_act: async () => unwrap(await call("/admin/api/mark-act", post(msg.data))),
    acts: async () => unwrap(await call("/api/acts"))
  };
  if (routes[msg.type]) {
    routes[msg.type]().then(sendResponse).catch(e => sendResponse({error: "Сервис недоступен: " + e}));
    return true;
  }
});
