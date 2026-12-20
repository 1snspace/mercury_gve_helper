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
    const stop = (html, cls) => { mhClear(DAY_KEY); box.insertAdjacentHTML("beforeend", `<div class="xhead ${cls || "warn"}">${html}</div>`); box.style.display = ""; bodyEl.style.display = "none"; };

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

    $("xday").onclick = async () => {
      if (!MH.actId) { say("⚠ Акт не выбран. Нажмите значок расширения вверху браузера, выберите убойник и акт.", "warn"); return; }
      if (!confirm("«Весь день»: добавить сырьё и заполнить все карточки по акту «" + MH.actLabel + "»?\n\nТранзакцию скрипт не оформляет.")) return;
      mhClear(MH_SAVED_KEY);
      await rawStep();
    };

    // ---- продолжение после перехода между страницами ----
    const d = day();
    if (!d) { mhClear(DAY_KEY); return; }
    await sleep(1200);                                              // init() в template_cleanup.js успевает показать итог возврата
    if (d.stage === "raw") {
      const t = txt();
      if (/^✔ Сырьё/.test(t)) { const note = t.replace(/\s*Нажмите «Проверить шаблон»\.?/, ""); say("«Весь день»: сырьё готово, перехожу к карточкам…", "ok"); await sleep(800); await startFill(note); }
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
        const text = `Отчёт «Весь день» ${when}\nАкт: ${MH.actLabel}\nСырьё: ${d.raw || "не добавлялось"}\nКарточки: ${cards}`;
        try {
          const log = JSON.parse(localStorage.getItem("mh_day_log") || "[]");
          log.unshift({when, act: MH.actLabel, raw: d.raw || "", cards});
          localStorage.setItem("mh_day_log", JSON.stringify(log.slice(0, 60)));
        } catch (e) {}
        bodyEl.insertAdjacentHTML("beforebegin", `<div class="row" id="xrep"><div class="xrep"><b>Итог дня</b> · ${mhEsc(when)}<br>Акт: ${mhEsc(MH.actLabel)}<br>` +
          `Сырьё: ${mhEsc(d.raw || "не добавлялось")}<br>Карточки: ${mhEsc(cards)}<br><button id="xrepcopy">Скопировать отчёт</button></div></div>`);
        $("xrepcopy").onclick = async () => {
          try { await navigator.clipboard.writeText(text); $("xrepcopy").textContent = "Скопировано ✔"; }
          catch (e) { $("xrepcopy").textContent = "Не удалось скопировать"; }
        };
        await sleep(600); done.click();
      }
    }
  }
  loadMhState(() => { main(); });
})();
