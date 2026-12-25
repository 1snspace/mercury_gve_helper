// ===== Меркурий-помощник: «Автозаполнение» — сырьё, затем карточки одной кнопкой =====
// Надстройка над кнопками template_cleanup.js: сама нажимает «Сырьё для заморозки» / «Добавить сырьё» и «Заполнить карточки»,
// продолжает работу после каждого перехода между страницами. Транзакцию не оформляет: «Оформить» нажимает человек.
// Подключается в manifest.json третьим файлом после content.js и template_cleanup.js.
(function () {
  const DAY_KEY = "mh_day";
  const Q = typeof mhQueue !== "undefined" ? mhQueue : {takeAuto: () => false, onDayDone: () => false, onDayStop: () => false};   // очередь транзакций (queue_run.js)
  const TTL = 3 * 60 * 60 * 1000;
  const tx = () => { const e = q('input[name="transactionPk"]'); return e ? e.value : ""; };
  const h4s = [...document.querySelectorAll("h4.fieldSetTitle")];
  const hasProd = h4s.some(h => mhClean(h.textContent).includes("Вырабатываемая продукция"));
  if (!hasProd || document.querySelector("#productNameList")) return;
  const tplFlag = q('input[name="template"]');
  if (/шаблон/i.test(mhClean((document.querySelector(".doc-header h1") || {}).textContent)) || (tplFlag && tplFlag.value === "true")) return;

  async function main() {
    let root = null;
    for (let i = 0; i < 40 && !root; i++) {
      const r = mhFindPanel("check", /шаблон/);
      if (r && r.getElementById("xfillall") && r.getElementById("xrawf")) root = r;
      else await sleep(250);
    }
    if (!root) return;
    const $ = id => root.getElementById(id);
    const box = $("xbox"), bodyEl = $("body");
    const txt = () => mhClean(box.textContent);
    const say = (html, cls) => { box.innerHTML = `<div class="xhead ${cls || "info"}">${html}</div>`; box.style.display = ""; bodyEl.style.display = "none"; };
    const day = () => { const d = mhLoad(DAY_KEY); return d && d.tx === tx() && Date.now() - d.t < TTL ? d : null; };
    const setDay = (stage, raw) => mhSave(DAY_KEY, {tx: tx(), stage, t: Date.now(), raw: raw || (day() || {}).raw || ""});
    const beep = mhBeep;     // сигнал: error_watch.js -> фоновая страница расширения
    const stop = (html, cls) => { beep("error"); Q.onDayStop(mhClean(html)); mhEndRun(); mhClear(DAY_KEY); box.insertAdjacentHTML("beforeend", `<div class="xhead ${cls || "warn"}">${html}</div>`); box.style.display = ""; bodyEl.style.display = "none"; };

    root.appendChild(Object.assign(document.createElement("style"), {textContent:
      "#xday{display:block;width:calc(100% - 4px);box-sizing:border-box;margin:6px 0 8px;padding:10px 14px;font:bold 16px Arial,sans-serif;letter-spacing:.5px;" +
      "background:#7a2a1d;color:#fff;border:2px solid #4a150c;border-radius:8px;box-shadow:0 2px 4px #0004;cursor:pointer}" +
      "#xday:hover{background:#9a3a28}#xday:active{transform:translateY(1px)}" +
      ".xrep{font-size:12px;line-height:1.35;margin:6px 0;padding:6px 8px;border:1px solid #7a2a1d;border-radius:6px;background:#fbf3f1}.xrep b{color:#7a2a1d}"}));
    $("check").parentElement.insertAdjacentHTML("beforebegin", '<div class="row"><button id="xday" title="Автозаполнение текущей транзакции: сырьё и все карточки одной кнопкой">▶ АВТОЗАПОЛНЕНИЕ</button></div>');

    async function startFill(rawNote) {
      setDay("fill", rawNote);
      $("xfillall").click();
      const run = await waitFor(() => $("xrun"), 6000);
      if (!run) { stop("⚠ «Автозаполнение»: не получилось показать план карточек. Нажмите «Заполнить карточки» вручную."); return; }
      run.click();
    }

    async function rawStep() {
      setDay("raw");
      say("«Автозаполнение»: готовлю сырьё…");
      $("xrawf").click();
      const out = await waitFor(() => $("xrfgo") || (/не заморозка|Всё сырьё уже добавлено|В акте нет значений|Акт не выбран/.test(txt()) ? box : null) || box.querySelector(".error"), 20000);
      if (!out) { stop("⚠ «Автозаполнение»: план сырья не получен."); return; }
      if (out.id === "xrfgo") { out.click(); return; }              // уходим на страницу добавления сырья, вернёмся сюда
      if (/Всё сырьё уже добавлено/.test(txt())) { await startFill("сырьё уже было в транзакции"); return; }
      if (/не заморозка/.test(txt())) { await liveStep(); return; }
      stop("⚠ «Автозаполнение» остановлен на сырье: " + mhEsc(txt()));
    }

    async function liveStep() {
      $("xraw").click();
      const out = await waitFor(() => $("xrawgo") || (/Уже в транзакции|нет числа голов|Не нашёл ссылку|Акт не выбран/.test(txt()) ? box : null) || box.querySelector(".error"), 20000);
      if (!out) { stop("⚠ «Автозаполнение»: план живых животных не получен."); return; }
      const ok = box.querySelector(".xl.ok");
      if (ok && /Уже в транзакции/.test(ok.textContent)) { await startFill("сырьё уже было в транзакции: " + mhClean(ok.textContent)); return; }
      if (out.id === "xrawgo") { out.click(); return; }
      stop("⚠ «Автозаполнение» остановлен на живых животных: " + mhEsc(txt()));
    }

    // ---- проверка акта и транзакции перед запуском ----
    function readSection(titlePart) {
      const h = [...document.querySelectorAll("h4.fieldSetTitle")].find(x => mhClean(x.textContent).includes(titlePart));
      const out = [], tbl = h && h.nextElementSibling;
      if (!tbl) return out;
      for (const td of tbl.querySelectorAll("td")) {
        if (td.querySelector("table")) continue;
        const first = (td.innerText || "").split("\n").map(mhClean).find(x => x);
        const item = first && mhDayParseLine(first);
        if (item) out.push(item);
      }
      return out;
    }
    async function preflight() {
      const errors = [], warns = [], info = [];
      if (!MH.actId) { errors.push("Акт не выбран. Нажмите значок расширения вверху браузера, выберите убойник и акт."); return {errors, warns, info}; }
      const lines = readSection("Вырабатываемая продукция"), rawLines = readSection("Сырье");
      if (!lines.length) { errors.push("В транзакции нет строк вырабатываемой продукции."); return {errors, warns, info}; }
      const ea = [...document.querySelectorAll("a")].find(a => /showEnterpriseAjax/.test(a.getAttribute("href") || ""));
      const ex = await ask("template_extras", {data: {enterprise: ea ? ea.textContent.trim() : "", actId: MH.actId, actScope: MH.actScope,
        point: MH.point, lines}});
      if (!ex || ex.error) { errors.push("Сервис не ответил по акту: " + (ex ? ex.error : "нет ответа (запущен ли сервис?)")); return {errors, warns, info}; }
      const add = m => { warns.push(...m.warns); info.push(...m.info); };
      add(mhDayExtrasMessages(ex));
      const rf = await ask("raw_freeze_plan", {data: {actId: MH.actId, actScope: MH.actScope, lines, rawLines}});
      const fm = mhDayFreezeMessages(rf);
      add(fm);
      if (fm.needLive) add(mhDayLiveMessages(await ask("raw_plan", {data: {actId: MH.actId, actScope: MH.actScope}})));
      return {errors, warns, info};
    }

    // Заморозка или парная продукция: по названиям строк «Вырабатываемая продукция» (mhDayIsFrozen в day_logic.js)
    const isFrozenPage = () => mhDayIsFrozen(readSection("Вырабатываемая продукция"));

    $("xday").onclick = async () => {
      const auto = Q.takeAuto(tx());                                // true - кнопку нажал скрипт очереди, а не человек
      say("«Автозаполнение»: проверяю акт и транзакцию…");
      const pf = await preflight();
      if (pf.errors.length) { say("✖ " + pf.errors.map(mhEsc).join("<br>✖ "), "error"); Q.onDayStop(pf.errors.join("; ")); return; }
      box.innerHTML = `<div class="xhead info">Проверка перед запуском: акт <b>${mhEsc(MH.actLabel)}</b></div>` +
        pf.info.map(x => `<div class="xl ok">✔ ${mhEsc(x)}</div>`).join("") + pf.warns.map(x => `<div class="xl warn">⚠ ${mhEsc(x)}</div>`).join("");
      if (auto && pf.warns.length) { Q.onDayStop("предупреждения перед запуском: " + pf.warns.join("; ")); return; }   // сам не подтверждаю: решает человек
      if (!auto && !confirm(mhDayConfirmText(MH.actLabel, pf))) return;
      mhClear(MH_SAVED_KEY);
      mhMarkRun();
      await rawStep();
    };

    // ---- продолжение после перехода между страницами ----
    const d = day();
    if (!d) { mhClear(DAY_KEY); return; }
    await sleep(1200);                                              // init() в template_cleanup.js успевает показать итог возврата
    if (d.stage === "raw") {
      const next = mhDayAfterRaw(txt(), box.style.display !== "none");
      if (next.action === "fill") { say("«Автозаполнение»: сырьё готово, перехожу к карточкам…", "ok"); await sleep(300); await startFill(next.note); }
      else stop(next.html);
      return;
    }
    if (d.stage === "fill") {
      if (mhLoad(MH_FILL_KEY)) { mhSave(DAY_KEY, Object.assign({}, d, {t: Date.now()})); return; }   // очередь идёт, ею управляет stepFill
      const done = $("xchk"), t = txt();
      mhClear(DAY_KEY);
      if (done && /^✔ Готово/.test(t)) {
        const when = new Date().toLocaleString("ru-RU");
        const cards = mhDayCards(t);
        let text = mhDayReportText({when, label: MH.actLabel, raw: d.raw, cards});
        try {
          const log = JSON.parse(localStorage.getItem("mh_day_log") || "[]");
          log.unshift({when, act: MH.actLabel, raw: d.raw || "", cards});
          localStorage.setItem("mh_day_log", JSON.stringify(log.slice(0, 60)));
        } catch (e) {}
        bodyEl.insertAdjacentHTML("beforebegin", `<div class="row" id="xrep"><div class="xrep"><b>Итог дня</b> · ${mhEsc(when)}<br>Акт: ${mhEsc(MH.actLabel)}<br>` +
          `Сырьё: ${mhEsc(d.raw || "не добавлялось")}<br>Карточки: ${mhEsc(cards)}<br><span id="xmark"></span><br><button id="xrepcopy">Скопировать отчёт</button></div></div>`);
        $("xrepcopy").onclick = async () => {
          try { await navigator.clipboard.writeText(text); $("xrepcopy").textContent = "Скопировано ✔"; }
          catch (e) { $("xrepcopy").textContent = "Не удалось скопировать"; }
        };
        await sleep(300); done.click();
        await sleep(1500);
        const found = await waitFor(() => { const n = mhDayErrorCount(mhClean(bodyEl.textContent)); return n == null ? null : {n}; }, 15000);   // объект, а не число: 0 ошибок - тоже результат
        const errs = found ? found.n : null;
        const {field, label} = mhDayMarkField(isFrozenPage());
        const mark = async () => {
          const r = await ask("mark_act", {data: {actId: MH.actId, actScope: MH.actScope, [field]: true}});
          if (!r || r.error || r.ok === false) throw new Error((r && r.error) || "нет ответа сервиса");
          try {          // план дня: какая часть оформлена (парное, пищевая или непищевая заморозка); сбой здесь работу не останавливает
            await ask("plan_done", {data: {actId: MH.actId, actScope: MH.actScope, lines: readSection("Вырабатываемая продукция"), frozen: isFrozenPage(), tx: tx()}});
          } catch (e) {}
          return r;
        };
        const mk = $("xmark");
        const showBtn = why => {
          mk.innerHTML = `⚠ Отметка «${label}» не поставлена: ${mhEsc(why)}. <button id="xmarkbtn">Отметить «${label}»</button>`;
          text += `\nОтметка «${label}»: не поставлена (${why})`;
          $("xmarkbtn").onclick = async () => {
            try { await mark(); mk.innerHTML = `✔ Отметка «${label}» поставлена кнопкой`; }
            catch (e) { mk.insertAdjacentHTML("beforeend", `<br><span class="error">Не удалось: ${mhEsc(e.message || e)}</span>`); }
          };
        };
        const why = mhDayMarkBlocker(mhDayHasSkipped(cards), errs);
        if (why) { showBtn(why); beep("error"); Q.onDayStop(why); }
        else {
          try { await mark(); mk.innerHTML = `✔ Отметка «${label}» поставлена автоматически`; text += `\nОтметка «${label}»: поставлена автоматически`; if (!Q.onDayDone(tx())) beep("done"); }
          catch (e) { showBtn("сервис не принял отметку (" + (e.message || e) + ")"); beep("error"); Q.onDayStop("сервис не принял отметку: " + (e.message || e)); }
        }
        mhEndRun();
      } else {
        beep("error"); Q.onDayStop("«Автозаполнение» остановился с ошибкой: итог «Готово» не получен"); mhEndRun();      // очередь карточек остановилась с ошибкой: итог «Готово» не получен
      }
    }
  }
  loadMhState(() => { main(); });
})();
