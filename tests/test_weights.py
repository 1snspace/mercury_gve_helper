"""Вес по описи: границы возрастов, распределение общего веса, предупреждения. Правила берутся из rules.json, поэтому
в тестах он подменяется временным файлом: результат не зависит от ваших настроек."""
import json
import random

import pytest

from app import weights


@pytest.fixture(autouse=True)
def default_bands(tmp_path, monkeypatch):
    monkeypatch.setattr(weights, "RULES_PATH", str(tmp_path / "нет_такого_rules.json"))


def rows(n, sex="самец", age=60, group=None):
    return [{"sex": sex, "age_months": age, **({"group": group} if group else {})} for _ in range(n)]


# ---------- возраст и пол ----------

@pytest.mark.parametrize("text,months", [("5 лет", 60), ("6 лет", 72), ("10 лет", 120), ("1 год", 12), ("3 года", 36), ("7 мес", 7), ("1,5 года", 18),
                                           ("18 мес", 18), ("8 месяцев", 8), ("2 года", 24), ("3", 3), ("", 0), (None, 0), ("неизвестно", 0)])
def test_parse_age(text, months):
    assert weights.parse_age(text) == months


@pytest.mark.parametrize("sex,expected", [("самка", True), ("Самки", True), ("важенка", True), ("ж", True), ("F", True),
                                           ("самец", False), ("бык", False), ("", False), (None, False)])
def test_is_female(sex, expected):
    assert weights.is_female(sex) is expected


# ---------- диапазоны ----------

@pytest.mark.parametrize("sex,age,expected", [
    ("самец", 0, (35, 45)), ("самец", 7, (35, 45)), ("самец", 8, (45, 70)), ("самец", 12, (45, 70)),
    ("самец", 13, (70, 90)), ("самец", 24, (70, 90)), ("самец", 25, (90, 115)), ("самец", 84, (90, 115)),
    ("самец", 85, (100, 125)), ("самец", 300, (100, 125)), ("самец", 999, (100, 125)),
    ("самка", 5, (35, 45)), ("самка", 60, (55, 70)), ("самка", 85, (60, 80)), ("самка", 999, (60, 80)),
])
def test_weight_range_boundaries_are_inclusive(sex, age, expected):
    assert weights.weight_range(sex, age) == expected


def test_rules_json_overrides_only_given_sex(tmp_path, monkeypatch):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"weights": {"male": [[0, 300, 10, 20]]}}), encoding="utf-8")
    monkeypatch.setattr(weights, "RULES_PATH", str(path))
    assert weights.weight_range("самец", 50) == (10, 20)
    assert weights.weight_range("самка", 60) == (55, 70)          # у самок остались значения по умолчанию


def test_broken_rules_json_falls_back_to_defaults(tmp_path, monkeypatch):
    path = tmp_path / "rules.json"
    path.write_text("{ не json", encoding="utf-8")
    monkeypatch.setattr(weights, "RULES_PATH", str(path))
    assert weights.weight_range("самец", 7) == (35, 45)


def test_limits_and_check_total():
    r = rows(2, "самец", 60) + rows(1, "самка", 60)            # 90–115, 90–115, 55–70
    assert weights.limits(r) == (235, 300)
    assert weights.check_total(r, 250) == ""
    assert weights.check_total(r, 235) == "" and weights.check_total(r, 300) == ""
    assert "меньше минимально возможного 235" in weights.check_total(r, 234)
    assert "больше максимально возможного 300" in weights.check_total(r, 301)


# ---------- распределение общего веса ----------

def test_base_weights_stay_inside_ranges():
    rng = random.Random(1)
    r = rows(50, "самец", 60) + rows(50, "самка", 6)
    w = weights.base_weights(r, rng)
    assert all(90 <= x <= 115 for x in w[:50]) and all(35 <= x <= 45 for x in w[50:])


@pytest.mark.parametrize("total", [235, 250, 299.6, 1500])
def test_distribute_sum_is_exact_and_weights_are_integers(total):
    r = rows(3, "самец", 60)
    for seed in range(20):
        w = weights.distribute(r, total, random.Random(seed))
        assert len(w) == 3 and all(isinstance(x, int) for x in w)
        assert sum(w) == int(round(total))


def test_distribute_empty_and_same_seed_is_repeatable():
    assert weights.distribute([], 100) == []
    r = rows(5, "самка", 40)
    assert weights.distribute(r, 300, random.Random(7)) == weights.distribute(r, 300, random.Random(7))


def test_distribute_inside_limits_keeps_weights_near_ranges():
    r = rows(10, "самец", 60)                                  # 90–115 на голову
    w = weights.distribute(r, 1000, random.Random(3))
    assert sum(w) == 1000 and all(88 <= x <= 118 for x in w)    # допуск на округление при подгонке


# ---------- группы: частники и бригады ----------

def test_groups_sum_to_their_own_totals():
    r = rows(3, group="spk") + rows(2, group="private")
    w, warns = weights.distribute_groups(r, {"spk": 300, "private": 200}, random.Random(5))
    assert sum(w[:3]) == 300 and sum(w[3:]) == 200 and warns == []


def test_group_without_total_warns_and_uses_age_ranges():
    r = rows(2, group="spk") + rows(2, group="private")
    w, warns = weights.distribute_groups(r, {"spk": 200}, random.Random(5))
    assert sum(w[:2]) == 200
    assert all(90 <= x <= 115 for x in w[2:])
    assert len(warns) == 1 and "частники" in warns[0] and "не указан общий вес" in warns[0]


def test_group_total_outside_limits_warns_with_group_name():
    r = rows(2, group="spk")
    w, warns = weights.distribute_groups(r, {"spk": 100}, random.Random(5))
    assert sum(w) == 100                                        # сумма всё равно сходится
    assert warns and warns[0].startswith("бригады: введённый вес 100 кг меньше минимально")


def test_rows_without_group_form_one_batch():
    r = rows(2)
    w, warns = weights.distribute_groups(r, {"all": 200}, random.Random(5))
    assert sum(w) == 200 and warns == []


def test_assign_weights_modes():
    r = rows(3, group="spk")
    rng = lambda: random.Random(9)
    only_ranges, warns = weights.assign_weights(r, rng=rng())
    assert warns == [] and all(90 <= x <= 115 for x in only_ranges)
    total, warns = weights.assign_weights(r, total_kg=300, rng=rng())
    assert sum(total) == 300 and warns == []
    grouped, warns = weights.assign_weights(r, total_kg=999, totals={"spk": 310}, rng=rng())
    assert sum(grouped) == 310                                  # totals главнее общего веса
