"""Одноразовый скрипт: подключает «План дня» (страница /plan, кнопка на главной, сообщение расширения «транзакция оформлена»).
Запуск из корня проекта:  python add_plan_patch.py   (после проверки файл можно удалить)
Меняет app/home.py, app/ext_api.py, extension/background.js, extension/day_run.js и версию в extension/manifest.json (1.6.3).
Каждая замена проверяется: если текста нет или он встречается не один раз, файл для этой замены не меняется и скрипт сообщает об этом.
Нужны также app/day_plan.py и app/plan.py."""
import sys

EDITS = {
    "app/home.py": [
        ("кнопка «План дня» на главной странице",
         "Отчёт для научной работы</a>\"",
         "Отчёт для научной работы</a>\"\n            \"<a class='b' href='/plan'>План дня</a>\""),
    ],
    "app/ext_api.py": [
        ("импорт роутера",
         "from .science import router as science_router\n",
         "from .science import router as science_router\nfrom .plan import router as plan_router\n"),
        ("подключение роутера",
         "app.include_router(science_router)\n",
         "app.include_router(science_router)\napp.include_router(plan_router)\n"),
    ],
    "extension/background.js": [
        ("маршрут plan_done",
         "    mark_act: async () => unwrap(await call(\"/admin/api/mark-act\", post(msg.data))),\n",
         "    mark_act: async () => unwrap(await call(\"/admin/api/mark-act\", post(msg.data))),\n"
         "    plan_done: async () => unwrap(await call(\"/api/plan_done\", post(msg.data))),\n"),
    ],
    "extension/day_run.js": [
        ("«Весь день» сообщает плану, какая часть оформлена",
         "          if (!r || r.error || r.ok === false) throw new Error((r && r.error) || \"нет ответа сервиса\");\n          return r;\n",
         "          if (!r || r.error || r.ok === false) throw new Error((r && r.error) || \"нет ответа сервиса\");\n"
         "          try {          // план дня: какая часть оформлена (парное, пищевая или непищевая заморозка); сбой здесь работу не останавливает\n"
         "            await ask(\"plan_done\", {data: {actId: MH.actId, actScope: MH.actScope, lines: readSection(\"Вырабатываемая продукция\"), frozen: isFrozenPage(), tx: tx()}});\n"
         "          } catch (e) {}\n"
         "          return r;\n"),
    ],
    "extension/manifest.json": [
        ("версия расширения 1.6.3", "\"version\": \"1.6.2\"", "\"version\": \"1.6.3\""),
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
        for name, old, repl in edits:
            n = new.count(old)
            if repl in new:
                print("уже  ", path, "-", name)
            elif n == 1:
                new = new.replace(old, repl)
                print("ок   ", path, "-", name)
            else:
                print("ПРОПУЩЕНО", path, "-", name, f"(найдено совпадений: {n})")
                bad = True
        if new != text:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new.replace("\n", "\r\n") if crlf else new)
    sys.exit(1 if bad else 0)


main()
