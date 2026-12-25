"""Одноразовый скрипт: кнопки автозаполнения и очереди.
  * «▶ ВЕСЬ ДЕНЬ» в окне расширения теперь «▶ АВТОЗАПОЛНЕНИЕ» (заполнение текущей транзакции), тексты сообщений обновлены;
  * кнопка очереди «▶ Начать очередь» теперь «▶ Весь день: зарезка» или «▶ Весь день: заморозка» (по запуску со страницы /plan);
  * «Повторить шаг» -> «▶ Продолжить»: после ручного исправления очередь заново запускает автозаполнение текущей транзакции
    (раньше флаг fillStarted молча блокировал шаг, приходилось нажимать «ВЕСЬ ДЕНЬ» вручную) и возвращается к транзакции, если открыта другая страница.
Запуск из корня проекта:  python buttons_patch.py   (после проверки файл можно удалить)
Нужны также новые файлы tests_js/queue_resume.test.js и tests/test_buttons_wiring.py. Каждая замена проверяется: нет текста или он не один -
файл не меняется, скрипт сообщает. Повторный запуск безопасен."""
import sys

EDITS = [('extension/queue_logic.js',
  [('«Продолжить» перезапускает автозаполнение; подпись кнопки; возврат к транзакции',
    'function mhqResume(st, now) { return Object.assign({}, st, {t: now, paused: ""}); }',
    '// Продолжение после паузы. На этапе заполнения заново запускаем «Автозаполнение»: раньше флаг fillStarted молча блокировал шаг,\n'
    '// и «Повторить шаг» ничего не делал. Счётчик нажатий «Создать транзакцию» тоже сбрасывается.\n'
    'function mhqResume(st, now) { return Object.assign({}, st, {t: now, paused: "", fillStarted: false, createTries: 0}); }\n'
    '\n'
    '// Подпись кнопки запуска очереди по виду запуска: «▶ Весь день: зарезка» или «▶ Весь день: заморозка»\n'
    'function mhqStartLabel(run) {\n'
    '  const mode = String((run && run.mode_title) || "").trim().toLowerCase();\n'
    '  return "▶ Весь день" + (mode ? ": " + mode : "");\n'
    '}\n'
    '\n'
    '// Страница транзакции по номеру\n'
    'function mhqTxUrl(pk) { return pk ? `/hs/operatorui?_action=showTransactionForm&transactionPk=${encodeURIComponent(pk)}&pageList=&all=true` : '
    '""; }\n'
    '\n'
    '// Куда перейти после «Продолжить»: очередь на этапе заполнения, а открыта не страница текущей транзакции - вернуться к ней; "" - остаться\n'
    'function mhqRetryTarget(st, pageTxPk, onTxPage) {\n'
    '  const cur = mhqCurrent(st);\n'
    '  if (!st || st.stage !== "fill" || !cur || !cur.pk) return "";\n'
    '  if (onTxPage && String(pageTxPk) === String(cur.pk)) return "";\n'
    '  return mhqTxUrl(cur.pk);\n'
    '}',
    'once')]),
 ('extension/queue_run.js',
  [('текст и кнопка паузы',
    '    if (st.paused) html += `<div class="line error">⏸ ${esc(st.paused)}</div>` +\n'
    '      `<div class="line muted">Решите на странице вручную. Если транзакция уже создана, нажмите «▶ ВЕСЬ ДЕНЬ»: очередь продолжится сама. ` +\n'
    '      `Иначе — «Повторить шаг».</div><div class="row"><button id="qretry">Повторить шаг</button> <button id="qstop">Остановить '
    'очередь</button></div>`;\n',
    '    if (st.paused) html += `<div class="line error">⏸ ${esc(st.paused)}</div>` +\n'
    '      `<div class="line muted">Решите на странице вручную (например, добавьте в транзакцию нужную продукцию) и нажмите «▶ Продолжить»: ` +\n'
    '      `очередь заново запустит «▶ АВТОЗАПОЛНЕНИЕ» этой транзакции. Нажать «▶ АВТОЗАПОЛНЕНИЕ» самому тоже можно: очередь продолжится '
    'сама.</div>` +\n'
    '      `<div class="row"><button id="qretry">▶ Продолжить</button> <button id="qstop">Остановить очередь</button></div>`;\n',
    'once'),
   ('«Продолжить» возвращает к транзакции и запускает автозаполнение',
    '    if (retry) retry.onclick = () => { save(mhqResume(load() || st, now())); step(); };',
    '    if (retry) retry.onclick = () => {\n'
    '      const next = save(mhqResume(load() || st, now()));\n'
    '      const go = mhqRetryTarget(next, txPk(), isTransactionPage());      // очередь на этапе заполнения, а открыта другая страница: '
    'возвращаемся к транзакции\n'
    '      if (go) { location.href = go; return; }\n'
    '      step();\n'
    '    };',
    'once'),
   ('кнопка запуска очереди: «Весь день: зарезка/заморозка»',
    '<button id="qgo">▶ Начать очередь</button>',
    '<button id="qgo">${esc(mhqStartLabel(run))}</button>',
    'once'),
   ('прежние названия «ВЕСЬ ДЕНЬ» -> «АВТОЗАПОЛНЕНИЕ»', 'ВЕСЬ ДЕНЬ', 'АВТОЗАПОЛНЕНИЕ', 'all'),
   ('прежние названия «Весь день» -> «Автозаполнение»', '«Весь день»', '«Автозаполнение»', 'all')]),
 ('extension/day_run.js',
  [('подсказка кнопки',
    'title="Сырьё, затем все карточки одной кнопкой"',
    'title="Автозаполнение текущей транзакции: сырьё и все карточки одной кнопкой"',
    'once'),
   ('кнопка: ВЕСЬ ДЕНЬ -> АВТОЗАПОЛНЕНИЕ', 'ВЕСЬ ДЕНЬ', 'АВТОЗАПОЛНЕНИЕ', 'all'),
   ('сообщения: «Весь день» -> «Автозаполнение»', '«Весь день»', '«Автозаполнение»', 'all')]),
 ('extension/day_logic.js', [('сообщения: «Весь день» -> «Автозаполнение»', '«Весь день»', '«Автозаполнение»', 'all')]),
 ('tests_js/day_logic.test.js', [('тесты: «Весь день» -> «Автозаполнение»', '«Весь день»', '«Автозаполнение»', 'all')]),
 ('app/day_plan.py', [('тексты страницы /plan: «Весь день» -> «Автозаполнение»', '«Весь день»', '«Автозаполнение»', 'all')]),
 ('extension/manifest.json', [('версия 1.8.1', '"version": "1.8.0"', '"version": "1.8.1"', 'opt')])]


def main():
    bad = False
    for path, edits in EDITS:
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
        for name, old, repl, kind in edits:
            n = new.count(old)
            if kind == "all":
                if n:
                    new = new.replace(old, repl)
                    print("ок   ", path, "-", name, f"({n})")
                else:
                    print("уже  ", path, "-", name)
            elif repl in new and n == 0:
                print("уже  ", path, "-", name)
            elif n == 1:
                new = new.replace(old, repl)
                print("ок   ", path, "-", name)
            elif kind == "opt" and n == 0:
                print("нет  ", path, "-", name, "(не нужно)")
            else:
                print("ПРОПУЩЕНО", path, "-", name, f"(найдено совпадений: {n})")
                bad = True
        if new != text:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new.replace("\n", "\r\n") if crlf else new)
    sys.exit(1 if bad else 0)


main()
