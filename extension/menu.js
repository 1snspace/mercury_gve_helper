// Пункты правого клика по значку расширения и понятные сообщения о состоянии сервиса.
// Подключается из background.js строкой: importScripts("menu.js");

const HELPER = "http://127.0.0.1:8000";

const MENU_ITEMS = [
  { id: "helper-open", title: "Открыть стартовую страницу" },
  { id: "helper-restart", title: "Перезапустить сервис" },
  { id: "helper-stop", title: "Остановить сервис" },
];

function createMenus() {
  chrome.contextMenus.removeAll(() => {
    for (const item of MENU_ITEMS) {
      chrome.contextMenus.create({ id: item.id, title: item.title, contexts: ["action"] });
    }
  });
}

chrome.runtime.onInstalled.addListener(createMenus);
chrome.runtime.onStartup.addListener(createMenus);
createMenus();

// ---------------------------------------------------------------- сообщения

function badge(text, color, ms = 6000) {
  chrome.action.setBadgeBackgroundColor({ color: color || "#b91c1c" });
  chrome.action.setBadgeText({ text: text || "" });
  if (text && ms) setTimeout(() => chrome.action.setBadgeText({ text: "" }), ms);
}

function notify(title, message, isError) {
  badge(isError ? "!" : "✓", isError ? "#b91c1c" : "#166534");
  try {
    chrome.notifications.create("", {
      type: "basic",
      iconUrl: chrome.runtime.getURL("icons/icon128.png"),
      title: title,
      message: message,
      priority: isError ? 2 : 0,
    });
  } catch (e) {
    // Если иконки нет или уведомления запрещены, остаётся значок с отметкой.
  }
}

// ---------------------------------------------------------------- запросы

async function call(path, options = {}, timeoutMs = 4000) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(HELPER + path, {
      ...options,
      signal: ctrl.signal,
      headers: { "X-Helper": "1", ...(options.headers || {}) },
    });
    let data = null;
    try { data = await res.json(); } catch (e) { /* не JSON */ }
    return { ok: res.ok, status: res.status, data };
  } catch (e) {
    return { ok: false, status: 0, error: e.name === "AbortError" ? "timeout" : "net" };
  } finally {
    clearTimeout(timer);
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitAlive(seconds = 25) {
  for (let i = 0; i < seconds * 2; i++) {
    await sleep(500);
    const r = await call("/api/ping", {}, 1500);
    if (r.ok && r.data && r.data.ok) return true;
  }
  return false;
}

// ---------------------------------------------------------------- команды

async function openStartPage() {
  const r = await call("/api/ping", {}, 2000);
  if (!r.ok) {
    notify("Сервис не запущен",
      "Страница недоступна. Запусти сервис командой python run.py в папке проекта или ярлыком.", true);
    return;
  }
  chrome.tabs.create({ url: HELPER + "/admin" });
}

async function restartService() {
  const ping = await call("/api/ping", {}, 2000);
  if (!ping.ok) {
    notify("Сервис не запущен",
      "Перезапускать нечего: сервис не отвечает. Запусти его командой python run.py в папке проекта или ярлыком.", true);
    return;
  }
  // Сервис закрывает соединение раньше, чем успевает ответить, поэтому сетевую ошибку здесь считаем нормой.
  await call("/admin/api/restart", { method: "POST" }, 4000);
  const alive = await waitAlive();
  if (alive) {
    notify("Сервис перезапущен", "Новые правила и код уже действуют.", false);
  } else {
    notify("Сервис не поднялся",
      "Перезапуск не удался. Открой терминал в папке проекта и запусти python run.py: там будет текст ошибки.", true);
  }
}

async function stopService() {
  const ping = await call("/api/ping", {}, 2000);
  if (!ping.ok) {
    notify("Сервис уже остановлен", "Он не отвечает. Запустить снова можно командой python run.py или ярлыком.", false);
    return;
  }
  await call("/admin/api/stop", { method: "POST" }, 3000);
  await sleep(700);
  const r = await call("/api/ping", {}, 1500);
  if (r.ok) {
    notify("Сервис не остановился", "Проверь окно терминала, где он запущен.", true);
  } else {
    notify("Сервис остановлен", "Запустить снова: python run.py или ярлык.", false);
  }
}

// ---------------------------------------------------------------- обработчик

chrome.contextMenus.onClicked.addListener((info) => {
  if (info.menuItemId === "helper-open") openStartPage();
  else if (info.menuItemId === "helper-restart") restartService();
  else if (info.menuItemId === "helper-stop") stopService();
});
