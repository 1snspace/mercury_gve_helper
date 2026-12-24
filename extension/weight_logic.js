// ===== Меркурий-помощник: чистая логика ввода живого веса животных =====
// Страница «Добавление продукции» (addVetDocumentForm) после выбора записи журнала «живые животные»: поле «Суммарный вес животных (кг)»
// (#animal-total-weight) и число голов (#input-weight). Здесь только решения, которые можно проверить без страницы; сама страница - live_weight.js.
// Тесты: tests_js/weight_logic.test.js. Подключается в manifest.json после queue_run.js и до day_run.js. Имена начинаются с mhw.

const MHW_WAIT_HEADS_MS = 8000;      // сколько ждать, пока число голов в форме станет равным акту (его вписывает «Добавить сырьё»)

// «3 333,5» -> 3333.5; пусто или не число -> null
function mhwNum(s) {
  const t = String(s == null ? "" : s).replace(/[\s\u00a0]/g, "").replace(",", ".");
  if (!t) return null;
  const v = Number(t);
  return isFinite(v) ? v : null;
}

const mhwFmt = v => String(v).replace(".", ",");

// r - сохранённое состояние «Добавить сырьё» {tx, heads, weight, ...}; page - {tx, field, heads, waitedMs, doneTx}:
// field - текст поля веса (null: формы выбранной записи ещё нет), heads - текст поля числа голов.
// -> {action: "wait" | "fill" | "manual" | "skip", value?, reason?}
function mhwDecide(r, page) {
  if (!r) return {action: "skip"};
  if (r.tx != null && page.tx && String(r.tx) !== String(page.tx)) return {action: "skip"};     // это не наша транзакция
  if (page.doneTx != null && String(page.doneTx) === String(r.tx)) return {action: "skip"};     // вес уже вписан на этой странице
  if (r.weight == null) return {action: "manual", reason: "живой вес не введён на странице /plan: введите суммарный вес животных вручную и нажмите «Сохранить»"};
  if (page.field == null) return {action: "wait"};
  if (String(page.field).trim() !== "") {
    const have = mhwNum(page.field);
    if (have === Number(r.weight)) return {action: "skip"};
    return {action: "manual", reason: `в поле уже указан вес ${page.field.trim()} кг, по плану ${mhwFmt(r.weight)} кг: оставил как есть`};
  }
  const heads = mhwNum(page.heads);
  if (r.heads != null && heads !== Number(r.heads)) {
    if ((page.waitedMs || 0) < MHW_WAIT_HEADS_MS) return {action: "wait"};
    return {action: "manual", reason: `число голов в форме (${heads == null ? "нет" : heads}) не совпадает с актом (${r.heads}): проверьте запись журнала и впишите вес вручную`};
  }
  return {action: "fill", value: String(r.weight)};
}

// кнопки «Сохранить» и «Сохранить и добавить еще»: [{onclick}] -> индекс обычной «Сохранить» или -1
function mhwSaveButtonIndex(buttons) {
  return (buttons || []).findIndex(b => /submitVetDocument\(\s*["']addVetDocument["']/.test(b.onclick || ""));
}

// тексты ошибок формы без повторов и пустых
function mhwErrors(texts) {
  const seen = [];
  for (const t of texts || []) {
    const s = String(t == null ? "" : t).replace(/[\s\u00a0]+/g, " ").trim();
    if (s && !seen.includes(s)) seen.push(s);
  }
  return seen;
}
