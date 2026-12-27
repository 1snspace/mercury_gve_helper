"""Страница «Просмотр информации о исследовании показателя» (gve_vse_cancel.js): только «Отмена» и только после сверки."""
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"


def _src():
    return (EXT / "gve_vse_cancel.js").read_text(encoding="utf-8")


def test_the_only_click_is_the_cancel_button():
    src = _src()
    assert src.count(".click()") == 1 and "cancel.click()" in src
    assert "button.negative" in src and "=== 'отмена'" in src and "hits.length === 1" in src


def test_edit_and_delete_buttons_are_never_touched():
    src = _src()
    for banned in ("submit", "doAction", "location.href", "window.location", "location.assign", "location.replace", "ask(",
                   "'удалить'", "'редактировать'"):
        assert banned not in src, banned


def test_cancel_is_pressed_only_after_the_saved_values_match_the_rule():
    src = _src()
    assert src.index("problems(pick.item)") < src.index("cancel.click()")
    for part in ("item.indicator", "item.fact", "item.fact_from_norm", "item.result", "item.conclusion", "name_has",
                 "expertiseIndexShowForm", "gve_vse_pick"):
        assert part in src, part
    assert "URLSearchParams" not in src
    assert "if (!pick || !pick.item)" in src
