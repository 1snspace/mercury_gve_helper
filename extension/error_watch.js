// ===== Меркурий-помощник: звуковой сигнал об ошибке на любой странице прогона =====
// Раньше сигнал давал только скрипт «Весь день» на странице транзакции, а ошибки на странице добавления сырья или карточки
// проходили молча. Здесь сигнал подаётся, когда в панели помощника появляется ошибка или остановка, пока идёт прогон,
// и когда страница с активной очередью «зависла» (нет движения больше 2 минут).
// Подключается в manifest.json после template_cleanup.js и до day_run.js. Использует: ask() из content.js.
const MH_RUN_T = "mh_run_t", MH_BEEP_T = "mh_beep_t";
const MH_RUN_KEYS = ["mh_day", "mh_fill_queue", "mh_raw_plan", "mh_raw_freeze", "mh_del_queue"];
const MH_RUN_WINDOW = 15 * 60 * 1000, MH_STUCK_MS = 120 * 1000, MH_BEEP_GAP = 4000;
const mhRunActive = () => Date.now() - (+sessionStorage.getItem(MH_RUN_T) || 0) < MH_RUN_WINDOW;
const mhMarkRun = () => sessionStorage.setItem(MH_RUN_T, String(Date.now()));
const mhEndRun = () => sessionStorage.removeItem(MH_RUN_T);
function mhBeep(kind) {                       // не чаще раза в 4 секунды, чтобы два источника не играли подряд
  if (Date.now() - (+sessionStorage.getItem(MH_BEEP_T) || 0) < MH_BEEP_GAP) return;
  sessionStorage.setItem(MH_BEEP_T, String(Date.now()));
  try { ask("sound", {kind}); } catch (e) {}
}
(function () {
  if (MH_RUN_KEYS.some(k => sessionStorage.getItem(k))) mhMarkRun();
  const STOP_RE = /⏸|выберите вручную|остановил|не нашёл|не нашел|не найден|не удалось|не получен|не открылось|не сохранена|не принял|прерван/i;
  const SKIP_RE = /остановлено\. очередь сброшена/i;
  const seen = new WeakSet(), watched = new WeakSet();

  function check(node) {
    if (node && node.nodeType === 3) node = node.parentElement;
    if (!node || node.nodeType !== 1 || !mhRunActive()) return;
    if (node.closest && node.closest("#body")) return;            // результаты проверки разбирает «Весь день»
    const els = [node].concat([...node.querySelectorAll("*")]);
    for (const el of els) {
      if (seen.has(el) || !(el.classList.contains("error") || el.classList.contains("warn"))) continue;
      if (el.closest && el.closest("#body")) continue;
      const text = el.textContent || "";
      if (!text.trim() || SKIP_RE.test(text)) continue;
      if (el.classList.contains("error") || STOP_RE.test(text)) { seen.add(el); mhBeep("error"); return; }
    }
  }
  function attach(host) {
    const root = host && host.shadowRoot;
    if (!root || watched.has(root)) return;
    watched.add(root);
    new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(check))).observe(root, {childList: true, subtree: true});
  }
  function init() {
    if (!document.body) return;
    [...document.body.children].forEach(attach);
    new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(attach))).observe(document.body, {childList: true});
  }
  if (document.body) init(); else document.addEventListener("DOMContentLoaded", init);

  // страница с активной автоматической очередью не двигается больше 2 минут: Меркурий не отвечает или скрипт ждёт напрасно
  const AUTO = ["mh_fill_queue", "mh_raw_freeze"];
  if (AUTO.some(k => sessionStorage.getItem(k))) {
    setTimeout(() => { if (AUTO.some(k => sessionStorage.getItem(k))) mhBeep("error"); }, MH_STUCK_MS);
  }
})();
