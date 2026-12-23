"""Расширение: все файлы из manifest.json существуют, а порядок подключения скриптов не ломает общие функции."""
import json
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"


def _manifest():
    return json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))


def _scripts():
    out = [_manifest()["background"]["service_worker"]]
    for cs in _manifest()["content_scripts"]:
        out += cs["js"]
    return out


def test_every_file_in_manifest_exists():
    missing = [p for p in _scripts() if not (EXT / p).is_file()]
    popup = _manifest()["action"]["default_popup"]
    if not (EXT / popup).is_file():
        missing.append(popup)
    assert not missing, f"в manifest.json указаны, но не лежат в extension/: {missing}"


def test_shared_functions_are_defined_before_they_are_used():
    """Скрипты расширения делят одну область видимости: функция должна быть объявлена в файле, который подключён раньше."""
    order = _manifest()["content_scripts"][-1]["js"]
    text = {name: (EXT / name).read_text(encoding="utf-8") for name in order}
    for name, fn in (("error_watch.js", "mhBeep"), ("day_logic.js", "mhDayParseLine"), ("day_logic.js", "mhDayMarkBlocker"), ("raw_logic.js", "mhRawOpenRow"), ("raw_logic.js", "mhRawStableTable")):
        assert re.search(rf"function\s+{fn}\b", text[name]), f"{fn} не объявлена в {name}"
        for user in order:
            if user != name and re.search(rf"\b{fn}\(", text[user]):
                assert order.index(name) < order.index(user), f"{name} должен подключаться раньше {user}"
