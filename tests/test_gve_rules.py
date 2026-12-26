from app import gve_rules, rules


def test_vse_defaults_cover_all_products():
    assert list(gve_rules.vse_rules()) == list(gve_rules.VSE_NAMES)
    assert len(gve_rules.VSE_NAMES) == 10


def test_carcass_texts():
    free = gve_rules.vse_for("carcass_free")
    assert free["indicator"] == "наличие патологоанатомических изменений"
    assert free["fact"] == "отсутствуют опухоли и патологические изменения, не обнаружено наличие цистицерков"
    assert (free["result"], free["conclusion"]) == ("Соответствует НД", "Реализация в пищу людям")
    finnoz = gve_rules.vse_for("carcass_finnoz")
    assert finnoz["fact"] == "обнаружено наличие цистицерков"
    assert (finnoz["result"], finnoz["conclusion"]) == ("Сомнительно", "Обезвреживание, промышленная переработка")
    assert gve_rules.vse_for("carcass_provarka")["conclusion"] == "Обезвреживание, промышленная переработка"
    assert "вследствие ВНБ" in gve_rules.vse_for("carcass_provarka")["fact"]
    util = gve_rules.vse_for("carcass_util")
    assert util["fact"].startswith("обнаружено наличие цистицерков, обнаружены изменения")
    assert util["conclusion"] == "Утилизация, для производства кормов непродуктивным животным"


def test_organoleptic_indicators_and_conclusions():
    want = {
        "tongue": ("органолептические показатели языков", "Реализация в пищу людям"),
        "heart": ("органолептические показатели сердца", "Реализация в пищу людям"),
        "liver": ("органолептические показатели печени", gve_rules.HEAVY),
        "kidney": ("органолептические показатели почек", gve_rules.HEAVY),
        "hide": ("органолептическое исследование шкур", "Для хранения и реализации"),
        "kamus": ("органолептическое исследование шкур", "Для хранения и реализации"),
    }
    for key, (indicator, conclusion) in want.items():
        rule = gve_rules.vse_for(key)
        assert rule["indicator"] == indicator and rule["conclusion"] == conclusion
        assert rule["fact"] == "" and rule["result"] == "Соответствует НД"
    assert gve_rules.HEAVY.endswith("концентрацию тяжелых металлов")


def test_fact_text_from_norm_field():
    assert gve_rules.fact_text("kamus", "  норма камуса ") == "норма камуса"
    assert gve_rules.fact_text("carcass_finnoz", "не используется") == "обнаружено наличие цистицерков"
    assert gve_rules.fact_text("нет такого") is None


def test_rules_json_overrides_defaults(monkeypatch):
    data = {"vse": {"kamus": {"conclusion": "Другое"}}, "autofill": {"weights": {"male": 110}}}
    monkeypatch.setattr(rules, "get", lambda path, default=None: data.get(path, default))
    assert gve_rules.vse_for("kamus")["conclusion"] == "Другое"
    assert gve_rules.vse_for("kamus")["indicator"] == "органолептическое исследование шкур"
    assert gve_rules.autofill_params()["weights"] == {"calf": 40, "female": 70, "male": 110}
    assert gve_rules.VSE_DEFAULTS["kamus"]["conclusion"] == "Для хранения и реализации"


def test_autofill_defaults():
    params = gve_rules.autofill_params()
    assert params["weights"] == {"calf": 40, "female": 70, "male": 105}
    assert (params["spread_percent"], params["calf_max_months"], params["deviation_warn_percent"]) == (8, 7, 10)
    assert params["ranges"]["male"] == {"lo": 90, "hi": 125}


def test_extra_js_contains_sections():
    js = gve_rules.extra_js()
    assert "__DEF__" not in js and "__NAMES__" not in js
    assert "function gveExtra()" in js and "gveSec0('vse'" in js and "gveSec0('auto'" in js
    assert "органолептическое исследование шкур" in js
