// Меркурий-помощник: мост в «настоящий» мир страницы (world: MAIN).
// Ссылки вида <a href="javascript:openAddBlock();"> при нажатии из скрипта расширения выполняются не в мире страницы,
// и функция openAddBlock() там «не найдена». Этот скрипт перехватывает такие нажатия и вызывает функцию страницы сам.
// Разрешены только перечисленные функции и только простые аргументы (true, false, число, строка в кавычках).
(function () {
  if (window.__mhBridge) return;
  window.__mhBridge = true;
  const ALLOWED = ["openAddBlock", "addMarking",        // «Упаковка: Добавить», «Сведения о маркировке: Добавить»
    "onEnterMenu"];                                      // меню «Транзакции»: «Шаблоны», «Заявки - Неотправленные» (очередь, queue_run.js)
  const RE = /^\s*javascript:\s*([A-Za-z_$][\w$]*)\s*\(([^()]*)\)\s*;?\s*$/;

  // "false, 3, true" -> [false, 3, true]; null, если есть что-то кроме простых значений
  function parseArgs(text) {
    const s = String(text).trim();
    if (!s) return [];
    const out = [];
    for (const raw of s.split(",")) {
      const t = raw.trim();
      let m;
      if (t === "true") out.push(true);
      else if (t === "false") out.push(false);
      else if (/^-?\d+$/.test(t)) out.push(Number(t));
      else if ((m = /^(["'])([^"']*)\1$/.exec(t))) out.push(m[2]);
      else return null;
    }
    return out;
  }

  window.addEventListener("click", function (ev) {
    if (ev.isTrusted) return;                               // настоящие нажатия пользователя работают сами
    const a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
    if (!a || a.hasAttribute("onclick")) return;
    const m = RE.exec(a.getAttribute("href") || "");
    if (!m || ALLOWED.indexOf(m[1]) < 0) return;
    const args = parseArgs(m[2]);
    if (!args) return;
    ev.preventDefault();
    const fn = window[m[1]];
    if (typeof fn === "function") {
      try { fn.apply(window, args); } catch (e) { console.warn("Меркурий-помощник: " + m[1] + "() завершилась ошибкой", e); }
    } else {
      console.warn("Меркурий-помощник: функция " + m[1] + "() на странице не найдена");
    }
  }, true);
})();
