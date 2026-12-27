import pytest

from app import act_store, gve_expertise, gve_rules, gve_vse, rules

ROWS = {
    "Оленина, овал": {"qty_d": 119, "w_d": 8291.6},
    "Оленина, ФИННОЗ": {"qty_d": 13, "w_d": 518.4},
    "Оленина, ПРОВАРКА": {"qty_d": 15, "w_d": 268.4},
    "Оленина, УТИЛЬ": {"qty_d": 1, "w_d": 32.4},
    "Язык": {"qty_d": 0, "w_d": 40.7},
    "Шкуры, овал «»": {"qty_d": 142, "w_d": 1065.0},
    "Камус": {"qty_d": 592, "w_d": 30.0},
}

EXPECTED = {
    "carcass_free": "в пищу людям",
    "carcass_finnoz": "для переработки с обеззараживанием с целью получения подконтрольных товаров, предназначенных в пищу людям",
    "carcass_provarka": "для переработки с обеззараживанием с целью получения подконтрольных товаров, предназначенных в пищу людям",
    "carcass_util": "для утилизации",
    "tongue": "в пищу людям",
    "heart": "в пищу людям",
    "liver": "в пищу людям",
    "kidney": "в пищу людям",
    "hide": "для технических целей",
    "kamus": "для технических целей",
}


@pytest.fixture
def act_id(tmp_path, monkeypatch):
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")
    return act_store.save_act({"point": "tazovsky", "date": "2026-12-21", "number": "7", "fingerprint": "t", "rows": ROWS}, "akt.xlsx")


def test_defaults_cover_every_vse_kind():
    assert set(gve_expertise.EXPERTISE_DEFAULTS) == set(gve_rules.VSE_NAMES)


@pytest.mark.parametrize("key,use", sorted(EXPECTED.items()))
def test_intended_use_and_allow_for_all(key, use):
    got = gve_expertise.expertise_for(key)
    assert got == {"status": "Разрешить реализацию", "status_value": "1", "intended_use": use}


def test_unknown_key_is_none():
    assert gve_expertise.expertise_for("head") is None


def test_rules_json_overrides_defaults(monkeypatch):
    over = {"hide": {"intended_use": "в корм животным"}, "carcass_util": {"status": "Запретить реализацию"}}
    monkeypatch.setattr(rules, "get", lambda path, default=None: over if path == "expertise" else default)
    assert gve_expertise.expertise_for("hide") == {"status": "Разрешить реализацию", "status_value": "1", "intended_use": "в корм животным"}
    assert gve_expertise.expertise_for("carcass_util") == {"status": "Запретить реализацию", "status_value": "2", "intended_use": "для утилизации"}
    assert gve_expertise.expertise_for("kamus")["intended_use"] == "для технических целей"


def test_unknown_status_text_gives_empty_value(monkeypatch):
    monkeypatch.setattr(rules, "get", lambda path, default=None: {"tongue": {"status": "что-то"}} if path == "expertise" else default)
    assert gve_expertise.expertise_for("tongue")["status_value"] == ""


def test_queue_items_carry_expertise(act_id):
    items = gve_vse.queue_for_act(act_id)["items"]
    assert [i["key"] for i in items] == ["carcass_free", "carcass_finnoz", "carcass_provarka", "carcass_util", "tongue", "hide", "kamus"]
    for item in items:
        assert item["expertise"]["status_value"] == "1"
        assert item["expertise"]["intended_use"] == EXPECTED[item["key"]]
