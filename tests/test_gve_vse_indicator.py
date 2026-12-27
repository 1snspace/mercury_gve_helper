"""Форма «Добавление показателя» (gve_vse_indicator.js): правило берётся из выбранной позиции, а не зашито в скрипт."""
import json
from pathlib import Path

from app import gve_rules, gve_vse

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


def test_indicator_script_takes_the_rule_from_the_picked_item():
    src = _read("gve_vse_indicator.js")
    for part in ("gve_vse_pick", "item.indicator", "item.fact", "item.fact_from_norm", "item.result", "item.conclusion",
                 "page_any", "#indexPart", "#index", "#result", "factValue", "conclusion", "нормативное значение"):
        assert part in src, part
    for hardcoded in ("Обезвреживание", "Реализация в пищу", "Для хранения и реализации", "цистицерк"):
        assert hardcoded not in src, hardcoded


def test_indicator_script_stops_on_a_wrong_product_or_a_missing_text():
    src = _read("gve_vse_indicator.js")
    assert "не подходит к выбранной позиции" in src
    assert "не найден или пустой. Ничего не подставлено" in src
    assert "hits.length !== 1" in src


def test_service_rules_for_every_position_match_the_agreed_texts():
    r = gve_rules.VSE_DEFAULTS
    path = "наличие патологоанатомических изменений"
    for key in ("carcass_free", "carcass_finnoz", "carcass_provarka", "carcass_util"):
        assert r[key]["indicator"] == path
    assert r["carcass_free"]["result"] == "Соответствует НД"
    assert r["carcass_free"]["conclusion"] == "Реализация в пищу людям"
    for key in ("carcass_finnoz", "carcass_provarka"):
        assert r[key]["result"] == "Сомнительно"
        assert r[key]["conclusion"] == "Обезвреживание, промышленная переработка"
    assert r["carcass_util"]["conclusion"] == "Утилизация, для производства кормов непродуктивным животным"
    assert r["carcass_finnoz"]["fact"] == "обнаружено наличие цистицерков"
    for key, name in (("tongue", "языков"), ("heart", "сердца"), ("liver", "печени"), ("kidney", "почек")):
        assert r[key]["indicator"] == "органолептические показатели " + name
        assert r[key]["fact"] == "" and r[key]["result"] == "Соответствует НД"
    assert r["tongue"]["conclusion"] == r["heart"]["conclusion"] == "Реализация в пищу людям"
    heavy = "Реализация в пищу людям после лабораторного подтверждения на концентрацию тяжелых металлов"
    assert r["liver"]["conclusion"] == r["kidney"]["conclusion"] == heavy
    for key in ("hide", "kamus"):
        assert r[key]["indicator"] == "органолептическое исследование шкур" and r[key]["fact"] == ""
        assert r[key]["conclusion"] == "Для хранения и реализации"


def test_queue_items_carry_the_words_for_the_product_check():
    carcass = ["на кости", "в тушах"]
    expected = {"carcass_free": carcass, "carcass_finnoz": carcass, "carcass_provarka": carcass, "carcass_util": carcass,
                "tongue": ["субпродукт"], "heart": ["субпродукт"], "liver": ["субпродукт"], "kidney": ["субпродукт"],
                "hide": ["шкур"], "kamus": ["шкур", "камус"]}
    for key, words in expected.items():
        item = {"key": key, "qty": 1, "weight": 1.0}
        assert gve_vse.search_params(item, "2026-12-25")["page_any"] == words, key
