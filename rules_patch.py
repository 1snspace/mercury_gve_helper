"""Одноразовый скрипт: проверка правил и удобная страница «Настройки → Правила».
Подключает в app/ext_api.py модуль rules_check.py (/admin/api/rules/check). Остальное (rules_ui.py, chrome.py) подхватывается само.
Запуск из корня проекта:  python rules_patch.py   (после проверки файл можно удалить)
Каждая замена проверяется: нет текста или он не один - файл не меняется, скрипт сообщает. Повторный запуск безопасен."""
import sys

PATH = "app/ext_api.py"
EDITS = [
    ("импорт", "from .appearance import router as appearance_router\n",
     "from .appearance import router as appearance_router\nfrom .rules_check import router as rules_check_router\n"),
    ("маршруты проверки правил", "app.include_router(appearance_router)\n", "app.include_router(appearance_router)\napp.include_router(rules_check_router)\n"),
]


def main():
    try:
        with open(PATH, encoding="utf-8", newline="") as f:
            raw = f.read()
    except OSError as ex:
        print("НЕ УДАЛОСЬ ОТКРЫТЬ", PATH, ex)
        sys.exit(1)
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    new, bad = text, False
    for name, old, repl in EDITS:
        n = new.count(old)
        if repl in new:
            print("уже  ", name)
        elif n == 1:
            new = new.replace(old, repl)
            print("ок   ", name)
        else:
            print("ПРОПУЩЕНО", name, f"(найдено совпадений: {n})")
            bad = True
    if new != text:
        with open(PATH, "w", encoding="utf-8", newline="") as f:
            f.write(new.replace("\n", "\r\n") if crlf else new)
    sys.exit(1 if bad else 0)


main()
