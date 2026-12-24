"""Одноразовый скрипт: «Добавить сырьё» показывает живой вес из плана и запоминает его для страницы добавления сырья.
Запуск из корня проекта:  python add_weight_patch.py   (после проверки файл можно удалить)
Меняет extension/template_cleanup.js (две вставки). Каждая замена проверяется: нет текста или он не один - файл не меняется, скрипт сообщает."""
import sys

EDITS = {
    "extension/template_cleanup.js": [
        ("строка «Владелец... голов по акту» дополняется живым весом по плану",
         '`Владелец: <b>${mhEsc(res.owner || "не указан")}</b>, голов по акту: <b>${res.heads == null ? "нет в акте" : res.heads}</b></div>`;',
         '`Владелец: <b>${mhEsc(res.owner || "не указан")}</b>, голов по акту: <b>${res.heads == null ? "нет в акте" : res.heads}</b>` +\n'
         '        `, живой вес по плану: <b>${res.weight == null ? "не введён (вручную)" : mhFmt(res.weight) + " кг"}</b></div>`;'),
        ("вес запоминается вместе с остальными данными добавления сырья",
         'mhSave(MH_RAW_KEY, {tx: txPk(), heads: res.heads, owner: res.owner || "", label: res.label, stage: "search"});',
         'mhSave(MH_RAW_KEY, {tx: txPk(), heads: res.heads, weight: res.weight == null ? null : res.weight, owner: res.owner || "", label: res.label, stage: "search"});'),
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
