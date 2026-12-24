"""Одноразовый скрипт: подключает очередь транзакций (этап 2) - файлы queue_logic.js и queue_run.js, связку с «Весь день», маршрут к сервису.
Запуск из корня проекта:  python add_queue_patch.py   (после проверки файл можно удалить)
Меняет extension/manifest.json (подключение файлов, версия 1.7.0), extension/background.js и extension/day_run.js.
Каждая замена проверяется: если текста нет или он встречается не один раз, файл для этой замены не меняется и скрипт сообщает об этом.
Нужны также extension/queue_logic.js, extension/queue_run.js, tests_js/queue_logic.test.js и обновлённые app/day_plan.py, app/plan.py."""
import sys

# (описание, что заменить, на что, необязательная замена: нет текста - не ошибка)
EDITS = {
    "extension/manifest.json": [
        ("подключение queue_logic.js и queue_run.js перед day_run.js",
         '        "day_logic.js",\n        "day_run.js"\n',
         '        "day_logic.js",\n        "queue_logic.js",\n        "queue_run.js",\n        "day_run.js"\n', False),
        ("версия 1.7.0 (после 1.6.3)", '"version": "1.6.3"', '"version": "1.7.0"', True),
        ("версия 1.7.0 (после 1.6.2)", '"version": "1.6.2"', '"version": "1.7.0"', True),
    ],
    "extension/background.js": [
        ("маршрут plan_queue",
         '    acts: async () => unwrap(await call("/api/acts"))\n',
         '    plan_queue: async () => unwrap(await call("/api/plan_queue")),\n    acts: async () => unwrap(await call("/api/acts"))\n', False),
    ],
    "extension/day_run.js": [
        ("заглушка очереди, если queue_run.js не загрузился",
         '  const DAY_KEY = "mh_day";\n',
         '  const DAY_KEY = "mh_day";\n'
         '  const Q = typeof mhQueue !== "undefined" ? mhQueue : {takeAuto: () => false, onDayDone: () => false, onDayStop: () => false};   // очередь транзакций (queue_run.js)\n', False),
        ("остановка «Весь день» останавливает очередь",
         'const stop = (html, cls) => { beep("error"); mhEndRun();',
         'const stop = (html, cls) => { beep("error"); Q.onDayStop(mhClean(html)); mhEndRun();', False),
        ("кнопку нажал сам скрипт очереди",
         '    $("xday").onclick = async () => {\n      say("«Весь день»: проверяю акт и транзакцию…");\n',
         '    $("xday").onclick = async () => {\n      const auto = Q.takeAuto(tx());                                // true - кнопку нажал скрипт очереди, а не человек\n'
         '      say("«Весь день»: проверяю акт и транзакцию…");\n', False),
        ("ошибки проверки останавливают очередь",
         '      if (pf.errors.length) { say("✖ " + pf.errors.map(mhEsc).join("<br>✖ "), "error"); return; }\n',
         '      if (pf.errors.length) { say("✖ " + pf.errors.map(mhEsc).join("<br>✖ "), "error"); Q.onDayStop(pf.errors.join("; ")); return; }\n', False),
        ("в очереди предупреждения решает человек, без них подтверждение не нужно",
         '      if (!confirm(mhDayConfirmText(MH.actLabel, pf))) return;\n',
         '      if (auto && pf.warns.length) { Q.onDayStop("предупреждения перед запуском: " + pf.warns.join("; ")); return; }   // сам не подтверждаю: решает человек\n'
         '      if (!auto && !confirm(mhDayConfirmText(MH.actLabel, pf))) return;\n', False),
        ("отметка не поставлена - очередь на паузе",
         '        if (why) { showBtn(why); beep("error"); }\n',
         '        if (why) { showBtn(why); beep("error"); Q.onDayStop(why); }\n', False),
        ("успех: очередь идёт дальше, звук будет в конце",
         'поставлена автоматически`; beep("done"); }',
         'поставлена автоматически`; if (!Q.onDayDone(tx())) beep("done"); }', False),
        ("сервис не принял отметку - очередь на паузе",
         '          catch (e) { showBtn("сервис не принял отметку (" + (e.message || e) + ")"); beep("error"); }\n',
         '          catch (e) { showBtn("сервис не принял отметку (" + (e.message || e) + ")"); beep("error"); Q.onDayStop("сервис не принял отметку: " + (e.message || e)); }\n', False),
        ("итог «Готово» не получен - очередь на паузе",
         '        beep("error"); mhEndRun();      // очередь карточек остановилась с ошибкой: итог «Готово» не получен\n',
         '        beep("error"); Q.onDayStop("«Весь день» остановился с ошибкой: итог «Готово» не получен"); mhEndRun();      // очередь карточек остановилась с ошибкой: итог «Готово» не получен\n', False),
    ],
}


def main():
    bad = False
    for path, edits in EDITS.items():
        try:
            with open(path, encoding="utf-8", newline="") as f:
                raw = f.read()
        except OSError as ex:
            print("НЕ УДАЛОСЬ ОТКРЫТЬ", path, ex)
            bad = True
            continue
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        new = text
        for name, old, repl, optional in edits:
            n = new.count(old)
            if repl in new:
                print("уже  ", path, "-", name)
            elif n == 1:
                new = new.replace(old, repl)
                print("ок   ", path, "-", name)
            elif optional and n == 0:
                print("нет  ", path, "-", name, "(не нужно)")
            else:
                print("ПРОПУЩЕНО", path, "-", name, f"(найдено совпадений: {n})")
                bad = True
        if new != text:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new.replace("\n", "\r\n") if crlf else new)
    sys.exit(1 if bad else 0)


main()
