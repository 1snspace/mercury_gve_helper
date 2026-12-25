// ===== Меркурий-помощник: чистая логика очереди транзакций =====
// Только то, что можно проверить без страницы и без браузера: состояние очереди, поиск шаблона в списке, поиск кнопки «Создать транзакцию»,
// подсветка созданных транзакций. Тесты: tests_js/queue_logic.test.js. Страницы Меркурия трогает queue_run.js.
// Подключается в manifest.json после day_logic.js и до queue_run.js. Все имена начинаются с mhq: общая область видимости.

const MHQ_KEY = "mh_queue";
const MHQ_LAST_KEY = "mh_queue_last";
const MHQ_TTL = 8 * 3600 * 1000;           // очередь старше восьми часов считается брошенной
const MHQ_LAST_TTL = 12 * 3600 * 1000;     // подсветка созданных транзакций держится двенадцать часов
const MHQ_LIST_URL = "/hs/operatorui?_action=listTransaction&formed=false&pageList=1&all=true&request=true&preview=true";
const MHQ_PARTS = {
  fresh: {title: "Парное", color: "#c8efc8"},
  food: {title: "Заморозка пищевая", color: "#cfe3fb"},
  nonfood: {title: "Заморозка непищевая", color: "#ffdcae"}
};

function mhqNorm(s) { return String(s == null ? "" : s).replace(/[\s\u00a0]+/g, " ").trim(); }
function mhqPartTitle(part) { return (MHQ_PARTS[part] || {title: String(part || "")}).title; }

// 2026-12-16 -> 16.12.2026
function mhqDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ""));
  return m ? `${m[3]}.${m[2]}.${m[1]}` : String(iso || "");
}

// ---------- состояние очереди ----------
// run - что запустили (убойник, день, режим), items - транзакции по порядку, opts.limit - сколько сделать (0 - все: «проба» делает одну)
function mhqNewState(run, items, opts, now) {
  const o = opts || {};
  return {
    v: 1, run: run || {}, t: now, startedAt: now, stage: "templates", idx: 0, fillStarted: false, createTries: 0, paused: "",
    rowsPerPage: o.rowsPerPage > 0 ? o.rowsPerPage : 20,
    limit: o.limit > 0 ? o.limit : 0,
    items: (items || []).map(i => Object.assign({}, i, {status: "wait", pk: ""}))
  };
}
function mhqTotal(st) { const n = st.items.length; return st.limit > 0 ? Math.min(n, st.limit) : n; }
function mhqCurrent(st) { return st && st.idx < mhqTotal(st) ? st.items[st.idx] : null; }
function mhqExpired(st, now) { return !st || !st.t || now - st.t > MHQ_TTL; }

function mhqPatchCurrent(st, patch) {
  const items = st.items.map((it, i) => (i === st.idx ? Object.assign({}, it, patch) : it));
  return items;
}
// транзакция создана из шаблона: запоминаем её номер, дальше «Весь день»
function mhqOnCreated(st, pk, now) {
  return Object.assign({}, st, {t: now, stage: "fill", fillStarted: false, createTries: 0, paused: "", items: mhqPatchCurrent(st, {status: "running", pk: String(pk || "")})});
}
function mhqOnDone(st, now) {
  const idx = st.idx + 1;
  const next = Object.assign({}, st, {t: now, idx, fillStarted: false, createTries: 0, paused: "", items: mhqPatchCurrent(st, {status: "done"})});
  next.stage = idx >= mhqTotal(next) ? "finish" : "templates";
  return next;
}
function mhqPause(st, reason, now) { return Object.assign({}, st, {t: now, paused: String(reason || "остановлено")}); }
// Продолжение после паузы. На этапе заполнения заново запускаем «Автозаполнение»: раньше флаг fillStarted молча блокировал шаг,
// и «Повторить шаг» ничего не делал. Счётчик нажатий «Создать транзакцию» тоже сбрасывается.
function mhqResume(st, now) { return Object.assign({}, st, {t: now, paused: "", fillStarted: false, createTries: 0}); }

// Подпись кнопки запуска очереди по виду запуска: «▶ Весь день: зарезка» или «▶ Весь день: заморозка»
function mhqStartLabel(run) {
  const mode = String((run && run.mode_title) || "").trim().toLowerCase();
  return "▶ Весь день" + (mode ? ": " + mode : "");
}

// Страница транзакции по номеру
function mhqTxUrl(pk) { return pk ? `/hs/operatorui?_action=showTransactionForm&transactionPk=${encodeURIComponent(pk)}&pageList=&all=true` : ""; }

// Куда перейти после «Продолжить»: очередь на этапе заполнения, а открыта не страница текущей транзакции - вернуться к ней; "" - остаться
function mhqRetryTarget(st, pageTxPk, onTxPage) {
  const cur = mhqCurrent(st);
  if (!st || st.stage !== "fill" || !cur || !cur.pk) return "";
  if (onTxPage && String(pageTxPk) === String(cur.pk)) return "";
  return mhqTxUrl(cur.pk);
}

function mhqProgressText(st) {
  const total = mhqTotal(st), cur = mhqCurrent(st);
  if (!cur) return `Готово: ${total} из ${total}`;
  return `Транзакция ${st.idx + 1} из ${total}: ${mhqPartTitle(cur.part)} · ${cur.label} · ${mhqDate(cur.day)}`;
}

// ---------- поиск шаблона в списке ----------
// rows: [{name, href}] - строки списка шаблонов. Совпадение точное (пробелы и регистр букв значимы только по краям и повторам пробелов)
function mhqFindTemplate(rows, name) {
  const want = mhqNorm(name);
  if (!want) return {error: "название шаблона не задано"};
  const hits = (rows || []).filter(r => mhqNorm(r.name) === want);
  if (!hits.length) return {error: `шаблон «${want}» не найден в списке`};
  if (hits.length > 1) return {error: `шаблонов с названием «${want}» несколько (${hits.length}): оставьте один или переименуйте`};
  return {row: hits[0]};
}

// ---------- кнопка «Создать транзакцию» ----------
// cands: [{text}] - все кнопки, ссылки и пункты меню на странице шаблона. Возвращает индекс лучшего или -1
function mhqFindCreate(cands) {
  const lowText = t => mhqNorm(t).toLowerCase().replace(/ё/g, "е");
  let best = -1, bestRank = 99;
  (cands || []).forEach((c, i) => {
    const t = lowText(c.text);
    const rank = t === "создать транзакцию" ? 0 : t.startsWith("создать транзакцию") ? 1 : t.includes("создать транзакцию") ? 2
      : /создат\S*\s+(транзакци|заявк)/.test(t) ? 3 : 99;
    if (rank < bestRank) { best = i; bestRank = rank; }
  });
  return bestRank < 99 ? best : -1;
}

// кнопки постраничной навигации: [{title, disabled}] -> индекс «следующая страница» или -1
function mhqNextPage(buttons) {
  return (buttons || []).findIndex(b => /следующ/i.test(b.title || "") && !b.disabled);
}

// ---------- подсветка созданных транзакций ----------
function mhqBadge(it) {
  const company = it.company && it.point === "tazovsky" ? ` (${it.company})` : "";
  return `${mhqPartTitle(it.part)} · ${it.label} · ${mhqDate(it.day)} · ${it.point_name || it.point}${company}`;
}

// что запомнить после сеанса: все транзакции, у которых уже есть номер
function mhqLast(st, now) {
  return {
    t: now, run: st.run,
    items: st.items.filter(i => i.pk).map(i => ({
      pk: i.pk, part: i.part, label: i.label, company: i.company, day: i.day, point: i.point, point_name: i.point_name,
      template: i.template, ok: i.status === "done"
    }))
  };
}
function mhqLastExpired(last, now) { return !last || !last.t || now - last.t > MHQ_LAST_TTL; }

// rowIds: id строк списка («tr13318495901»). -> какие строки покрасить и какие созданные транзакции в списке не нашлись
function mhqHighlights(last, rowIds) {
  const ids = new Set(rowIds || []);
  const rows = [], missing = [];
  for (const it of (last && last.items) || []) {
    if (ids.has("tr" + it.pk)) {
      const part = MHQ_PARTS[it.part] || {color: "#eee"};
      rows.push({id: "tr" + it.pk, pk: it.pk, color: part.color, part: it.part, ok: it.ok, text: mhqBadge(it) + (it.ok ? "" : " · НЕ ЗАВЕРШЕНА")});
    } else missing.push(it.pk);
  }
  return {rows, missing};
}

// строки легенды под панелью: по одной на созданную транзакцию
function mhqLegend(last) {
  return ((last && last.items) || []).map(it => ({color: (MHQ_PARTS[it.part] || {color: "#eee"}).color, pk: it.pk, text: mhqBadge(it), ok: it.ok}));
}

// сколько раз подряд нажимали «Создать транзакцию», а транзакции так и нет (3 - уже подозрительно)
function mhqCountCreateTry(st, now) { return Object.assign({}, st, {t: now, createTries: (st.createTries || 0) + 1}); }
function mhqTooManyTries(st) { return (st.createTries || 0) >= 3; }
function mhqStartedFill(st, now) { return Object.assign({}, st, {t: now, fillStarted: true}); }
function mhqToStage(st, stage, now) { return Object.assign({}, st, {t: now, stage, paused: ""}); }

// значок состояния транзакции в списке очереди
function mhqMark(it, isCurrent) { return it.status === "done" ? "✔" : it.status === "running" ? "▶" : isCurrent ? "▶" : "·"; }

// номер транзакции или шаблона из адреса ссылки: ...showTransactionForm&transactionPk=13318495901&pageList=1...
function mhqPkFromUrl(url) {
  const m = /[?&]transactionPk=(\d+)/.exec(String(url || ""));
  return m ? m[1] : "";
}

// Это список «Заявки - Неотправленные»? info: {headers: [...], title: "...", rows: [{unsent: true|false}]}.
// Смотрим на сами строки (у неотправленных ячейка статуса с классом transactionStatus3): заголовки столбцов у разных списков одинаковые,
// а страница «Транзакции» при входе показывает другой список. Без строк решает заголовок страницы.
function mhqIsUnsentList(info) {
  const i = info || {};
  if (!(i.headers || []).includes("Статус")) return false;
  const rows = i.rows || [];
  if (rows.length) return rows.every(r => r.unsent);
  return /неотправленн/i.test(i.title || "");
}

// Живой вес по плану для строки очереди: только у парного. null - у заморозки вес не нужен
function mhqWeightNote(it) {
  if (!it || it.part !== "fresh") return null;
  if (it.live_weight == null) return {ok: false, text: "вес не введён: на сырье потребуется ввод вручную"};
  return {ok: true, text: `живой вес ${String(it.live_weight).replace(".", ",")} кг`};
}
