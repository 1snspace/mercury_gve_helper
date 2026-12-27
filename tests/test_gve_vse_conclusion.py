"""Страница «Просмотр сведений о ветсанэкспертизе» (gve_vse_conclusion.js): ссылка «Добавить показатели», окно «Заключение»."""
from pathlib import Path

from app import gve_expertise

EXT = Path(__file__).resolve().parent.parent / "extension"


def _src():
    return (EXT / "gve_vse_conclusion.js").read_text(encoding="utf-8")


def test_conclusion_script_never_saves_and_navigates_only_by_a_plain_link():
    src = _src()
    for banned in ("submit", "doAction", "location.href", "window.location", "location.assign", "location.replace", "ask("):
        assert banned not in src, banned
    assert 'href="${esc(link.href)}"' in src


def test_the_only_click_opens_the_conclusion_window():
    src = _src()
    assert src.count(".click()") == 1 and "opener.click()" in src
    assert "=== 'заключение'" in src and "hits.length === 1" in src


def test_the_page_is_found_by_its_form_not_by_the_address():
    src = _src()
    assert "expertiseShowForm" in src
    assert "showVetSanExpertiseForm" not in src.replace("showVetSanExpertiseForm у", "")
    assert "URLSearchParams" not in src


def test_conclusion_script_takes_values_from_the_picked_item():
    src = _src()
    for part in ("gve_vse_pick", "item.expertise", "status_value", "intended_use", "expertiseStatus", "#intended-use",
                 "#expertiseConclusionForm", "name_has", "_action=addExpertiseIndexForm"):
        assert part in src, part
    for hardcoded in ("в пищу людям", "для утилизации", "для технических целей", "обеззараживанием"):
        assert hardcoded not in src, hardcoded


def test_intended_use_is_matched_by_exact_text():
    src = _src()
    assert "=== want" in src and "hits.length !== 1" in src
    assert ".includes(want)" not in src


def test_conclusion_script_stops_on_a_wrong_product():
    assert "не подходит к выбранной позиции" in _src()


def test_every_position_allows_the_sale_and_has_an_intended_use():
    rules = gve_expertise.EXPERTISE_DEFAULTS
    assert len(rules) == 10
    for key in rules:
        got = gve_expertise.expertise_for(key)
        assert got["status_value"] == "1" and got["intended_use"], key
    assert gve_expertise.expertise_for("hide")["intended_use"] == "для технических целей"
    assert gve_expertise.expertise_for("carcass_util")["intended_use"] == "для утилизации"
