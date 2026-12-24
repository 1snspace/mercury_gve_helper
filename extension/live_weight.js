// ===== Меркурий-помощник: суммарный вес животных на странице «Добавление продукции» =====
// «Добавить сырьё» (template_cleanup.js) выбирает запись журнала «живые животные» и число голов. Вес животных раньше вписывал человек.
// Теперь, если вес введён на странице /plan (запоминается в mh_raw_plan при нажатии «Открыть добавление сырья»), он вписывается в поле
// «Суммарный вес животных (кг)», после паузы с кнопкой «Стоп» нажимается «Сохранить». Нет веса или что-то не сходится - ничего не трогаем,
// сообщаем причину, ввод остаётся за человеком (в очереди транзакций ещё и сигнал ошибки).
// Подключается в manifest.json после weight_logic.js и до day_run.js. Использует: q, setVal, sleep, ask, mhPanel (content.js),
// mhLoad (template_cleanup.js), MH_RAW_KEY, mhEsc, mhwDecide, mhwSaveButtonIndex, mhwErrors, mhwFmt (weight_logic.js).
(function () {
  if (!document.getElementById("contractAddForm") || !document.getElementById("realTrafficFindForm")) return;
  const r0 = mhLoad(MH_RAW_KEY);
  if (!r0 || r0.heads == null) return;                                // страницу открыли не из «Добавить сырьё» (живые животные)
  const DONE_KEY = "mh_raw_weight_done";
  const inQueue = () => typeof mhQueue !== "undefined" && mhQueue.active();
  const txOnPage = () => { const e = q('#contractAddForm input[name="transactionPk"]'); return e ? e.value : ""; };
  const sound = kind => { try { ask("sound", {kind}); } catch (e) {} };

  let root = null;
  function say(html, cls) {
    if (!root) {
      root = mhPanel("Меркурий-помощник: вес животных", 340, '<div class="row" id="wbody"></div>');
      const st = root.host.style;
      st.top = "auto"; st.bottom = "10px"; st.right = "10px";           // не закрывает окна других панелей справа сверху
    }
    root.getElementById("wbody").innerHTML = `<div class="line ${cls || "info"}">${html}</div>`;
    return root;
  }

  async function main() {
    const t0 = Date.now();
    let d;
    for (;;) {
      const r = mhLoad(MH_RAW_KEY);
      const f = document.getElementById("animal-total-weight"), hf = document.getElementById("input-weight");
      d = mhwDecide(r, {tx: txOnPage(), field: f ? f.value : null, heads: hf ? hf.value : null, waitedMs: Date.now() - t0,
        doneTx: sessionStorage.getItem(DONE_KEY)});
      if (d.action !== "wait") break;
      if (Date.now() - t0 > 20 * 60 * 1000) return;
      await sleep(400);
    }
    if (d.action === "skip") return;
    if (d.action === "manual") { say("⚠ " + mhEsc(d.reason), "warn"); if (inQueue()) sound("error"); return; }

    const r = mhLoad(MH_RAW_KEY), f = document.getElementById("animal-total-weight");
    setVal(f, d.value);
    f.dispatchEvent(new Event("blur", {bubbles: true}));
    await sleep(300);
    if (!String(f.value).trim()) { say("⚠ Не удалось вписать вес в поле: введите его вручную.", "error"); if (inQueue()) sound("error"); return; }
    sessionStorage.setItem(DONE_KEY, String(r.tx));

    const buttons = [...document.querySelectorAll("button.positive")];
    const save = buttons[mhwSaveButtonIndex(buttons.map(b => ({onclick: b.getAttribute("onclick") || ""})))];
    if (!save) { say(`✔ Вписал суммарный вес: ${mhEsc(mhwFmt(r.weight))} кг. Кнопку «Сохранить» не нашёл: нажмите её сами.`, "warn"); return; }

    let stopped = false;
    for (let left = 5; left > 0 && !stopped; left--) {
      say(`✔ Вписал суммарный вес: <b>${mhEsc(mhwFmt(r.weight))} кг</b> (${mhEsc(r.owner || "")}, голов: ${mhEsc(r.heads)}).<br>Сохраняю через ${left} с. ` +
        '<button id="wstop">Стоп</button>', "ok");
      root.getElementById("wstop").onclick = () => { stopped = true; };
      await sleep(1000);
    }
    if (stopped) { say("Остановлено: вес вписан, «Сохранить» нажмите сами.", "warn"); return; }
    say("Сохраняю…");
    save.click();
    await sleep(10000);                                                  // страница не сменилась - Меркурий не принял запись
    const errs = mhwErrors([...document.querySelectorAll("#contractAddForm .errorMessage, .message-error")].map(e => e.textContent));
    say("⚠ Меркурий не принял запись" + (errs.length ? ": " + errs.map(mhEsc).join("; ") : "") + ". Проверьте форму и нажмите «Сохранить» сами.", "error");
    if (inQueue()) sound("error");
  }

  main().catch(e => { say("⚠ Ошибка: " + mhEsc(e && e.message ? e.message : e), "error"); });
})();
