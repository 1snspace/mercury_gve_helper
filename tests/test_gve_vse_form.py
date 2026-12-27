"""Страницы записи журнала и формы «Добавление ветсанэкспертизы» (gve_vse_form.js) и общий вид панелей."""
import json
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"


def _read(name):
    return (EXT / name).read_text(encoding="utf-8")


def _page_scripts():
    manifest = json.loads(_read("manifest.json"))
    return next(cs["js"] for cs in manifest["content_scripts"] if "content.js" in cs["js"])


def test_form_script_is_loaded_after_the_vse_panel():
    scripts = _page_scripts()
    assert scripts.index("gve_vse_form.js") > scripts.index("gve_vse.js")
    assert (EXT / "gve_vse_form.js").is_file()


def test_form_script_only_checks_and_never_saves_or_navigates():
    src = _read("gve_vse_form.js")
    for banned in (".click()", "submit", "location.href", "window.location", "location.assign", "location.replace", "ask("):
        assert banned not in src, banned


def test_form_script_works_on_the_two_pages_and_reads_the_saved_pick():
    src = _read("gve_vse_form.js")
    for part in ("showRealTrafficVUForm", "addExpertiseForm", "gve_vse_pick", 'input[name="weight"]', 'input[name="quantity"]',
                 "_action=addExpertiseForm", "_action=showVetSanExpertiseForm", "Поставить объём из акта"):
        assert part in src, part


def test_panel_saves_the_found_position_and_opens_the_record_by_a_plain_link():
    src = _read("gve_vse.js")
    assert "gve_vse_pick" in src and "_action=showRealTrafficVUForm&trafficPk=" in src
    assert re.search(r'<a style="\$\{LINK\}" href="', src)


def test_panel_fonts_are_larger():
    css = _read("content.js")
    assert "font:15px Arial" in css and "font:13px" not in css
