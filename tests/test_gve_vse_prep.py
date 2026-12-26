import pytest

from app import gve_rules, inventory_fill

PARAMS = gve_rules.AUTOFILL_DEFAULTS


def animal(row, sex="м", age="2 года"):
    return {"row_number": row, "sex": sex, "age": age, "tag": f"T{row}"}


def test_empty_age_stops_the_calculation():
    with pytest.raises(ValueError) as ex:
        inventory_fill.calculate_weights([animal(5), animal(6, age=""), animal(7, age="  "), animal(8, age=None)], 300, PARAMS)
    assert "строки описи: 6, 7, 8" in str(ex.value)


def test_weights_are_calculated_when_every_age_is_set():
    weights = inventory_fill.calculate_weights([animal(1), animal(2, "ж", "5 мес"), animal(3, "ж", "3 года")], 250, PARAMS)
    assert sum(weights) == 250


def test_row_names_of_the_act_map_to_vse_kinds():
    keys = [gve_rules.vse_key_for_row(n) for n in
            ("Оленина, овал", "Оленина, ФИННОЗ", "Оленина, ПРОВАРКА", "Оленина, УТИЛЬ", "Язык", "Сердце", "Печень", "Почки",
             "Шкуры, овал «»", "Камус", "Северный олень (всего)", "Оленина, 1 категория (взр)")]
    assert keys == list(gve_rules.VSE_ORDER) + [None, None]


def test_queue_follows_the_fixed_order_and_skips_what_is_not_in_the_act():
    rows = {"Камус": {"qty_d": 40, "w_d": 12.0}, "Печень": {"qty_d": 10, "w_d": 20.0},
            "Оленина, УТИЛЬ": {"qty_d": 2, "w_d": 90.0}, "Оленина, овал": {"qty_d": 30, "w_d": 1500.0},
            "Язык": {"qty_d": 10, "w_d": None}, "Сердце": {"qty_d": 10, "w_d": 0}}
    queue = gve_rules.vse_queue(rows)
    assert [q["key"] for q in queue] == ["carcass_free", "carcass_util", "liver", "kamus"]
    assert queue[0] == {"key": "carcass_free", "title": "Туши, овал (свободная реализация)", "row": "Оленина, овал", "qty": 30, "weight": 1500.0}
    assert gve_rules.vse_queue({}) == [] and gve_rules.vse_queue(None) == []
