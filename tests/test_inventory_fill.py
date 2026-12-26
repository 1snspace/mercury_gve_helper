import json
import random

import pytest

from app import act_store, gve_rules, inventory_fill as fill, inventory_store


@pytest.fixture(autouse=True)
def _tmp_db(monkeypatch, tmp_path):
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")


def _animals(calves=3, females=3, males=3):
    out = [{"row_number": 0, "tag": "", "sex": "ж", "age": "5 мес", "weight": 0.0} for _ in range(calves)]
    out += [{"row_number": 0, "tag": "", "sex": "ж", "age": "3 года", "weight": 0.0} for _ in range(females)]
    out += [{"row_number": 0, "tag": "", "sex": "м", "age": "4 года", "weight": 0.0} for _ in range(males)]
    for i, a in enumerate(out):
        a["row_number"], a["tag"] = i + 1, f"643{i:03d}"
    return out


def _make_inventory(animals=None):
    group = {"sheet_name": "Отбор 1", "owner": "СПК Тест", "inventory_date": "25.12.2026", "page_count": 1,
             "animals": animals or _animals()}
    with inventory_store._conn() as c:
        cur = c.execute("INSERT INTO inventories(point,inv_date,filename,uploaded_at,data,source) VALUES(?,?,?,?,?,?)",
                        ("tazovsky", "2026-12-25", "t.xlsx", "x", json.dumps({"groups": [group]}, ensure_ascii=False), b""))
        return cur.lastrowid


@pytest.mark.parametrize("age,months", [("1 год", 12), ("6 мес", 6), ("1 год 3 мес", 15), ("2,5 года", 30), ("", 0), (None, 0), ("???", 0)])
def test_parse_age_months(age, months):
    assert fill.parse_age_months(age) == months


def test_category():
    assert fill.category("ж", 5, 7) == "calf" and fill.category("м", 7, 7) == "calf"
    assert fill.category("м", 36, 7) == "male" and fill.category("ж", 36, 7) == "female"
    assert fill.category(None, 36, 7) == "female"


def test_weights_sum_matches_act_and_are_positive_ints():
    for seed in range(20):
        weights = fill.calculate_weights(_animals(), 1000, rng=random.Random(seed))
        assert sum(weights) == 1000 and all(isinstance(w, int) and w >= 1 for w in weights) and len(weights) == 9


def test_categories_keep_order():
    weights = fill.calculate_weights(_animals(), 1000, rng=random.Random(1))
    calves, females, males = weights[:3], weights[3:6], weights[6:]
    assert max(calves) < min(females) and max(females) < min(males)


def test_same_seed_same_result():
    a = fill.calculate_weights(_animals(), 777, rng=random.Random(5))
    b = fill.calculate_weights(_animals(), 777, rng=random.Random(5))
    assert a == b and sum(a) == 777


def test_zero_spread_gives_proportional_weights():
    params = gve_rules.autofill_params()
    params["spread_percent"] = 0
    weights = fill.calculate_weights(_animals(0, 10, 0), 700, params=params)
    assert weights == [70] * 10


def test_bad_input():
    with pytest.raises(ValueError):
        fill.calculate_weights([], 100)
    with pytest.raises(ValueError):
        fill.calculate_weights(_animals(), 0)


def test_weight_report_warning():
    params = gve_rules.autofill_params()
    assert fill.weight_report([50, 50], 100, params)["warning"] is False
    report = fill.weight_report([50, 40], 100, params)
    assert report["deviation_percent"] == -10.0 and report["warning"] is False
    assert fill.weight_report([50, 30], 100, params)["warning"] is True


def test_groups_and_animals():
    inv_id = _make_inventory()
    groups = fill.list_groups()
    assert len(groups) == 1 and groups[0]["id"] == f"{inv_id}:0"
    assert groups[0]["animal_count"] == 9 and groups[0]["male_count"] == 3 and groups[0]["female_count"] == 6
    assert groups[0]["point_name"] == "Тазовский" and fill.list_groups("gyda") == []
    data = fill.group_animals(inv_id, 0)
    assert len(data["animals"]) == 9 and data["group"]["owner"] == "СПК Тест"
    with pytest.raises(KeyError):
        fill.group_animals(inv_id, 5)
    with pytest.raises(KeyError):
        fill.group_animals(999, 0)


def test_calculate_for_group_saves_weights():
    inv_id = _make_inventory()
    result = fill.calculate_for_group(inv_id, 0, "1000,0", rng=random.Random(3))
    assert result["ok"] and result["calculated_total_weight"] == 1000 and result["deviation_percent"] == 0
    saved = inventory_store.get_inventory(inv_id)["groups"][0]["animals"]
    assert [a["weight"] for a in saved] == result["weights"] and sum(a["weight"] for a in saved) == 1000
    assert fill.list_groups()[0]["total_weight"] == 1000


def test_set_filled():
    inv_id = _make_inventory()
    assert fill.set_filled(inv_id, 0, [1, 2, 99])["updated"] == 2
    assert fill.list_groups()[0]["filled_count"] == 2
    fill.set_filled(inv_id, 0, [1], filled=False)
    assert fill.list_groups()[0]["filled_count"] == 1


def test_post_needs_helper_header():
    class Req:
        headers = {}

    class ReqOk:
        headers = {"x-helper": "1"}

    assert fill._guard(Req()) is False and fill._guard(ReqOk()) is True
