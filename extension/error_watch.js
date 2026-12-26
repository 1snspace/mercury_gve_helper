// ===== ГВЭ-помощник: звуковой сигнал на странице Меркурия =====
// Оставлена только функция mhBeep(kind): kind = "done" или "error". Сигнал играет фоновая страница расширения
// (background.js -> offscreen.html), свой звук берётся из «Настройки → Оформление». Не чаще раза в 4 секунды.
// Подключается в manifest.json после content.js (использует ask()).
const MH_BEEP_T = "mh_beep_t", MH_BEEP_GAP = 4000;
function mhBeep(kind) {
  if (Date.now() - (+sessionStorage.getItem(MH_BEEP_T) || 0) < MH_BEEP_GAP) return;
  sessionStorage.setItem(MH_BEEP_T, String(Date.now()));
  try { ask("sound", {kind}); } catch (e) {}
}
