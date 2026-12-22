"""Одноразовый скрипт: убирает лишние паузы в extension/content.js и extension/template_cleanup.js.
Запуск из корня проекта:  python speedup_patch.py   (после проверки файл можно удалить)
Каждая замена проверяется: если текста нет или он встречается не один раз, файл не меняется и скрипт сообщает об этом."""
import sys

EDITS = {
    "extension/content.js": [
        ("опрос ожидания 150 -> 60 мс",
         "if (v) return v; await sleep(150); }", "if (v) return v; await sleep(60); }"),
        ("пауза перед выбором уровня упаковки 400 -> 150 мс",
         '    await sleep(400);\n    const lvl = await setPlainSelect(q("#levelList")',
         '    await sleep(150);\n    const lvl = await setPlainSelect(q("#levelList")'),
        ("после «Сохранить» в окне упаковки: ждём закрытия окна вместо 600 мс",
         '    q("#savePacking").click();\n    await sleep(600);',
         '    q("#savePacking").click();\n    await waitFor(() => { const d = q("#packingBlock"); return !(d && d.offsetParent); }, 1500);\n    await sleep(100);'),
        ("после выбора в списке 300 -> 120 мс",
         '    li.dispatchEvent(new MouseEvent("click", {bubbles: true, button: 0}));\n    await sleep(300);\n    return text;',
         '    li.dispatchEvent(new MouseEvent("click", {bubbles: true, button: 0}));\n    await sleep(120);\n    return text;'),
    ],
    "extension/template_cleanup.js": [
        ("пауза перед каждой карточкой 1500 -> 300 мс",
         "      await sleep(1500);\n      return !stopped;", "      await sleep(300);\n      return !stopped;"),
    ],
}

def main():
    bad = False
    for path, edits in EDITS.items():
        try:
            with open(path, encoding="utf-8", newline="") as f:
                raw = f.read()
            crlf = "\r\n" in raw
            text = raw.replace("\r\n", "\n")
        except OSError as ex:
            print("НЕ УДАЛОСЬ ОТКРЫТЬ", path, ex); bad = True; continue
        new = text
        for name, old, repl in edits:
            n = new.count(old)
            if n == 1:
                new = new.replace(old, repl); print("ок   ", path, "-", name)
            elif repl in new:
                print("уже  ", path, "-", name)
            else:
                print("ПРОПУЩЕНО", path, "-", name, f"(найдено совпадений: {n})"); bad = True
        if new != text:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(new.replace("\n", "\r\n") if crlf else new)
    sys.exit(1 if bad else 0)

main()
