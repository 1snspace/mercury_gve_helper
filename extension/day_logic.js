// ===== Меркурий-помощник: чистая логика «Автозаполнение» =====
// Только то, что можно проверить без страницы и без браузера: разбор строк транзакции, решения об отметках «Забиты»/«Заморожены»,
// тексты предупреждений перед запуском, разбор итога очереди карточек. Тесты: tests_js/day_logic.test.js.
// Подключается в manifest.json после error_watch.js и до day_run.js. Все имена начинаются с mhDay: общая область видимости.

const MH_DAY_LINE = /^(.+?)\s+-\s+(\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*(кг|шт)\.?$/i;
function mhDayToNum(s) { return parseFloat(String(s).replace(/[\s\u00a0]/g, "").replace(",", ".")); }

// «Язык мороженый - 12,5 кг» -> {name, volume, unit}; всё остальное -> null
function mhDayParseLine(text) {
  const m = String(text == null ? "" : text).match(MH_DAY_LINE);
  return m ? {name: m[1], volume: mhDayToNum(m[2]), unit: m[3].toLowerCase()} : null;
}

// Заморозка или парная продукция: больше половины строк «мороженая»
function mhDayIsFrozen(lines) {
  const ls = lines || [];
  const fr = ls.filter(l => /морож/i.test(l.name)).length;
  return ls.length > 0 && fr > ls.length / 2;
}

function mhDayList(items) { return items.map(x => "• " + x).join("\n"); }

// Какое поле отмечать на сервере и как оно называется для человека
function mhDayMarkField(frozen) {
  return frozen ? {field: "frozen", label: "Заморожены"} : {field: "slaughtered", label: "Забиты"};
}

// Почему отметку автоматически ставить нельзя ("" - можно)
function mhDayMarkBlocker(skipped, errs) {
  return skipped ? "есть пропущенные карточки"
    : errs == null ? "не удалось прочитать результат проверки транзакции"
    : errs > 0 ? `в проверке транзакции ошибок: ${errs}` : "";
}

// «ошибок: 3» в результате проверки транзакции: число или null, если строки нет (0 - это число, не «нет»)
function mhDayErrorCount(text) {
  const m = /ошибок:\s*(\d+)/.exec(String(text || ""));
  return m ? parseInt(m[1], 10) : null;
}

// В итоге очереди карточек «пропущено: N» пишется, только если что-то пропущено
function mhDayHasSkipped(cards) { return /пропущено:\s*\d+/.test(String(cards || "")); }

// Итог очереди: «✔ Готово. Заполнено…. Проверить транзакцию» -> только перечень по карточкам
function mhDayCards(text) {
  return String(text || "").replace(/^✔ Готово\.?\s*/, "").replace(/\s*Проверить транзакцию\s*$/, "");
}

function mhDayReportText(r) { return `Отчёт «Автозаполнение» ${r.when}\nАкт: ${r.label}\nСырьё: ${r.raw || "не добавлялось"}\nКарточки: ${r.cards}`; }

// Что делать после возврата со страницы добавления сырья
function mhDayAfterRaw(text, boxVisible) {
  const t = String(text || "");
  if (/^✔ Сырьё/.test(t)) return {action: "fill", note: t.replace(/\s*Нажмите «Проверить шаблон»\.?/, "")};
  if (boxVisible && t) return {action: "stop", html: "⚠ «Автозаполнение» остановлен после сырья. Исправьте и нажмите «Автозаполнение» ещё раз."};
  return {action: "stop", html: "«Автозаполнение» прерван: запись сырья не сохранена. Нажмите «Автозаполнение» ещё раз."};
}

// ---- сообщения проверки перед запуском: {warns, info} ----
function mhDayExtrasMessages(ex) {
  const warns = [], info = [];
  (ex.warnings || []).forEach(w => warns.push(w));
  const extras = ex.extras || [];
  if (extras.length) info.push(`Лишних строк (нет в акте): ${extras.length} — ${extras.map(e => e.name).join("; ")}. Они будут удалены при заполнении карточек.`);
  if ((ex.missing || []).length) warns.push("Есть в акте, но нет в транзакции: " + ex.missing.join("; "));
  return {warns, info};
}

// needLive: сырьё для заморозки не нужно, значит, нужно проверить живых животных
function mhDayFreezeMessages(rf) {
  const warns = [], info = [];
  if (!rf || rf.error) return {warns: ["Сырьё: " + (rf ? rf.error : "нет ответа")], info, needLive: false};
  if (!rf.frozen) return {warns, info, needLive: true};
  const needs = rf.needs || [], todo = needs.filter(n => !n.have);
  if (!needs.length) warns.push("Сырьё для заморозки: в акте нет значений.");
  needs.filter(n => !n.volume).forEach(n => warns.push(`Сырьё «${n.title}»: в акте нет объёма.`));
  info.push(todo.length ? `Сырьё для заморозки: добавить ${todo.length} из ${needs.length} (записи журнала за ${rf.date}).` : "Сырьё для заморозки уже добавлено.");
  return {warns, info, needLive: false};
}

function mhDayLiveMessages(rp) {
  const warns = [], info = [];
  if (!rp || rp.error) return {warns: ["Живые животные: " + (rp ? rp.error : "нет ответа")], info};
  if (rp.heads == null) warns.push("В акте нет числа голов: сырьё придётся добавить вручную.");
  else info.push(`Живые животные: ${rp.heads} голов, владелец ${rp.owner || "не указан"}. Вес и сохранение вводите вы.`);
  if (!rp.owner) warns.push("В акте не указан владелец животных.");
  return {warns, info};
}

// Текст окна подтверждения перед запуском
function mhDayConfirmText(actLabel, pf) {
  return "«Автозаполнение» по акту «" + actLabel + "»:\n\n" + (pf.info.length ? mhDayList(pf.info) + "\n\n" : "") +
    (pf.warns.length ? "Обратите внимание:\n" + mhDayList(pf.warns) + "\n\n" : "Замечаний нет.\n\n") +
    "Добавить сырьё и заполнить все карточки? Транзакцию скрипт не оформляет.";
}
