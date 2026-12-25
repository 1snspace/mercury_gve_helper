// Тесты day_logic.js: разбор строк транзакции, решения об отметках, тексты предупреждений «Автозаполнение».
// Запуск: node --test tests_js/
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const EXT = path.join(__dirname, "..", "extension");
const SOURCE = fs.readFileSync(path.join(EXT, "day_logic.js"), "utf8");
const ctx = vm.createContext({});
vm.runInContext(SOURCE, ctx);
// Результаты приходят из другого контекста vm: приводим объекты и массивы к обычным, чтобы assert.deepEqual их сравнивал
const plain = x => (x !== null && typeof x === "object" ? JSON.parse(JSON.stringify(x)) : x);
const L = Object.fromEntries(Object.keys(ctx).filter(k => typeof ctx[k] === "function").map(k => [k, (...a) => plain(ctx[k](...a))]));

// ---------- разбор строки «Название - объём единица» ----------
test("строка с запятой в числе и единицей кг", () => {
  assert.deepEqual({...L.mhDayParseLine("Язык мороженый - 12,5 кг")}, {name: "Язык мороженый", volume: 12.5, unit: "кг"});
});

test("штуки, точка после единицы и регистр единицы", () => {
  assert.deepEqual({...L.mhDayParseLine("Камус - 168 шт.")}, {name: "Камус", volume: 168, unit: "шт"});
  assert.equal(L.mhDayParseLine("Печень - 3 КГ").unit, "кг");
});

test("тысячи с пробелом и неразрывным пробелом", () => {
  assert.equal(L.mhDayParseLine("Оленина в тушах - 1 234,5 кг").volume, 1234.5);
  assert.equal(L.mhDayParseLine("Оленина в тушах - 1\u00a0234 кг").volume, 1234);
});

test("дефис внутри названия не ломает разбор", () => {
  const r = L.mhDayParseLine("Оленина свободная реализация - в тушах - 500 кг");
  assert.equal(r.name, "Оленина свободная реализация - в тушах");
  assert.equal(r.volume, 500);
});

test("строки не в формате и пустые значения дают null", () => {
  for (const t of ["Итого", "Язык - много кг", "", null, undefined, "Язык 12 кг", "Язык - 12 литров"]) {
    assert.equal(L.mhDayParseLine(t), null, String(t));
  }
});

// ---------- заморозка страницы ----------
test("заморозка: строго больше половины мороженых строк", () => {
  const names = (...a) => a.map(name => ({name}));
  assert.equal(L.mhDayIsFrozen(names("Язык мороженый", "Сердце мороженое", "Печень свежая")), true);
  assert.equal(L.mhDayIsFrozen(names("Язык мороженый", "Сердце свежее")), false);      // ровно половина - не заморозка
  assert.equal(L.mhDayIsFrozen(names("Оленина в тушах")), false);
  assert.equal(L.mhDayIsFrozen(names("ЯЗЫК МОРОЖЕНЫЙ")), true);
  assert.equal(L.mhDayIsFrozen([]), false);
  assert.equal(L.mhDayIsFrozen(null), false);
});

// ---------- какую отметку ставить ----------
test("поле отметки: заморожены для замороженной продукции, забиты для остального", () => {
  assert.deepEqual({...L.mhDayMarkField(true)}, {field: "frozen", label: "Заморожены"});
  assert.deepEqual({...L.mhDayMarkField(false)}, {field: "slaughtered", label: "Забиты"});
});

test("отметку автоматически ставят только без пропусков и без ошибок", () => {
  assert.equal(L.mhDayMarkBlocker(false, 0), "");
  assert.equal(L.mhDayMarkBlocker(true, 0), "есть пропущенные карточки");
  assert.equal(L.mhDayMarkBlocker(true, null), "есть пропущенные карточки");     // пропуски важнее
  assert.equal(L.mhDayMarkBlocker(false, null), "не удалось прочитать результат проверки транзакции");
  assert.equal(L.mhDayMarkBlocker(false, 2), "в проверке транзакции ошибок: 2");
});

test("число ошибок: 0 - это число, а не отсутствие результата", () => {
  assert.equal(L.mhDayErrorCount("Проверка. ошибок: 3, предупреждений: 1"), 3);
  assert.equal(L.mhDayErrorCount("ошибок: 0"), 0);
  assert.equal(L.mhDayErrorCount("ошибок:   12"), 12);
  assert.equal(L.mhDayErrorCount("результат не показан"), null);
  assert.equal(L.mhDayErrorCount(null), null);
});

test("«пропущено» считается только при реальном пропуске (в итоге очереди пишется лишь тогда)", () => {
  assert.equal(L.mhDayHasSkipped("Заполнено и сохранено: 10, уже было верно: 2, пропущено: 1 (Язык)"), true);
  assert.equal(L.mhDayHasSkipped("Заполнено и сохранено: 10, уже было верно: 2"), false);
  assert.equal(L.mhDayHasSkipped(""), false);
});

// ---------- итог очереди и отчёт ----------
test("из итога очереди вырезается только перечень по карточкам", () => {
  const t = "✔ Готово. Заполнено и сохранено: 5, уже было верно: 1 Проверить транзакцию";
  assert.equal(L.mhDayCards(t), "Заполнено и сохранено: 5, уже было верно: 1");
  assert.equal(L.mhDayCards("✔ Готово.Заполнено: 1"), "Заполнено: 1");
});

test("текст отчёта", () => {
  const base = {when: "23.12.2026, 11:00", label: "Тазовский 10.12.2026", cards: "Заполнено: 5"};
  assert.equal(L.mhDayReportText({...base, raw: "Сырьё добавлено"}),
    "Отчёт «Автозаполнение» 23.12.2026, 11:00\nАкт: Тазовский 10.12.2026\nСырьё: Сырьё добавлено\nКарточки: Заполнено: 5");
  assert.match(L.mhDayReportText({...base, raw: ""}), /Сырьё: не добавлялось/);
});

// ---------- возврат со страницы сырья ----------
test("после успешного добавления сырья - переход к карточкам, лишняя подсказка вырезается", () => {
  const r = L.mhDayAfterRaw("✔ Сырьё в транзакции: 10 голов. Нажмите «Проверить шаблон».", true);
  assert.equal(r.action, "fill");
  assert.equal(r.note, "✔ Сырьё в транзакции: 10 голов.");
});

test("после возврата с другим сообщением - остановка с понятным текстом", () => {
  const warn = L.mhDayAfterRaw("⚠ В транзакции сырья 9 голов, по акту 10.", true);
  assert.equal(warn.action, "stop");
  assert.match(warn.html, /остановлен после сырья/);
  const none = L.mhDayAfterRaw("", false);
  assert.equal(none.action, "stop");
  assert.match(none.html, /запись сырья не сохранена/);
  assert.match(L.mhDayAfterRaw("что-то", false).html, /не сохранена/);        // панель скрыта: значит, сообщения не было
});

// ---------- сообщения проверки перед запуском ----------
test("лишние и недостающие строки", () => {
  const m = L.mhDayExtrasMessages({warnings: ["Предупреждение сервиса"], extras: [{name: "Язык"}, {name: "Сердце"}], missing: ["Печень", "Почки"]});
  assert.deepEqual(m.warns, ["Предупреждение сервиса", "Есть в акте, но нет в транзакции: Печень; Почки"]);
  assert.equal(m.info.length, 1);
  assert.match(m.info[0], /Лишних строк \(нет в акте\): 2 — Язык; Сердце\./);
  assert.deepEqual({...L.mhDayExtrasMessages({})}, {warns: [], info: []});
});

test("сырьё для заморозки: что добавить, нет объёма, нет значений", () => {
  const rf = {frozen: true, date: "10.12.2026", needs: [{title: "Язык", have: false, volume: 12}, {title: "Сердце", have: true, volume: 3}, {title: "Печень", have: false, volume: 0}]};
  const m = L.mhDayFreezeMessages(rf);
  assert.equal(m.needLive, false);
  assert.deepEqual(m.warns, ["Сырьё «Печень»: в акте нет объёма."]);
  assert.deepEqual(m.info, ["Сырьё для заморозки: добавить 2 из 3 (записи журнала за 10.12.2026)."]);
  assert.deepEqual(L.mhDayFreezeMessages({frozen: true, date: "d", needs: [{title: "Язык", have: true, volume: 1}]}).info, ["Сырьё для заморозки уже добавлено."]);
  assert.deepEqual(L.mhDayFreezeMessages({frozen: true, date: "d", needs: []}).warns, ["Сырьё для заморозки: в акте нет значений."]);
});

test("не заморозка: проверяем живых животных; ошибка сервиса - предупреждение, без проверки живых", () => {
  assert.equal(L.mhDayFreezeMessages({frozen: false}).needLive, true);
  const err = L.mhDayFreezeMessages({error: "нет акта"});
  assert.deepEqual(err.warns, ["Сырьё: нет акта"]);
  assert.equal(err.needLive, false);
  assert.deepEqual(L.mhDayFreezeMessages(null).warns, ["Сырьё: нет ответа"]);
});

test("живые животные: сообщения об акте", () => {
  assert.deepEqual({...L.mhDayLiveMessages({heads: 10, owner: "Иванов"})},
    {warns: [], info: ["Живые животные: 10 голов, владелец Иванов. Вес и сохранение вводите вы."]});
  const noHeads = L.mhDayLiveMessages({heads: null, owner: ""});
  assert.deepEqual(noHeads.warns, ["В акте нет числа голов: сырьё придётся добавить вручную.", "В акте не указан владелец животных."]);
  assert.match(L.mhDayLiveMessages({heads: 5}).info[0], /владелец не указан/);
  assert.deepEqual(L.mhDayLiveMessages(null).warns, ["Живые животные: нет ответа"]);
  assert.deepEqual(L.mhDayLiveMessages({error: "сбой"}).warns, ["Живые животные: сбой"]);
});

test("окно подтверждения: с замечаниями и без", () => {
  const clean = L.mhDayConfirmText("Тазовский 10.12.2026", {info: ["Всё хорошо"], warns: []});
  assert.match(clean, /^«Автозаполнение» по акту «Тазовский 10\.12\.2026»:\n\n• Всё хорошо\n\nЗамечаний нет\./);
  assert.match(clean, /Транзакцию скрипт не оформляет\.$/);
  const warn = L.mhDayConfirmText("А", {info: [], warns: ["раз", "два"]});
  assert.match(warn, /Обратите внимание:\n• раз\n• два\n\n/);
  assert.doesNotMatch(warn, /Замечаний нет/);
});

// ---------- общая сборка: day_run.js использует только то, что объявлено ----------
test("все функции mhDay*, которые вызывает day_run.js, объявлены в day_logic.js", () => {
  const used = new Set(fs.readFileSync(path.join(EXT, "day_run.js"), "utf8").match(/\bmhDay[A-Za-z]+/g) || []);
  const defined = new Set([...SOURCE.matchAll(/(?:function|const)\s+(mhDay[A-Za-z]+)/g)].map(m => m[1]));
  const missing = [...used].filter(n => !defined.has(n));
  assert.deepEqual(missing, []);
  assert.ok(used.size >= 8, "day_run.js должен использовать вынесенные функции");
});
