// ===== ГВЭ-помощник: общие функции для скриптов на страницах Меркурия =====
// Используются gve_fill.js и error_watch.js. Подключается в manifest.json первым файлом.
const q = s => document.querySelector(s);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const ask = (type, payload) => new Promise(r => {
  try {
    chrome.runtime.sendMessage(Object.assign({type}, payload), res => {
      r(res || {error: "Нет ответа от расширения. Перезагрузите страницу (Cmd+R)."});
    });
  } catch (e) {
    r({error: "Расширение обновилось. Перезагрузите страницу (Cmd+R) и повторите."});
  }
});
async function waitFor(fn, ms) {
  const end = Date.now() + (ms || 4000);
  while (Date.now() < end) { const v = fn(); if (v) return v; await sleep(60); }
  return null;
}

// Панель в Shadow DOM: стили сайта Меркурия на неё не влияют
function mhPanel(title, width, html) {
  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;top:60px;right:10px;z-index:2147483647;";
  const root = host.attachShadow({mode: "open"});
  root.innerHTML = `<style>
    .box{width:${width}px;max-height:78vh;overflow:auto;background:#fff;border:2px solid #7a2a1d;border-radius:6px;font:15px Arial,sans-serif;color:#222;box-shadow:0 2px 8px #0005}
    .head{background:#7a2a1d;color:#fff;padding:8px 10px;cursor:pointer;font-size:16px}
    .row{padding:8px 10px 0}
    button{font:15px Arial,sans-serif;padding:6px 12px;margin:3px 3px 3px 0;cursor:pointer}
    select{font:15px Arial,sans-serif;max-width:230px;padding:3px}
    input{font:15px Arial,sans-serif;padding:3px}
    .ok{color:#1a7f37}.error{color:#c62828}.warn{color:#b26a00}.info{color:#555}.muted{color:#888;font-size:14px}
    .line{margin:4px 0}
  </style><div class="box"><div class="head" id="head">${title} ▾</div><div id="content">${html}</div></div>`;
  document.body.appendChild(host);
  const content = root.getElementById("content");
  root.getElementById("head").onclick = () => content.style.display = content.style.display === "none" ? "" : "none";
  return root;
}
