// ===== Меркурий-помощник: «Убрать лишнее» внутри панели проверки, на странице ТРАНЗАКЦИИ =====
// Шаблоны не меняем: на странице шаблона кнопки нет. Работает после «Создать транзакцию».
// Встраивается в панель «Меркурий-помощник: шаблон» (content.js). Использует общие функции content.js:
// q, ask, sleep, loadMhState, MH.
// Удаление идёт так же, как при нажатии корзины: переход по адресу удаления Меркурия, строка за строкой.
// Очередь хранится в sessionStorage и продолжается после каждой перезагрузки страницы.
(function () {
  const clean = t => String(t || "").replace(/\s+/g, " ").trim();
  const h4s = [...document.querySelectorAll("h4.fieldSetTitle")];
  const hProd = h4s.find(h => clean(h.textContent).includes("Вырабатываемая продукция"));
  const hRaw = h4s.find(h => clean(h.textContent).includes("Сырье"));
  if (!hProd || !hRaw || document.querySelector("#productNameList")) return;
  const pageTitle = clean((document.querySelector(".doc-header h1") || {}).textContent);
  const tplFlag = q('input[name="template"]');
  if (/шаблон/i.test(pageTitle) || (tplFlag && tplFlag.value === "true")) return;   // шаблон не трогаем

  const toNum = s => parseFloat(String(s).replace(/[\s\u00a0]/g, "").replace(",", "."));
  const LINE = /^(.+?)\s+-\s+(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*(кг|шт)\.?$/i;
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const fmtNum = v => (v == null || isNaN(v)) ? "" : String(Math.round(v * 1000) / 1000).replace(".", ",");

  function lineFromCell(text, delAttr, editHref) {
    const m = clean(text).match(LINE);
    if (!m) return null;
    let delUrl = null, pk = null;
    const u = (delAttr || "").match(/(operatorui\?[^'"\s]*_action=removeProducedProduction[^'"\s]*)/);
    if (u) delUrl = u[1].replace(/&amp;/g, "&");
    const p = (delUrl || "").match(/traffic\.pk=(\d+)/) || (editHref || "").match(/trafficPk=(\d+)/);
    if (p) pk = p[1];
    return {name: m[1], volume: toNum(m[2]), unit: m[3].toLowerCase(), pk, delUrl};
  }
  function readLines() {
    const lines = [];
    const tbl = hProd.nextElementSibling;
    if (!tbl) return lines;
    for (const td of tbl.querySelectorAll("td")) {
      if (td.querySelector("table")) continue;
      const first = (td.innerText || "").split("\n").map(clean).find(x => x);
      if (!first) continue;
      const del = td.querySelector('a[onclick*="removeProducedProduction"], a[href*="removeProducedProduction"]');
      const edit = td.querySelector('a[href*="trafficPk="]');
      const ln = lineFromCell(first, del && (del.getAttribute("onclick") || del.getAttribute("href")), edit && edit.getAttribute("href"));
      if (ln) lines.push(ln);
    }
    return lines;
  }
  function enterprise() {
    const ea = [...document.querySelectorAll("a")].find(a => /showEnterpriseAjax/.test(a.getAttribute("href") || ""));
    return ea ? ea.textContent.trim() : "";
  }
  const txPk = () => { const e = q('input[name="transactionPk"]'); return e ? e.value : ""; };

  // ---- очередь удаления (переживает перезагрузки страницы) ----
  const QKEY = "mh_del_queue";
  const loadQ = () => { try { return JSON.parse(sessionStorage.getItem(QKEY) || "null"); } catch (e) { return null; } };
  const saveQ = o => sessionStorage.setItem(QKEY, JSON.stringify(o));
  const clearQ = () => sessionStorage.removeItem(QKEY);

  const findPanel = () => {
    for (const el of document.body.children) {
      const r = el.shadowRoot;
      if (r && r.getElementById("check") && /шаблон/.test((r.getElementById("head") || {}).textContent || "")) return r;
    }
    return null;
  };

  async function init() {
    let root = findPanel();
    for (let i = 0; !root && i < 20; i++) { await sleep(250); root = findPanel(); }
    if (!root) return;
    const $ = id => root.getElementById(id);
    const checkBtn = $("check"), bodyEl = $("body");
    root.appendChild(Object.assign(document.createElement("style"), {textContent:
      ".xl{font-size:12px;line-height:1.25;margin:2px 0}.xl input{margin:0 4px 0 0;vertical-align:middle}.xl small{color:#888}" +
      ".xhead{font-size:12px;margin:2px 0 4px}"}));
    checkBtn.insertAdjacentHTML("afterend", ' <button id="xfind">Убрать лишнее</button>');
    bodyEl.insertAdjacentHTML("beforebegin", '<div class="row" id="xbox" style="display:none"></div>');
    const box = $("xbox");
    let last = null;

    const show = on => { box.style.display = on ? "" : "none"; bodyEl.style.display = on ? "none" : ""; };
    checkBtn.addEventListener("click", () => show(false));
    const say = (html, cls) => { box.innerHTML = `<div class="xhead ${cls || "info"}">${html}</div>`; show(true); };

    function render(lines, res) {
      let h = `<div class="xhead info">${esc(res.label)} · ${res.frozen ? "заморозка" : "свежее"} · строк: ${lines.length}</div>`;
      if (!res.extras.length) {
        h += '<div class="xhead ok">✔ Лишних строк нет: все позиции есть в акте</div>';
      } else {
        h += `<div class="xhead warn">Нет в акте (${res.extras.length}). Отметьте и удалите:</div>` +
          res.extras.map(e => `<label class="xl" style="display:block" title="${esc(e.reason)}"><input type="checkbox" data-i="${e.i}" ${e.sure ? "checked" : ""}>` +
            `${esc(e.name)} — ${fmtNum(e.volume)} ${esc(e.unit)}${e.sure ? "" : " <small>(?) " + esc(e.reason) + "</small>"}</label>`).join("") +
          '<div><button id="xdel">Удалить отмеченные</button></div>';
      }
      h += (res.warnings || []).map(w => `<div class="xl warn">⚠ ${esc(w)}</div>`).join("");
      if ((res.missing || []).length) h += `<div class="xl info">Есть в акте, нет в транзакции: ${esc(res.missing.join("; "))}</div>`;
      box.innerHTML = h;
      show(true);
      const b = $("xdel");
      if (b) b.onclick = startRemoval;
    }

    async function find() {
      const lines = readLines();
      if (!lines.length) { say("⚠ Не нашёл строки вырабатываемой продукции", "warn"); return; }
      say("Ищу лишние строки…");
      const res = await ask("template_extras", {data: {enterprise: enterprise(), actId: MH.actId, actScope: MH.actScope, point: MH.point,
        lines: lines.map(l => ({name: l.name, volume: l.volume, unit: l.unit, pk: l.pk}))}});
      if (!res || res.error) { say(esc(res ? res.error : "Нет ответа от сервиса (запущен ли он?)"), "error"); return; }
      last = {lines, res};
      render(lines, res);
    }

    // Один шаг очереди: проверить результат прошлого шага и перейти по адресу удаления следующей строки
    function stepQueue() {
      const qd = loadQ();
      if (!qd) return;
      if (qd.tx !== txPk()) { clearQ(); return; }
      const lines = readLines();
      const find1 = pk => lines.find(l => l.pk === pk);
      if (qd.inflight) {
        if (find1(qd.inflight.pk)) {                       // строка на месте: Меркурий удаление не принял
          clearQ();
          say(`✖ «${esc(qd.inflight.name)}» не удалилась: Меркурий не принял запрос. Остановился. Удалено до этого: ${qd.done}.`, "error");
          return;
        }
        qd.done++;
        qd.inflight = null;
      }
      while (qd.items.length && !find1(qd.items[0].pk)) qd.items.shift();     // уже нет на странице
      if (!qd.items.length) { clearQ(); say(`✔ Удалено строк: ${qd.done}`, "ok"); return; }
      const next = qd.items.shift();
      const ln = find1(next.pk);
      qd.inflight = next;
      saveQ(qd);
      say(`Удаляю ${qd.done + 1} из ${qd.total}: ${esc(next.name)}…`);
      const rel = ln.delUrl || `operatorui?_action=removeProducedProduction&traffic.pk=${ln.pk}&transactionPk=${txPk()}`;
      location.href = new URL(rel, location.href).href;
    }

    function startRemoval() {
      if (!last) return;
      const marked = [...box.querySelectorAll('input[type="checkbox"][data-i]')].filter(c => c.checked).map(c => last.lines[+c.dataset.i]);
      if (!marked.length) { box.insertAdjacentHTML("beforeend", '<div class="xl warn">Ничего не отмечено</div>'); return; }
      const noPk = marked.filter(l => !l.pk);
      if (noPk.length) { box.insertAdjacentHTML("beforeend", `<div class="xl error">Нет идентификатора строки: ${esc(noPk.map(l => l.name).join(", "))}. Ничего не удалено.</div>`); return; }
      const list = marked.map(l => `• ${l.name} — ${fmtNum(l.volume)} ${l.unit}`).join("\n");
      if (!confirm(`Удалить из транзакции строк: ${marked.length}?\n\n${list}`)) return;
      if (marked.length > 8 && !confirm(`Удаляется больше 8 строк (${marked.length}). Точно продолжить?`)) return;
      saveQ({tx: txPk(), total: marked.length, done: 0, inflight: null, items: marked.map(l => ({pk: l.pk, name: l.name}))});
      stepQueue();
    }

    $("xfind").onclick = find;
    stepQueue();                                           // продолжить очередь после перезагрузки страницы
  }
  loadMhState(() => { init(); });
})();
