"""Одноразовый скрипт: подключает отчёт для научной работы (кнопка на главной странице и страницы /nauka, /nauka.xlsx).
Запуск из корня проекта:  python add_science_patch.py   (после проверки файл можно удалить)
Меняет app/home.py (кнопка рядом с отчётом для бухгалтера) и app/ext_api.py (подключение роутера).
Каждая замена проверяется: если текста нет или он встречается не один раз, файл для этой замены не меняется и скрипт сообщает об этом.
Нужны также app/science_report.py и app/science.py."""
import sys

EDITS = {
    "app/home.py": [
        ("кнопка «Отчёт для научной работы» на главной странице",
         "Отчёт для сверки с бухгалтером</a>\"",
         "Отчёт для сверки с бухгалтером</a>\"\n            \"<a class='b' href='/nauka'>Отчёт для научной работы</a>\""),
    ],
    "app/ext_api.py": [
        ("импорт роутера",
         "from .home import router as home_router\n",
         "from .home import router as home_router\nfrom .science import router as science_router\n"),
        ("подключение роутера",
         "app.include_router(home_router)\n",
         "app.include_router(home_router)\napp.include_router(science_router)\n"),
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
