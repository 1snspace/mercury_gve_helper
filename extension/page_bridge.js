// Меркурий-помощник: мост в «настоящий» мир страницы (world: MAIN).
// Ссылки вида <a href="javascript:openAddBlock();"> при нажатии из скрипта расширения выполняются не в мире страницы,
// и функция openAddBlock() там «не найдена». Этот скрипт перехватывает такие нажатия и вызывает функцию страницы сам.
(function () {
  if (window.__mhBridge) return;
  window.__mhBridge = true;
  const ALLOWED = ["openAddBlock", "addMarking"];          // «Упаковка: Добавить», «Сведения о маркировке: Добавить»
  const RE = /^\s*javascript:\s*([A-Za-z_$][\w$]*)\s*\(\s*\)\s*;?\s*$/;
  window.addEventListener("click", function (ev) {
    if (ev.isTrusted) return;                               // настоящие нажатия пользователя работают сами
    const a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!a || a.hasAttribute("onclick")) return;
    const m = RE.exec(a.getAttribute("href") || "");
    if (!m || ALLOWED.indexOf(m[1]) < 0) return;
    ev.preventDefault();
    const fn = window[m[1]];
    if (typeof fn === "function") {
      try { fn(); } catch (e) { console.warn("Меркурий-помощник: " + m[1] + "() завершилась ошибкой", e); }
    } else {
      console.warn("Меркурий-помощник: функция " + m[1] + "() на странице не найдена");
    }
  }, true);
})();
