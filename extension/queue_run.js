// ===== Меркурий-помощник: очередь транзакций =====
// Берёт у сервиса запрос на запуск (убойник, день, зарезка или заморозка) и по очереди для каждой транзакции:
// находит шаблон в списке шаблонов Меркурия -> нажимает «Создать транзакцию» -> запускает «АВТОЗАПОЛНЕНИЕ» (day_run.js) -> следующий шаблон.
// «Оформить» не нажимает. Когда всё готово: звук, список «Заявки - Неотправленные» и подсветка созданных транзакций цветом по части
// (парное / заморозка пищевая / заморозка непищевая) с подписью «кому и за какую дату».
// Подключается в manifest.json после queue_logic.js и до day_run.js; чистая логика и тесты - в queue_logic.js и tests_js/queue_logic.test.js.
// Состояние очереди хранится в localStorage страницы Меркурия (ключ mh_queue) и переживает переходы между страницами.

const mhQueue = (function () {
  let autoFlag = false;
  const now = () => Date.now();
  const load = () => { try { return JSON.parse(localStorage.getItem(MHQ_KEY) || "null"); } catch (e) { return null; } };
  const save = st => { try { localStorage.setItem(MHQ_KEY, JSON.stringify(st)); } catch (e) {} return st; };
  const drop = () => { try { localStorage.removeItem(MHQ_KEY); } catch (e) {} };
  const loadLast = () => { try { return JSON.parse(localStorage.getItem(MHQ_LAST_KEY) || "null"); } catch (e) { return null; } };
  const saveLast = last => { try { localStorage.setItem(MHQ_LAST_KEY, JSON.stringify(last)); } catch (e) {} };
  const dropLast = () => { try { localStorage.removeItem(MHQ_LAST_KEY); } catch (e) {} };
  const live = () => { const st = load(); return st && !mhqExpired(st, now()) ? st : null; };
  const sound = kind => { try { ask("sound", {kind}); } catch (e) {} };

  // ---------- страницы Меркурия ----------
  const clean = s => mhqNorm(s);
  const isListPage = () => !!document.getElementById("transactionListForm");
  const headers = () => [...document.querySelectorAll("table.emplist td.rtLabel")].map(td => clean(td.textContent));
  const isTemplatesTable = () => isListPage() && headers().includes("Название шаблона");
  const listTitle = () => clean((document.getElementById("listTitle") || {}).textContent);
  const isUnsentTable = () => isListPage() && mhqIsUnsentList({headers: headers(), title: listTitle(),
    rows: rowEls().map(tr => ({unsent: !!tr.querySelector("td.transactionStatus3")}))});
  const rowEls = () => [...document.querySelectorAll('table.emplist tr[id^="tr"]')];
  const rowIds = () => rowEls().map(tr => tr.id);
  const hasProdSection = () => [...document.querySelectorAll("h4.fieldSetTitle")].some(h => clean(h.textContent).includes("Вырабатываемая продукция"));
  const templateFlag = () => { const f = q('input[name="template"]'); return (f && f.value === "true") || /шаблон/i.test(clean((document.querySelector(".doc-header h1") || {}).textContent)); };
  const isTransactionPage = () => hasProdSection() && !document.querySelector("#productNameList") && !templateFlag();
  const isTemplateViewPage = () => !isListPage() && hasProdSection() && !document.querySelector("#productNameList") && templateFlag();
  const txPk = () => { const e = q('input[name="transactionPk"]'); return e ? e.value : ""; };
  const findXday = () => {
    for (const el of document.body.children) { const b = el.shadowRoot && el.shadowRoot.getElementById("xday"); if (b) return b; }
    return null;
  };
  // Ссылки меню - javascript:onEnterMenu(...): из мира расширения они сами не работают, их выполняет page_bridge.js (мир страницы)
  const clickMenu = re => {
    const a = [...document.querySelectorAll("a")].find(x => re.test(x.getAttribute("href") || ""));
    if (a) a.click();
    return !!a;
  };
  const openTemplates = () => clickMenu(/onEnterMenu\(\s*true/);
  const openUnsent = () => clickMenu(/onEnterMenu\(\s*false\s*,\s*3\s*,\s*true/);     // ссылка javascript:... выполняется через page_bridge.js
  const listDiag = () => `заголовок «${listTitle()}», столбцы: ${headers().join(" | ")}, строк: ${rowEls().length}, из них неотправленных: ${document.querySelectorAll("table.emplist td.transactionStatus3").length}`;
  const navButtons = () => [...document.querySelectorAll("#pageNavBlock .pagenavContinuous button")].map(el => ({el, title: el.getAttribute("title") || "", disabled: el.disabled}));

  async function setRows(n) {
    const sel = document.getElementById("rows");
    if (!sel || String(sel.value) === String(n)) return;
    const sig = rowIds().join();
    sel.value = String(n);
    sel.dispatchEvent(new Event("change", {bubbles: true}));
    await waitFor(() => rowIds().join() !== sig, 6000);        // если строк меньше, чем на странице, список не изменится - ждать дальше незачем
    await sleep(300);
  }
  const setAct = it => new Promise(res => {
    try { chrome.storage.local.set({mh_act_id: it.act_id, mh_act_scope: it.act_scope, mh_act_label: it.act_label, mh_point: it.point}, res); }
    catch (e) { res(); }
  });

  // ---------- панель ----------
  let panel = null;
  function ensurePanel() {
    if (panel) return panel;
    panel = mhPanel("Меркурий-помощник: очередь", 360, '<div class="row" id="qbody"></div>');
    const st = panel.host.style;
    st.top = "auto"; st.right = "auto"; st.left = "10px"; st.bottom = "10px";     // не закрывает окна других страниц справа
    return panel;
  }
  const setPanel = html => { ensurePanel().getElementById("qbody").innerHTML = html; return panel; };
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));

  function itemsHtml(st) {
    const total = mhqTotal(st);
    return st.items.slice(0, total).map((it, i) =>
      `<div class="line ${it.status === "done" ? "ok" : i === st.idx ? "" : "muted"}">${mhqMark(it, i === st.idx)} ${esc(mhqPartTitle(it.part))} · ${esc(it.label)}</div>`).join("");
  }
  function renderActive(st) {
    const cur = mhqCurrent(st);
    const run = st.run || {};
    let html = `<div class="line"><b>${esc(run.scope_name || run.point_name || "")} · ${esc(mhqDate(run.day))} · ${esc((run.mode_title || "").toLowerCase())}</b></div>` +
      `<div class="line info">${esc(mhqProgressText(st))}</div>`;
    if (st.paused) html += `<div class="line error">⏸ ${esc(st.paused)}</div>` +
      `<div class="line muted">Решите на странице вручную (например, добавьте в транзакцию нужную продукцию) и нажмите «▶ Продолжить»: ` +
      `очередь заново запустит «▶ АВТОЗАПОЛНЕНИЕ» этой транзакции. Нажать «▶ АВТОЗАПОЛНЕНИЕ» самому тоже можно: очередь продолжится сама.</div>` +
      `<div class="row"><button id="qretry">▶ Продолжить</button> <button id="qstop">Остановить очередь</button></div>`;
    else html += `<div class="row"><button id="qstop">Остановить очередь</button></div>`;
    html += `<div class="row">${itemsHtml(st)}</div>`;
    setPanel(html);
    const stop = panel.getElementById("qstop"), retry = panel.getElementById("qretry");
    if (stop) stop.onclick = () => stopQueue();
    if (retry) retry.onclick = () => {
      const next = save(mhqResume(load() || st, now()));
      const go = mhqRetryTarget(next, txPk(), isTransactionPage());      // очередь на этапе заполнения, а открыта другая страница: возвращаемся к транзакции
      if (go) { location.href = go; return; }
      step();
    };
  }

  function stopQueue() {
    const st = load();
    if (st) { const last = mhqLast(st, now()); if (last.items.length) saveLast(last); }
    drop();
    setPanel('<div class="line warn">Очередь остановлена.</div><div class="line muted">Уже созданные транзакции лежат в «Заявки → Неотправленные»; они будут подсвечены.</div>');
  }

  function pause(reason) {
    const st = load();
    if (!st) return;
    renderActive(save(mhqPause(st, reason, now())));
    sound("error");
  }

  // ---------- шаги ----------
  async function findInPages(name) {
    for (let page = 0; page < 40; page++) {
      const rows = rowEls().map(tr => {
        const a = tr.querySelector('a[href*="showTransactionForm"]'), td = tr.querySelectorAll("td");
        return {name: td[1] ? td[1].textContent : "", href: a ? a.href : ""};
      });
      const r = mhqFindTemplate(rows, name);
      if (r.row && r.row.href) return r;
      if (r.row) return {error: `у шаблона «${clean(name)}» в списке нет ссылки на просмотр`};
      if (/несколько/.test(r.error)) return r;
      const btns = navButtons();
      const i = mhqNextPage(btns);
      if (i < 0) return {error: r.error + (page ? ` (просмотрено страниц: ${page + 1})` : "")};
      const sig = rowIds().join();
      btns[i].el.click();
      if (!(await waitFor(() => rowIds().join() !== sig, 8000))) return {error: "список шаблонов не переключился на следующую страницу"};
      await sleep(300);
    }
    return {error: "шаблон не найден: просмотрено слишком много страниц списка"};
  }

  async function stepTemplates(st, cur) {
    await setAct(cur);                                          // content.js на следующих страницах возьмёт этот акт и владельца
    if (!isListPage()) { location.href = MHQ_LIST_URL; return; }
    if (!isTemplatesTable()) {
      if (!openTemplates()) return pause("на странице нет ссылки «Шаблоны»");
      if (!(await waitFor(isTemplatesTable, 15000))) return pause("список шаблонов не открылся");
      await sleep(300);
    }
    await setRows(st.rowsPerPage || 20);
    const found = await findInPages(cur.template);
    if (found.error) return pause(found.error + `. Проверьте название на странице /plan (Шаблоны в Меркурии).`);
    save(Object.assign(mhqToStage(st, "create", now()), {tplPk: mhqPkFromUrl(found.row.href)}));     // номер шаблона: чтобы не принять его за созданную транзакцию
    location.href = found.row.href;
  }

  async function stepCreate(st, cur) {
    if (isTransactionPage()) {                                  // шаблон уже превратился в транзакцию
      const pk = txPk();
      if (!pk) return pause("не удалось определить номер созданной транзакции");
      if (st.tplPk && pk === st.tplPk) return pause("страница шаблона не распознана как шаблон (номер совпал с номером шаблона): транзакцию не создаю");
      const next = save(mhqOnCreated(st, pk, now()));
      return stepFill(next, mhqCurrent(next));
    }
    if (isListPage()) { save(mhqToStage(st, "templates", now())); return step(); }     // вернулись на список: ищем шаблон заново
    if (!isTemplateViewPage()) {
      await sleep(2500);
      if (!isTemplateViewPage() && !isTransactionPage() && !isListPage()) pause("страница после выбора шаблона не распознана");
      return;
    }
    if (mhqTooManyTries(st)) return pause("кнопку «Создать транзакцию» нажимали несколько раз, а транзакция не создалась");
    await sleep(400);
    const els = [...document.querySelectorAll("button, a, input[type=button], input[type=submit], span.menu, li")]
      .filter(e => e.offsetParent && clean(e.value || e.textContent).length <= 60);
    const i = mhqFindCreate(els.map(e => ({text: e.value || e.textContent})));
    if (i < 0) return pause("на странице шаблона нет кнопки «Создать транзакцию»");
    save(mhqCountCreateTry(st, now()));
    try { runInPage("window.confirm = function () { return true; };"); } catch (e) {}      // вопрос «создать транзакцию?» подтверждаем сами
    els[i].click();
    await sleep(9000);                                          // страница не сменилась - значит, ничего не произошло (например, открылось окно подтверждения)
    if (isTemplateViewPage()) pause("после нажатия «Создать транзакцию» ничего не произошло");
  }

  async function stepFill(st, cur) {
    if (!isTransactionPage() || st.fillStarted) return;         // на других страницах и после запуска «Автозаполнение» ведёт сам day_run.js
    const btn = await waitFor(findXday, 25000);
    if (!btn) return pause("в окне расширения нет кнопки «▶ АВТОЗАПОЛНЕНИЕ» (акт не выбран или транзакция не распознана)");
    save(mhqStartedFill(st, now()));
    await sleep(600);
    autoFlag = true;
    btn.click();
  }

  async function stepFinish(st) {
    if (!isListPage()) { location.href = MHQ_LIST_URL; return; }
    const last = mhqLast(st, now());
    saveLast(last);
    drop();
    if (!isUnsentTable()) {
      if (!openUnsent() || !(await waitFor(isUnsentTable, 15000))) {
        setPanel('<div class="line ok">✔ Очередь выполнена.</div><div class="line warn">Список неотправленных не открылся сам: откройте «Транзакции → Заявки → Неотправленные», подсветка включится.</div>' +
          `<div class="line muted">Что видел скрипт: ${esc(listDiag())}</div>`);
        watchUnsent();
        sound("done");
        return;
      }
      await sleep(300);
    }
    await setRows(100);
    showHighlight(last);
    watchUnsent();
    sound("done");
  }

  async function step() {
    const st = load();
    if (!st) return offerStart();
    if (mhqExpired(st, now())) { drop(); return offerStart(); }
    renderActive(st);
    if (st.paused) return;
    const cur = mhqCurrent(st);
    try {
      if (st.stage === "templates" && cur) return await stepTemplates(st, cur);
      if (st.stage === "create" && cur) return await stepCreate(st, cur);
      if (st.stage === "fill" && cur) return await stepFill(st, cur);
      if (st.stage === "finish") return await stepFinish(st);
    } catch (e) { pause("ошибка скрипта очереди: " + (e && e.message ? e.message : e)); }
  }

  // ---------- запуск ----------
  async function offerStart() {
    if (!isListPage()) return;
    const last = loadLast();
    if (isUnsentTable() || last) watchUnsent();
    const data = await ask("plan_queue", {});
    if (!data || data.error) { setPanel(`<div class="line warn">Сервис плана недоступен: ${esc(data ? data.error : "нет ответа")}</div>`); return; }
    if (!data.run || !(data.items || []).length) {
      setPanel('<div class="line muted">Очередь не запрошена. Выберите убойника и день на странице плана (http://localhost:8000/plan) и нажмите «Зарезка» или «Заморозка».</div>');
      return;
    }
    const run = data.run;
    const noWeight = data.items.filter(it => { const w = mhqWeightNote(it); return w && !w.ok; });
    const list = data.items.map((it, i) => {
      const w = mhqWeightNote(it);
      return `<div class="line muted">${i + 1}. ${esc(it.part_title)} · ${esc(it.label)}<br>&nbsp;&nbsp;шаблон: «${esc(it.template)}»` +
        (w ? `<br>&nbsp;&nbsp;<span class="${w.ok ? "ok" : "warn"}">${w.ok ? "✔" : "⚠"} ${esc(w.text)}</span>` : "") + `</div>`;
    }).join("");
    setPanel(`<div class="line"><b>${esc(run.scope_name || run.point_name)} · ${esc(mhqDate(run.day))} · ${esc(run.mode_title.toLowerCase())}</b></div>` +
      `<div class="line info">Транзакций в очереди: ${data.items.length}. «Оформить» скрипт не нажимает.</div>` +
      (noWeight.length ? `<div class="line warn">⚠ Живой вес не введён (${noWeight.length}): очередь остановится на добавлении сырья. Введите веса на странице /plan.</div>` : "") +
      `<div class="row"><button id="qgo">${esc(mhqStartLabel(run))}</button> <button id="qtry">Проба: одна транзакция</button></div><div class="row">${list}</div>`);
    const go = limit => {
      const state = mhqNewState(run, data.items, {limit, rowsPerPage: data.rows_per_page}, now());
      save(state);
      step();
    };
    panel.getElementById("qgo").onclick = () => go(0);
    panel.getElementById("qtry").onclick = () => go(1);
  }

  // ---------- подсветка созданных транзакций ----------
  let observer = null;
  function applyHighlight(last) {
    const h = mhqHighlights(last, rowIds());
    for (const r of h.rows) {
      const tr = document.getElementById(r.id);
      if (!tr) continue;
      tr.style.setProperty("background", r.color, "important");
      tr.querySelectorAll("td").forEach(td => td.style.setProperty("background", r.color, "important"));
      if (!tr.querySelector(".mhq-badge")) {
        const b = document.createElement("div");
        b.className = "mhq-badge";
        b.style.cssText = "font:bold 12px Arial,sans-serif;margin-top:3px;color:#222";
        b.textContent = r.text;
        (tr.querySelector("td") || tr).appendChild(b);
      }
    }
    return h;
  }
  function showHighlight(last) {
    const h = applyHighlight(last);
    const legend = mhqLegend(last).map(l => `<div class="line"><span style="display:inline-block;width:12px;height:12px;background:${l.color};border:1px solid #888"></span> ${esc(l.text)}${l.ok ? "" : " — не завершена"}</div>`).join("");
    const miss = h.missing.length ? `<div class="line warn">Не найдены на этой странице списка (${h.missing.length}): ${esc(h.missing.join(", "))}. Если их много — переключите «Записей на странице».</div>` : "";
    setPanel(`<div class="line ok">✔ Очередь выполнена: созданы заготовки транзакций.</div>${legend}${miss}` +
      `<div class="row"><button id="qclear">Снять подсветку</button></div>`);
    panel.getElementById("qclear").onclick = () => { dropLast(); clearHighlight(); setPanel('<div class="line muted">Подсветка снята.</div>'); };
  }
  function clearHighlight() {
    if (observer) { observer.disconnect(); observer = null; }
    for (const tr of rowEls()) {
      tr.style.removeProperty("background");
      tr.querySelectorAll("td").forEach(td => td.style.removeProperty("background"));
      tr.querySelectorAll(".mhq-badge").forEach(b => b.remove());
    }
  }
  // Подсветка держится, пока созданные транзакции не отправлены: каждый раз, когда список неотправленных перерисовывается
  function watchUnsent() {
    const last = loadLast();
    if (!last || mhqLastExpired(last, now()) || observer) return;
    let timer = null;
    const run = () => { if (isUnsentTable()) applyHighlight(last); };
    observer = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(run, 200); });
    observer.observe(document.body, {childList: true, subtree: true});
    run();
  }

  // ---------- вызовы из day_run.js ----------
  function takeAuto(pk) {
    const a = autoFlag; autoFlag = false;
    const st = live(), cur = st && mhqCurrent(st);
    return !!(a && st && st.stage === "fill" && cur && String(cur.pk) === String(pk));
  }
  function onDayDone(pk) {
    const st = live(), cur = st && mhqCurrent(st);
    if (!st || st.stage !== "fill" || !cur || (pk && cur.pk && String(cur.pk) !== String(pk))) return false;
    const next = save(mhqOnDone(st, now()));
    renderActive(next);
    setTimeout(() => { location.href = MHQ_LIST_URL; }, 1500);   // на списке очередь продолжится: следующий шаблон или финал
    return true;
  }
  function onDayStop(reason) {
    const st = live(), cur = st && mhqCurrent(st);
    if (!st || st.stage !== "fill" || !cur) return false;
    renderActive(save(mhqPause(st, reason || "остановлено", now())));
    return true;
  }

  // старт на каждой странице Меркурия
  setTimeout(() => { try { step(); } catch (e) {} }, 400);
  return {active: () => !!live(), takeAuto, onDayDone, onDayStop};
})();
