"""Расширение ГВЭ: состав файлов, порядок подключения, звук и отсутствие остатков ХС."""
import json
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"
ROOT = EXT.parent


def _read(name):
    return (EXT / name).read_text(encoding="utf-8")


def _manifest():
    return json.loads(_read("manifest.json"))


def _page_scripts():
    return next(cs["js"] for cs in _manifest()["content_scripts"] if "content.js" in cs["js"])


def test_every_file_in_manifest_exists():
    m = _manifest()
    names = [m["background"]["service_worker"]] + [p for cs in m["content_scripts"] for p in cs["js"]]
    missing = [p for p in names if not (EXT / p).is_file()]
    assert not missing, f"в manifest.json указаны, но не лежат в extension/: {missing}"
    assert "default_popup" not in m["action"]


def test_page_scripts_are_only_the_gve_ones_in_the_right_order():
    assert _page_scripts() == ["content.js", "error_watch.js", "gve_fill.js", "gve_vse.js", "gve_vse_form.js", "gve_vse_indicator.js",
                               "gve_vse_cancel.js", "gve_vse_conclusion.js"]


def test_mhbeep_is_declared_and_uses_the_sound_route():
    src = _read("error_watch.js")
    assert re.search(r"function\s+mhBeep\s*\(", src) and 'ask("sound"' in src


def test_background_keeps_sound_and_gve_routes_only():
    bg = _read("background.js")
    for route in ("sound:", "sound_note:", "gve_groups:", "gve_animals:", "gve_calc:", "gve_status:"):
        assert route in bg
    for gone in ("raw_plan", "raw_freeze", "check_template", "template_extras", "mark_act", "plan_done", "plan_queue", "check:", "expected:"):
        assert gone not in bg, gone
    assert not re.search(r"\bacts:", bg), "старый маршрут acts ХС"
    assert "async function playSound" in bg and "ensureOffscreen" in bg


def test_background_has_vse_routes_and_post_uses_helper_header():
    bg = _read("background.js")
    for route in ("gve_vse_acts:", "gve_vse_queue:", "gve_vse_match:"):
        assert route in bg
    assert 'postHelper(msg.data)))\n  };' in bg and "/api/gve/vse/match\", postHelper" in bg


def test_vse_panel_never_moves_to_the_next_position_by_itself():
    src = _read("gve_vse.js")
    for ask_type in ("gve_vse_acts", "gve_vse_queue", "gve_vse_match"):
        assert f'ask("{ask_type}"' in src
    assert ".click()" not in src and "submit" not in src


def test_the_icon_click_opens_the_start_page():
    assert "chrome.action.onClicked.addListener" in _read("background.js")
    assert re.search(r"async function openStartPage", _read("menu.js"))


def test_hs_files_are_removed():
    left = [n for n in ("day_logic.js", "day_run.js", "queue_logic.js", "queue_run.js", "raw_logic.js", "template_cleanup.js",
                        "weight_logic.js", "live_weight.js", "popup.js", "popup.html") if (EXT / n).exists()]
    assert not left, f"остатки ХС: {left}"
    for name in ("day_logic", "error_watch", "queue_logic", "queue_resume", "raw_logic", "weight_logic"):
        assert not (ROOT / "tests_js" / f"{name}.test.js").exists(), name
