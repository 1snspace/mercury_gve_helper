"""Одноразовый скрипт: «Настройки → Оформление» (тема, акцентный цвет, стиль кнопок, фон, свои звуки).
  * app/ext_api.py: подключается appearance.py (/theme.css, /api/appearance, загрузка звуков);
  * extension/background.js и offscreen.js: расширение играет загруженный в настройках звук (если он есть), иначе встроенный сигнал;
  * extension/manifest.json: версия 1.9.0.
Запуск из корня проекта:  python appearance_patch.py   (после проверки файл можно удалить)
Нужны также app/appearance.py, новый app/chrome.py и тесты tests/test_appearance.py, tests_js/offscreen.test.js.
Каждая замена проверяется: нет текста или он не один - файл не меняется, скрипт сообщает. Повторный запуск безопасен."""
import sys

EDITS = [
    ("app/ext_api.py", [
        ("импорт", "from .backup import router as backup_router\n",
         "from .backup import router as backup_router\nfrom .appearance import router as appearance_router\n", "once"),
        ("маршруты оформления", "app.include_router(backup_router)\n", "app.include_router(backup_router)\napp.include_router(appearance_router)\n", "once"),
    ]),
    ("extension/background.js", [
        ("свой звук: расширение спрашивает у сервиса и передаёт адрес файла",
         """  await ensureOffscreen();
  chrome.runtime.sendMessage({target: "offscreen", kind}).catch(() => {});
  return {ok: true};""",
         """  // Свой звук из «Настройки → Оформление»: сервис знает, загружен ли файл, расширение играет его по адресу сервиса
  let url = "";
  try {
    const ap = await call("/api/appearance", {cache: "no-store"});
    const own = ap && ap.sounds && ap.sounds[kind];
    if (own) url = API + "/api/sound/" + kind + "?v=" + own.v;
  } catch (e) {}
  await ensureOffscreen();
  chrome.runtime.sendMessage({target: "offscreen", kind, url}).catch(() => {});
  return {ok: true};""", "once"),
    ]),
    ("extension/offscreen.js", [
        ("играть файл с адреса сервиса, при сбое - прежний порядок",
         """async function play(kind) {
  const own = await loadCustom(kind, fetch);""",
         """async function play(kind, url) {
  if (url) {                                                                  // звук, загруженный в «Настройки → Оформление»
    try {
      const r = await fetch(url, {cache: "no-store"});
      if (r && r.ok) { await playBlob(await r.blob()); return; }
    } catch (e) {}                                                            // сервис или файл недоступны: играем как раньше
  }
  const own = await loadCustom(kind, fetch);""", "once"),
        ("передача адреса из сообщения", "    play(m.kind);\n", "    play(m.kind, m.url);\n", "once"),
        ("экспорт для тестов", "module.exports = {wav, SOUNDS, loadCustom, custom};", "module.exports = {wav, SOUNDS, loadCustom, custom, play};", "once"),
    ]),
    ("extension/manifest.json", [("версия 1.9.0", '"version": "1.8.1"', '"version": "1.9.0"', "opt")]),
]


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
            if repl in new and n == 0:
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
