"""Окно «Заключение по результатам ВСЭ» (gve_vse_conclusion.js): значения берутся из позиции, сохранения нет."""
from pathlib import Path

from app import gve_expertise

EXT = Path(__file__).resolve().parent.parent / "extension"


def _src():
    return (EXT / "gve_vse_conclusion.js").read_text(encoding="utf-8")


def test_conclusion_script_never_saves_or_navigates():
    src = _src()
    for banned in (".click()", "submit", "doAction", "location.href", "window.location", "location.assign", "location.replace", "ask("):
        assert banned not in src, banned


def test_conclusion_script_takes_values_from_the_picked_item():
    src = _src()
    for part in ("gve_vse_pick", "item.expertise", "status_value", "intended_use", "expertiseStatus", "#intended-use",
                 "#expertiseConclusionForm", "showVetSanExpertiseForm", "name_has"):
        assert part in src, part
    for hardcoded in ("в пищу людям", "для утилизации", "для технических целей", "обеззараживанием"):
        assert hardcoded not in src, hardcoded


def test_intended_use_is_matched_by_exact_text():
    src = _src()
    assert "=== want" in src and "hits.length !== 1" in src
    assert ".includes(want)" not in src


def test_conclusion_script_stops_when_the_window_is_closed_or_the_product_is_wrong():
    src = _src()
    assert "не открыто" in src
    assert "не подходит к выбранной позиции" in src


def test_every_position_allows_the_sale_and_has_an_intended_use():
    rules = gve_expertise.EXPERTISE_DEFAULTS
    assert len(rules) == 10
    for key in rules:
        got = gve_expertise.expertise_for(key)
        assert got["status_value"] == "1" and got["intended_use"], key
    assert gve_expertise.expertise_for("hide")["intended_use"] == "для технических целей"
    assert gve_expertise.expertise_for("carcass_util")["intended_use"] == "для утилизации"
