// ===== Меркурий-помощник: «Весь день» — сырьё, затем карточки одной кнопкой =====
// Надстройка над кнопками template_cleanup.js: сама нажимает «Сырьё для заморозки» / «Добавить сырьё» и «Заполнить карточки»,
// продолжает работу после каждого перехода между страницами. Транзакцию не оформляет: «Оформить» нажимает человек.
// Подключается в manifest.json третьим файлом после content.js и template_cleanup.js.
(function () {
  const DAY_KEY = "mh_day";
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
    const stop = (html, cls) => { beep("error"); mhEndRun(); mhClear(DAY_KEY); box.insertAdjacentHTML("beforeend", `<div class="xhead ${cls || "warn"}">${html}</div>`); box.style.display = ""; bodyEl.style.display = "none"; };

    root.appendChild(Object.assign(document.createElement("style"), {textContent:
      "#xday{display:block;width:calc(100% - 4px);box-sizing:border-box;margin:6px 0 8px;padding:10px 14px;font:bold 16px Arial,sans-serif;letter-spacing:.5px;" +
      "background:#7a2a1d;color:#fff;border:2px solid #4a150c;border-radius:8px;box-shadow:0 2px 4px #0004;cursor:pointer}" +
      "#xday:hover{background:#9a3a28}#xday:active{transform:translateY(1px)}" +
      ".xrep{font-size:12px;line-height:1.35;margin:6px 0;padding:6px 8px;border:1px solid #7a2a1d;border-radius:6px;background:#fbf3f1}.xrep b{color:#7a2a1d}"}));
    $("check").parentElement.insertAdjacentHTML("beforebegin", '<div class="row"><button id="xday" title="Сырьё, затем все карточки одной кнопкой">▶ ВЕСЬ ДЕНЬ</button></div>');

    async function startFill(rawNote) {
      setDay("fill", rawNote);
      $("xfillall").click();
      const run = await waitFor(() => $("xrun"), 6000);
      if (!run) { stop("⚠ «Весь день»: не получилось показать план карточек. Нажмите «Заполнить карточки» вручную."); return; }
      run.click();
    }

    async function rawStep() {
      setDay("raw");
      say("«Весь день»: готовлю сырьё…");
      $("xrawf").click();
      const out = await waitFor(() => $("xrfgo") || (/не заморозка|Всё сырьё уже добавлено|В акте нет значений|Акт не выбран/.test(txt()) ? box : null) || box.querySelector(".error"), 20000);
      if (!out) { stop("⚠ «Весь день»: план сырья не получен."); return; }
      if (out.id === "xrfgo") { out.click(); return; }              // уходим на страницу добавления сырья, вернёмся сюда
      if (/Всё сырьё уже добавлено/.test(txt())) { await startFill("сырьё уже было в транзакции"); return; }
      if (/не заморозка/.test(txt())) { await liveStep(); return; }
      stop("⚠ «Весь день» остановлен на сырье: " + mhEsc(txt()));
    }

    async function liveStep() {
      $("xraw").click();
      const out = await waitFor(() => $("xrawgo") || (/Уже в транзакции|нет числа голов|Не нашёл ссылку|Акт не выбран/.test(txt()) ? box : null) || box.querySelector(".error"), 20000);
      if (!out) { stop("⚠ «Весь день»: план живых животных не получен."); return; }
      const ok = box.querySelector(".xl.ok");
      if (ok && /Уже в транзакции/.test(ok.textContent)) { await startFill("сырьё уже было в транзакции: " + mhClean(ok.textContent)); return; }
      if (out.id === "xrawgo") { out.click(); return; }
      stop("⚠ «Весь день» остановлен на живых животных: " + mhEsc(txt()));
    }

    // ---- проверка акта и транзакции перед запуском ----
    const LINE = /^(.+?)\s+-\s+(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*(кг|шт)\.?$/i;
    const toNum = s => parseFloat(String(s).replace(/[\s\u00a0]/g, "").replace(",", "."));
    function readSection(titlePart) {
      const h = [...document.querySelectorAll("h4.fieldSetTitle")].find(x => mhClean(x.textContent).includes(titlePart));
      const out = [], tbl = h && h.nextElementSibling;
      if (!tbl) return out;
      for (const td of tbl.querySelectorAll("td")) {
        if (td.querySelector("table")) continue;
        const first = (td.innerText || "").split("\n").map(mhClean).find(x => x);
        const m = first && first.match(LINE);
        if (m) out.push({name: m[1], volume: toNum(m[2]), unit: m[3].toLowerCase()});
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
      (ex.warnings || []).forEach(w => warns.push(w));
      const extras = ex.extras || [];
      if (extras.length) info.push(`Лишних строк (нет в акте): ${extras.length} — ${extras.map(e => e.name).join("; ")}. Они будут удалены при заполнении карточек.`);
      if ((ex.missing || []).length) warns.push("Есть в акте, но нет в транзакции: " + ex.missing.join("; "));
      const rf = await ask("raw_freeze_plan", {data: {actId: MH.actId, actScope: MH.actScope, lines, rawLines}});
      if (!rf || rf.error) { warns.push("Сырьё: " + (rf ? rf.error : "нет ответа")); }
      else if (rf.frozen) {
        const todo = (rf.needs || []).filter(n => !n.have);
        if (!(rf.needs || []).length) warns.push("Сырьё для заморозки: в акте нет значений.");
        (rf.needs || []).filter(n => !n.volume).forEach(n => warns.push(`Сырьё «${n.title}»: в акте нет объёма.`));
        info.push(todo.length ? `Сырьё для заморозки: добавить ${todo.length} из ${(rf.needs || []).length} (записи журнала за ${rf.date}).` : "Сырьё для заморозки уже добавлено.");
      } else {
        const rp = await ask("raw_plan", {data: {actId: MH.actId, actScope: MH.actScope}});
        if (!rp || rp.error) warns.push("Живые животные: " + (rp ? rp.error : "нет ответа"));
        else {
          if (rp.heads == null) warns.push("В акте нет числа голов: сырьё придётся добавить вручную.");
          else info.push(`Живые животные: ${rp.heads} голов, владелец ${rp.owner || "не указан"}. Вес и сохранение вводите вы.`);
          if (!rp.owner) warns.push("В акте не указан владелец животных.");
        }
      }
      return {errors, warns, info};
    }
    const list = a => a.map(x => "• " + x).join("\n");

    // Заморозка или парная продукция: по названиям строк «Вырабатываемая продукция» (больше половины «замороженная»)
    function isFrozenPage() {
      const ls = readSection("Вырабатываемая продукция");
      const fr = ls.filter(l => /морож/i.test(l.name)).length;
      return ls.length > 0 && fr > ls.length / 2;
    }
    // Почему отметку автоматически ставить нельзя ("" — можно)
    const markBlocker = (skipped, errs) => skipped ? "есть пропущенные карточки"
      : errs == null ? "не удалось прочитать результат проверки транзакции"
      : errs > 0 ? `в проверке транзакции ошибок: ${errs}` : "";

    $("xday").onclick = async () => {
      say("«Весь день»: проверяю акт и транзакцию…");
      const pf = await preflight();
      if (pf.errors.length) { say("✖ " + pf.errors.map(mhEsc).join("<br>✖ "), "error"); return; }
      box.innerHTML = `<div class="xhead info">Проверка перед запуском: акт <b>${mhEsc(MH.actLabel)}</b></div>` +
        pf.info.map(x => `<div class="xl ok">✔ ${mhEsc(x)}</div>`).join("") + pf.warns.map(x => `<div class="xl warn">⚠ ${mhEsc(x)}</div>`).join("");
      const msg = "«Весь день» по акту «" + MH.actLabel + "»:\n\n" + (pf.info.length ? list(pf.info) + "\n\n" : "") +
        (pf.warns.length ? "Обратите внимание:\n" + list(pf.warns) + "\n\n" : "Замечаний нет.\n\n") +
        "Добавить сырьё и заполнить все карточки? Транзакцию скрипт не оформляет.";
      if (!confirm(msg)) return;
      mhClear(MH_SAVED_KEY);
      mhMarkRun();
      await rawStep();
    };

    // ---- продолжение после перехода между страницами ----
    const d = day();
    if (!d) { mhClear(DAY_KEY); return; }
    await sleep(1200);                                              // init() в template_cleanup.js успевает показать итог возврата
    if (d.stage === "raw") {
      const t = txt();
      if (/^✔ Сырьё/.test(t)) { const note = t.replace(/\s*Нажмите «Проверить шаблон»\.?/, ""); say("«Весь день»: сырьё готово, перехожу к карточкам…", "ok"); await sleep(300); await startFill(note); }
      else if (box.style.display !== "none" && t) stop("⚠ «Весь день» остановлен после сырья. Исправьте и нажмите «Весь день» ещё раз.");
      else stop("«Весь день» прерван: запись сырья не сохранена. Нажмите «Весь день» ещё раз.");
      return;
    }
    if (d.stage === "fill") {
      if (mhLoad(MH_FILL_KEY)) { mhSave(DAY_KEY, Object.assign({}, d, {t: Date.now()})); return; }   // очередь идёт, ею управляет stepFill
      const done = $("xchk"), t = txt();
      mhClear(DAY_KEY);
      if (done && /^✔ Готово/.test(t)) {
        const when = new Date().toLocaleString("ru-RU");
        const cards = t.replace(/^✔ Готово\.?\s*/, "").replace(/\s*Проверить транзакцию\s*$/, "");
        let text = `Отчёт «Весь день» ${when}\nАкт: ${MH.actLabel}\nСырьё: ${d.raw || "не добавлялось"}\nКарточки: ${cards}`;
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
        const m = await waitFor(() => /ошибок:\s*(\d+)/.exec(mhClean(bodyEl.textContent)), 15000);
        const errs = m ? parseInt(m[1], 10) : null;
        const field = isFrozenPage() ? "frozen" : "slaughtered";
        const label = field === "frozen" ? "Заморожены" : "Забиты";
        const mark = async () => {
          const r = await ask("mark_act", {data: {actId: MH.actId, actScope: MH.actScope, [field]: true}});
          if (!r || r.error || r.ok === false) throw new Error((r && r.error) || "нет ответа сервиса");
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
        const why = markBlocker(/пропущено:\s*\d+/.test(cards), errs);
        if (why) { showBtn(why); beep("error"); }
        else {
          try { await mark(); mk.innerHTML = `✔ Отметка «${label}» поставлена автоматически`; text += `\nОтметка «${label}»: поставлена автоматически`; beep("done"); }
          catch (e) { showBtn("сервис не принял отметку (" + (e.message || e) + ")"); beep("error"); }
        }
        mhEndRun();
      } else {
        beep("error"); mhEndRun();      // очередь карточек остановилась с ошибкой: итог «Готово» не получен
      }
    }
  }
  loadMhState(() => { main(); });
})();
