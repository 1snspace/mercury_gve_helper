// ===== Меркурий-помощник: работа с транзакцией (не с шаблоном) =====
// 1) «Убрать лишнее» — удаляет строки вырабатываемой продукции, которых нет в акте.
// 2) «Заполнить карточки» — открывает карточки строк по очереди, заполняет по акту, проверяет и сохраняет.
// Шаблоны не меняем: на странице шаблона кнопок нет. Транзакцию не оформляем: «Оформить» нажимает человек.
// Использует общие функции content.js: q, ask, sleep, waitFor, loadMhState, MH.

const MH_DEL_KEY = "mh_del_queue";     // очередь удаления
const MH_FILL_KEY = "mh_fill_queue";   // очередь заполнения карточек
const MH_SAVED_KEY = "mh_card_saved";  // номер карточки, в которой нажали «Сохранить»
const mhLoad = k => { try { return JSON.parse(sessionStorage.getItem(k) || "null"); } catch (e) { return null; } };
const mhSave = (k, o) => sessionStorage.setItem(k, JSON.stringify(o));
const mhClear = k => sessionStorage.removeItem(k);
const mhEsc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const mhClean = t => String(t || "").replace(/\s+/g, " ").trim();
const mhFmt = v => (v == null || isNaN(v)) ? "" : String(Math.round(v * 1000) / 1000).replace(".", ",");
const mhFindPanel = (needId, titleRe) => {
  for (const el of document.body.children) {
    const r = el.shadowRoot;
    if (r && r.getElementById(needId) && titleRe.test((r.getElementById("head") || {}).textContent || "")) return r;
  }
  return null;
};

// ================= Страница ТРАНЗАКЦИИ =================
(function () {
  const h4s = [...document.querySelectorAll("h4.fieldSetTitle")];
  const hProd = h4s.find(h => mhClean(h.textContent).includes("Вырабатываемая продукция"));
  const hRaw = h4s.find(h => mhClean(h.textContent).includes("Сырье"));
  if (!hProd || !hRaw || document.querySelector("#productNameList")) return;
  const pageTitle = mhClean((document.querySelector(".doc-header h1") || {}).textContent);
  const tplFlag = q('input[name="template"]');
  if (/шаблон/i.test(pageTitle) || (tplFlag && tplFlag.value === "true")) return;   // шаблон не трогаем

  const toNum = s => parseFloat(String(s).replace(/[\s\u00a0]/g, "").replace(",", "."));
  const LINE = /^(.+?)\s+-\s+(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*(кг|шт)\.?$/i;

  function lineFromCell(text, delAttr, editHref) {
    const m = mhClean(text).match(LINE);
    if (!m) return null;
    let delUrl = null, pk = null, editUrl = null;
    const u = (delAttr || "").match(/(operatorui\?[^'"\s]*_action=removeProducedProduction[^'"\s]*)/);
    if (u) delUrl = u[1].replace(/&amp;/g, "&");
    const p = (delUrl || "").match(/traffic\.pk=(\d+)/) || (editHref || "").match(/trafficPk=(\d+)/);
    if (p) pk = p[1];
    if (editHref) { try { editUrl = new URL(editHref, location.href).href; } catch (e) {} }
    return {name: m[1], volume: toNum(m[2]), unit: m[3].toLowerCase(), pk, delUrl, editUrl};
  }
  function readLines() {
    const lines = [];
    const tbl = hProd.nextElementSibling;
    if (!tbl) return lines;
    for (const td of tbl.querySelectorAll("td")) {
      if (td.querySelector("table")) continue;
      const first = (td.innerText || "").split("\n").map(mhClean).find(x => x);
      if (!first) continue;
      const del = td.querySelector('a[onclick*="removeProducedProduction"], a[href*="removeProducedProduction"]');
      const edit = td.querySelector('a[href*="modifyRealTrafficVUForm"]') || td.querySelector('a[href*="trafficPk="]');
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

  async function init() {
    let root = mhFindPanel("check", /шаблон/);
    for (let i = 0; !root && i < 20; i++) { await sleep(250); root = mhFindPanel("check", /шаблон/); }
    if (!root) return;
    const $ = id => root.getElementById(id);
    const checkBtn = $("check"), bodyEl = $("body");
    root.appendChild(Object.assign(document.createElement("style"), {textContent:
      ".xl{font-size:12px;line-height:1.25;margin:2px 0}.xl input{margin:0 4px 0 0;vertical-align:middle}.xl small{color:#888}" +
      ".xhead{font-size:12px;margin:2px 0 4px}"}));
    checkBtn.insertAdjacentHTML("afterend", ' <button id="xfind">Убрать лишнее</button> <button id="xfillall">Заполнить карточки</button>');
    bodyEl.insertAdjacentHTML("beforebegin", '<div class="row" id="xbox" style="display:none"></div>');
    const box = $("xbox");
    let last = null;

    const show = on => { box.style.display = on ? "" : "none"; bodyEl.style.display = on ? "none" : ""; };
    checkBtn.addEventListener("click", () => show(false));
    const say = (html, cls) => { box.innerHTML = `<div class="xhead ${cls || "info"}">${html}</div>`; show(true); };

    // ---------- «Убрать лишнее» ----------
    function render(lines, res) {
      let h = `<div class="xhead info">${mhEsc(res.label)} · ${res.frozen ? "заморозка" : "свежее"} · строк: ${lines.length}</div>`;
      if (!res.extras.length) {
        h += '<div class="xhead ok">✔ Лишних строк нет: все позиции есть в акте</div>';
      } else {
        h += `<div class="xhead warn">Нет в акте (${res.extras.length}). Отметьте и удалите:</div>` +
          res.extras.map(e => `<label class="xl" style="display:block" title="${mhEsc(e.reason)}"><input type="checkbox" data-i="${e.i}" ${e.sure ? "checked" : ""}>` +
            `${mhEsc(e.name)} — ${mhFmt(e.volume)} ${mhEsc(e.unit)}${e.sure ? "" : " <small>(?) " + mhEsc(e.reason) + "</small>"}</label>`).join("") +
          '<div><button id="xdel">Удалить отмеченные</button></div>';
      }
      h += (res.warnings || []).map(w => `<div class="xl warn">⚠ ${mhEsc(w)}</div>`).join("");
      if ((res.missing || []).length) h += `<div class="xl info">Есть в акте, нет в транзакции: ${mhEsc(res.missing.join("; "))}</div>`;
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
      if (!res || res.error) { say(mhEsc(res ? res.error : "Нет ответа от сервиса (запущен ли он?)"), "error"); return; }
      last = {lines, res};
      render(lines, res);
    }
    function stepDelete() {
      const qd = mhLoad(MH_DEL_KEY);
      if (!qd) return;
      if (qd.tx !== txPk()) { mhClear(MH_DEL_KEY); return; }
      const lines = readLines();
      const find1 = pk => lines.find(l => l.pk === pk);
      if (qd.inflight) {
        if (find1(qd.inflight.pk)) {
          mhClear(MH_DEL_KEY);
          say(`✖ «${mhEsc(qd.inflight.name)}» не удалилась: Меркурий не принял запрос. Остановился. Удалено до этого: ${qd.done}.`, "error");
          return;
        }
        qd.done++;
        qd.inflight = null;
      }
      while (qd.items.length && !find1(qd.items[0].pk)) qd.items.shift();
      if (!qd.items.length) { mhClear(MH_DEL_KEY); say(`✔ Удалено строк: ${qd.done}`, "ok"); return; }
      const next = qd.items.shift();
      const ln = find1(next.pk);
      qd.inflight = next;
      mhSave(MH_DEL_KEY, qd);
      say(`Удаляю ${qd.done + 1} из ${qd.total}: ${mhEsc(next.name)}…`);
      const rel = ln.delUrl || `operatorui?_action=removeProducedProduction&traffic.pk=${ln.pk}&transactionPk=${txPk()}`;
      location.href = new URL(rel, location.href).href;
    }
    function startRemoval() {
      if (!last) return;
      const marked = [...box.querySelectorAll('input[type="checkbox"][data-i]')].filter(c => c.checked).map(c => last.lines[+c.dataset.i]);
      if (!marked.length) { box.insertAdjacentHTML("beforeend", '<div class="xl warn">Ничего не отмечено</div>'); return; }
      const noPk = marked.filter(l => !l.pk);
      if (noPk.length) { box.insertAdjacentHTML("beforeend", `<div class="xl error">Нет идентификатора строки: ${mhEsc(noPk.map(l => l.name).join(", "))}. Ничего не удалено.</div>`); return; }
      const list = marked.map(l => `• ${l.name} — ${mhFmt(l.volume)} ${l.unit}`).join("\n");
      if (!confirm(`Удалить из транзакции строк: ${marked.length}?\n\n${list}`)) return;
      if (marked.length > 8 && !confirm(`Удаляется больше 8 строк (${marked.length}). Точно продолжить?`)) return;
      mhSave(MH_DEL_KEY, {tx: txPk(), total: marked.length, done: 0, inflight: null, items: marked.map(l => ({pk: l.pk, name: l.name}))});
      stepDelete();
    }

    // ---------- «Заполнить карточки» ----------
    const prog = qd => (qd.done || 0) + (qd.okCount || 0) + (qd.removed || []).length + (qd.skipped || []).length;
    function showPlan() {
      if (!MH.actId) { say("⚠ Акт не выбран. Нажмите значок расширения вверху браузера, выберите убойник и акт.", "warn"); return; }
      const lines = readLines().filter(l => l.pk && l.editUrl);
      if (!lines.length) { say("⚠ Не нашёл строки с ссылкой «редактировать»", "warn"); return; }
      last = {lines, res: null};
      box.innerHTML = `<div class="xhead info">Карточек в транзакции: ${lines.length}. Акт: <b>${mhEsc(MH.actLabel)}</b></div>` +
        lines.map(l => `<div class="xl">• ${mhEsc(l.name)} — ${mhFmt(l.volume)} ${mhEsc(l.unit)}</div>`).join("") +
        '<div class="xl info">Каждую карточку сначала проверю по акту. Если всё верно, оставлю как есть. Если расходится: «Заполнить по акту», «Упаковка и маркировка», проверка, «Сохранить». ' +
        'Если такой позиции нет в акте, удалю строку из транзакции. При любой другой ошибке остановлюсь на этой карточке. Транзакцию не оформляю.</div>' +
        '<div><button id="xrun">Запустить</button></div>';
      show(true);
      $("xrun").onclick = () => {
        mhClear(MH_SAVED_KEY);
        mhSave(MH_FILL_KEY, {tx: txPk(), total: lines.length, done: 0, okCount: 0, removed: [], skipped: [], inflight: null,
          items: lines.map(l => ({pk: l.pk, name: l.name, editUrl: l.editUrl}))});
        stepFill();
      };
    }
    async function pause(html, cls) {       // обратный отсчёт с кнопкой «Стоп»; true, если не остановили
      let stopped = false;
      say(`${html} <button id="xstop">Стоп</button>`, cls);
      $("xstop").onclick = () => { stopped = true; mhClear(MH_FILL_KEY); say("Остановлено. Очередь сброшена.", "warn"); };
      await sleep(1500);
      return !stopped;
    }
    async function stepFill() {
      const qd = mhLoad(MH_FILL_KEY);
      if (!qd) return;
      if (qd.tx !== txPk()) { mhClear(MH_FILL_KEY); return; }
      qd.okCount = qd.okCount || 0; qd.removed = qd.removed || []; qd.skipped = qd.skipped || [];
      const lines = readLines();
      const present = pk => lines.find(l => l.pk === pk);
      if (qd.inflight) {
        const it = qd.inflight;
        if (it.status === "ok") {                                   // карточка уже соответствовала акту
          qd.okCount++; qd.inflight = null;
        } else if (it.status === "deleting") {                       // вернулись после удаления лишней строки
          if (present(it.pk)) {
            mhClear(MH_FILL_KEY);
            say(`✖ Лишняя строка «${mhEsc(it.name)}» не удалилась: Меркурий не принял запрос. Остановился.`, "error");
            return;
          }
          qd.removed.push(it.name); qd.inflight = null;
        } else if (it.status === "extra") {                          // карточка сообщила, что позиции нет в акте
          const ln = present(it.pk);
          if (!ln) { qd.removed.push(it.name); qd.inflight = null; }
          else {
            mhSave(MH_FILL_KEY, Object.assign({}, qd, {inflight: null}));
            if (!(await pause(`Нет в акте, удаляю строку (${prog(qd) + 1} из ${qd.total}): ${mhEsc(it.name)}`, "warn"))) return;
            it.status = "deleting"; mhSave(MH_FILL_KEY, qd);
            const rel = ln.delUrl || `operatorui?_action=removeProducedProduction&traffic.pk=${ln.pk}&transactionPk=${txPk()}`;
            location.href = new URL(rel, location.href).href;
            return;
          }
        } else {
          const savedPk = sessionStorage.getItem(MH_SAVED_KEY);
          if (savedPk && savedPk === it.pk) { qd.done++; qd.inflight = null; mhClear(MH_SAVED_KEY); }
          else {
            say(`⏸ Карточка «${mhEsc(it.name)}» не сохранена (${prog(qd)} из ${qd.total} готово).` +
              (it.fail ? `<br>Причина: ${mhEsc(it.fail)}` : "") +
              '<br><button id="xretry">Повторить</button> <button id="xskip">Пропустить</button> <button id="xdrop">Стоп</button>', "warn");
            $("xretry").onclick = () => { it.tries = 0; it.status = null; it.fail = null; qd.inflight = it; mhSave(MH_FILL_KEY, qd); location.href = it.editUrl; };
            $("xskip").onclick = () => { qd.skipped.push(it.name); qd.inflight = null; mhSave(MH_FILL_KEY, qd); stepFill(); };
            $("xdrop").onclick = () => { mhClear(MH_FILL_KEY); say("Остановлено. Очередь сброшена.", "warn"); };
            return;
          }
        }
      }
      if (!qd.items.length) {
        mhClear(MH_FILL_KEY);
        say(`✔ Готово. Заполнено и сохранено: ${qd.done}, уже было верно: ${qd.okCount}` +
          (qd.removed.length ? `, удалено лишних: ${qd.removed.length} (${mhEsc(qd.removed.join("; "))})` : "") +
          (qd.skipped.length ? `, пропущено: ${qd.skipped.length} (${mhEsc(qd.skipped.join("; "))})` : "") +
          '. <button id="xchk">Проверить транзакцию</button>', "ok");
        $("xchk").onclick = () => checkBtn.click();
        return;
      }
      const next = qd.items.shift();
      mhSave(MH_FILL_KEY, qd);        // без inflight: если нажать «Стоп», очередь очистится
      if (!(await pause(`Следующая (${prog(qd) + 1} из ${qd.total}): ${mhEsc(next.name)}`))) return;
      next.tries = 0; next.status = null;
      qd.inflight = next;
      mhSave(MH_FILL_KEY, qd);
      location.href = next.editUrl;
    }

    $("xfind").onclick = find;
    $("xfillall").onclick = showPlan;
    stepDelete();
    stepFill();
  }
  loadMhState(() => { init(); });
})();

// ================= Страница КАРТОЧКИ продукции в транзакции (пакетная проверка и заполнение) =================
(function () {
  const form = document.querySelector('form[name="contractAddForm"]');
  if (!form || !form.querySelector('[name="inputWeight"]') || !document.querySelector("#productNameList")) return;
  const tplFlag = q('input[name="template"]');
  if (tplFlag && tplFlag.value === "true") return;
  const pkEl = q('input[name="pk"]');
  const pk = pkEl ? pkEl.value : "";
  const qd = mhLoad(MH_FILL_KEY);
  if (!qd || !qd.inflight || qd.inflight.pk !== pk) return;          // карточку открыли не из очереди

  const saveBtn = q("#saveBtn");
  if (saveBtn) saveBtn.addEventListener("click", () => sessionStorage.setItem(MH_SAVED_KEY, pk), true);

  qd.inflight.tries = (qd.inflight.tries || 0) + 1;                   // защита от зацикливания
  mhSave(MH_FILL_KEY, qd);

  (async () => {
    let root = mhFindPanel("fill", /Меркурий-помощник/);
    for (let i = 0; !root && i < 30; i++) { await sleep(250); root = mhFindPanel("fill", /Меркурий-помощник/); }
    if (!root) return;
    const $ = id => root.getElementById(id);
    const info = $("info"), body = $("body");
    info.insertAdjacentHTML("beforebegin", '<div class="row" id="xbatch"></div>');
    const bx = $("xbatch");
    const n = (qd.done || 0) + (qd.okCount || 0) + (qd.removed || []).length + (qd.skipped || []).length + 1;
    const tag = `Пакетно ${n} из ${qd.total}: ${mhEsc(qd.inflight.name)}`;
    let aborted = false;
    const guard = () => { if (aborted) throw new Error("stop"); };
    const msg = h => { bx.innerHTML = `<div class="line info">${tag}<br>${h} <button id="xbstop">Стоп</button></div>`; $("xbstop").onclick = () => { aborted = true; mhClear(MH_FILL_KEY); bx.innerHTML = '<div class="line warn">Остановлено. Очередь сброшена.</div>'; }; };
    const fail = raw => {                                              // raw — обычный текст, экранируется здесь
      aborted = true;
      qd.inflight.fail = String(raw).slice(0, 600); mhSave(MH_FILL_KEY, qd);
      bx.innerHTML = `<div class="line error">${tag}<br>✖ ${mhEsc(raw)}<br>Исправьте карточку вручную и нажмите «Сохранить»: очередь продолжится. ` +
        'Чтобы прервать, нажмите «Отмена» и в транзакции «Стоп» или «Пропустить».</div>';
    };
    const txId = () => { const e = q('input[name="transactionPk"]'); return (e && e.value) || qd.tx; };
    const backToTransaction = async status => {
      qd.inflight.status = status; mhSave(MH_FILL_KEY, qd);
      await sleep(800);
      guard();
      location.href = new URL(`operatorui?_action=showTransactionForm&transactionPk=${txId()}`, location.href).href;
      await sleep(10000);
    };
    const errorsOf = () => [...body.querySelectorAll(".line.error")].map(e => mhClean(e.textContent));
    const runCheck = async () => {
      body.innerHTML = '<div class="line info" id="stale">проверка…</div>';
      $("check").click();
      const fresh = await waitFor(() => !body.querySelector("#stale") && mhClean(body.textContent), 15000);
      guard();
      return !!fresh;
    };
    if (qd.inflight.tries > 1) { fail("карточка загрузилась повторно (Меркурий вернул её после сохранения). Автоматика остановлена."); return; }

    try {
      await new Promise(r => loadMhState(r));
      if (!MH.actId) { fail("не выбран акт (значок расширения)"); return; }
      await sleep(1800);                                              // дать странице закончить инициализацию
      guard();

      // 1) Сначала сверка с актом: если карточка уже верна, ничего не трогаем
      msg("сверяю с актом…");
      if (!(await runCheck())) { fail("проверка не ответила"); return; }
      if (!errorsOf().length) { msg("уже соответствует акту, возвращаюсь"); await backToTransaction("ok"); return; }

      // 2) Расхождение: заполняем по акту
      msg("заполняю по акту…");
      $("fill").click();
      const f = await waitFor(() => /Заполнено \(/.test(info.textContent) || info.querySelector(".error"), 25000);
      guard();
      if (!f) { fail("«Заполнить по акту» не ответило"); return; }
      const fe = info.querySelector(".error");
      if (fe) {
        const t = mhClean(fe.textContent);
        if (/нет соответствия строке акта/.test(t)) { msg("такой позиции нет в акте, возвращаюсь для удаления строки"); await backToTransaction("extra"); return; }
        fail(t); return;
      }
      const noVal = [...info.querySelectorAll(".warn")].map(e => mhClean(e.textContent)).find(t => /В акте нет значения/.test(t));
      const nt = ((q('[name="notice"]') || {}).value || "");
      if (noVal && /финноз|проварк/i.test(nt)) { msg("в акте нет такой категории туш, возвращаюсь для удаления строки"); await backToTransaction("extra"); return; }
      await sleep(1500);                                              // предназначение подставляется после заполнения
      guard();
      msg("упаковка и маркировка…");
      $("fillpack").click();
      await sleep(300);
      const p = await waitFor(() => { const t = mhClean(info.textContent); return t && t !== "Выполняю…" ? t : null; }, 40000);
      guard();
      if (!p) { fail("«Упаковка и маркировка» не ответило"); return; }
      const bad = info.querySelector(".error") || info.querySelector(".warn");
      if (bad) { fail(mhClean(info.textContent)); return; }
      await sleep(1200);
      guard();

      // 3) Повторная сверка и сохранение
      msg("проверяю результат…");
      if (!(await runCheck())) { fail("проверка не ответила"); return; }
      const errs = errorsOf();
      if (errs.length) { fail(`после заполнения остались ошибки (${errs.length}): ${errs.slice(0, 6).join("; ")}`); return; }
      msg("сохраняю…");
      await sleep(500);
      guard();
      const sb = q("#saveBtn");
      if (!sb) { fail("не нашёл кнопку «Сохранить»"); return; }
      sb.click();
      await sleep(10000);                                             // при успехе страница сменится раньше
      if (!aborted) fail("карточка не сохранилась (на странице могли появиться сообщения об ошибках)");
    } catch (e) {
      if (!aborted) fail("сбой: " + (e && e.message || e));
    }
  })();
})();
