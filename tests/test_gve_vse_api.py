import pytest

from app import act_store, gve_rules, gve_vse

ROWS = {
    "Оленина, овал": {"qty_d": 119, "w_d": 8291.6},
    "Оленина, ФИННОЗ": {"qty_d": 0, "w_d": 0},
    "Язык финноз": {"qty_d": 3, "w_d": 2.0},
    "Печень": {"qty_d": 119, "w_d": 240.5},
    "Печень финноз": {"qty_d": 3, "w_d": 4.0},
    "Шкуры подкожный овод": {"qty_d": 5, "w_d": 20.0},
    "Мясо обрезь": {"qty_d": 10, "w_d": 60.0},
    "Камус": {"qty_d": 238, "w_d": 30.0},
}


@pytest.fixture
def act_id(tmp_path, monkeypatch):
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")
    return act_store.save_act({"point": "tazovsky", "date": "2026-12-21", "number": "7", "fingerprint": "t", "rows": ROWS}, "akt.xlsx")


def test_only_exact_act_rows_get_vse():
    for name in ("Язык финноз", "Печень финноз", "Сердце финноз", "Шкуры подкожный овод", "Сердечный клапан", "Мясо обрезь", "Головы"):
        assert gve_rules.vse_key_for_row(name) is None
    assert gve_rules.vse_key_for_row("  Шкуры,  овал «» ") == "hide"


def test_queue_for_act_has_rules_and_fixed_order(act_id):
    data = gve_vse.queue_for_act(act_id)
    assert data["ok"] and data["act"]["id"] == act_id and "Тазовский 21.12.2026" in data["act"]["label"]
    assert [i["key"] for i in data["items"]] == ["carcass_free", "liver", "kamus"]
    first, liver, kamus = data["items"]
    assert (first["qty"], first["weight"], first["row"]) == (119, 8291.6, "Оленина, овал")
    rule = gve_rules.vse_for("carcass_free")
    assert (first["indicator"], first["fact"], first["result"], first["conclusion"]) == (rule["indicator"], rule["fact"], rule["result"], rule["conclusion"])
    assert first["fact_from_norm"] is False and liver["fact_from_norm"] is True and kamus["fact_from_norm"] is True


def test_acts_list_and_missing_act(act_id):
    listed = gve_vse.acts()
    assert [a["id"] for a in listed] == [act_id] and listed[0]["point"] == "tazovsky"
    with pytest.raises(KeyError):
        gve_vse.queue_for_act(act_id + 100)
