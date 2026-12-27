"""Форма «Добавление показателя» (gve_vse_indicator.js): правило для шкур и камуса."""
import json
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"


def _read(name):
    return (EXT / name).read_text(encoding="utf-8")


def _page_scripts():
    manifest = json.loads(_read("manifest.json"))
    return next(cs["js"] for cs in manifest["content_scripts"] if "content.js" in cs["js"])


def test_indicator_script_is_loaded_after_the_form_script():
    scripts = _page_scripts()
    assert scripts.index("gve_vse_indicator.js") > scripts.index("gve_vse_form.js")
    assert (EXT / "gve_vse_indicator.js").is_file()


def test_indicator_script_never_saves_or_navigates():
    src = _read("gve_vse_indicator.js")
    for banned in (".click()", "submit", "doAction", "location.href", "window.location", "location.assign", "location.replace", "ask("):
        assert banned not in src, banned


def test_indicator_rule_for_hides_and_kamus():
    src = _read("gve_vse_indicator.js")
    for part in ("addExpertiseIndexForm", "органолептическое исследование шкур", "соответствует нд", "Для хранения и реализации",
                 "нормативное значение", "#indexPart", "#index", "#result", "factValue", "conclusion", "шкур", "камус"):
        assert part in src, part


def test_indicator_script_stops_when_the_reference_text_is_missing():
    src = _read("gve_vse_indicator.js")
    assert "не найден или пустой. Ничего не подставлено" in src
    assert "hits.length !== 1" in src
