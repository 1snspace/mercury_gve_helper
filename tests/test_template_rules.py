"""Проверка шаблона транзакции по акту (страница «Просмотр шаблона»): что сверка находит и о чём молчит.
Пороги выморозки и допуск веса берутся из card_rules, поэтому тесты не ломаются от настроек rules.json."""
import pytest

from app import card_rules as cr, template_rules
from tests.helpers import make_act, owner

TOL = cr.VOLUME_TOL


def _save(db, rows, point="tazovsky", date="2026-12-10"):
    return db.save_act(make_act(point=point, date=date, scopes={"o": owner("Иванов", rows=rows)}), "a.xlsx")


def _line(name, volume, unit="кг"):
    return {"name": name, "volume": volume, "unit": unit}


def _run(act_id, lines, **extra):
    return template_rules.check_template({"actId": act_id, "lines": lines, **extra})


def _msgs(res, level=None):
    return [i["message"] for i in res["issues"] if level in (None, i["level"])]


def _has(res, level, text):
    return any(text in m for m in _msgs(res, level))


ACT = {"Оленина, овал": {"w_d": 500.0}, "Оленина, ФИННОЗ": {"w_d": 120.0}, "Язык": {"w_d": 12.5}}
HEADS_ACT = {**ACT, "Северный олень (всего)": {"qty_d": 10}}
FRESH = [_line("Оленина охлаждённая в тушах", 500), _line("Оленина охлаждённая в тушах", 120), _line("Язык свежий", 12.5)]


# ---------- служебные случаи ----------

def test_no_act_selected(db):
    res = template_rules.check_template({"lines": FRESH})
    assert res["point"] is None and _has(res, "warn", "Выберите акт")


def test_template_without_lines(db):
    res = _run(_save(db, ACT), [])
    assert _has(res, "warn", "нет вырабатываемой продукции") and res["point"] == "tazovsky"


def test_act_of_another_point_is_an_error(db):
    res = _run(_save(db, ACT), FRESH, enterprise="Антипаюта")
    assert _has(res, "error", "Выбран акт другого пункта")


def test_unknown_line_warns(db):
    res = _run(_save(db, ACT), FRESH + [_line("Что-то непонятное", 1)])
    assert _has(res, "warn", "Не распознана позиция «Что-то непонятное»")


# ---------- свежий шаблон ----------

def test_matching_fresh_template_has_no_errors_or_warnings(db):
    res = _run(_save(db, HEADS_ACT), FRESH, raw={"heads": 10})
    assert res["frozen"] is False
    assert not _msgs(res, "error") and not _msgs(res, "warn")
    assert _has(res, "ok", "Языки: 12.5 совпадает с актом") and _has(res, "ok", "совпало строк 2")
    assert _has(res, "info", "пищевая часть")


def test_carcass_weight_that_matches_no_act_row(db):
    res = _run(_save(db, ACT), [_line("Оленина охлаждённая в тушах", 499), _line("Оленина охлаждённая в тушах", 120)])
    assert _has(res, "error", "нет такого веса среди туш акта")
    assert _has(res, "error", "В акте есть «Туши, свободная реализация» 500 кг")


def test_weight_within_tolerance_is_accepted(db):
    res = _run(_save(db, ACT), [_line("Оленина охлаждённая в тушах", 500 + TOL / 2), _line("Оленина охлаждённая в тушах", 120),
                                _line("Язык свежий", 12.5)])
    assert not _msgs(res, "error")


def test_product_missing_in_template(db):
    res = _run(_save(db, ACT), [_line("Оленина охлаждённая в тушах", 500), _line("Оленина охлаждённая в тушах", 120)])
    assert _has(res, "error", "В акте есть «Языки» 12.5, в шаблоне такой строки нет")


def test_wrong_volume_and_wrong_unit(db):
    res = _run(_save(db, ACT), [_line("Оленина охлаждённая в тушах", 500), _line("Оленина охлаждённая в тушах", 120),
                                _line("Язык свежий", 13, "шт")])
    assert _has(res, "error", "Языки: 13, по акту 12.5 (разница +0.5)")
    assert _has(res, "error", "единица «шт», ожидается «кг»")


def test_utility_carcass_matches_its_own_row_and_missing_weight_is_only_info(db):
    act = {**ACT, "Оленина, УТИЛЬ": {"w_d": 30.0}}
    res = _run(_save(db, act), FRESH + [_line("Оленина в тушах утиль", 30)])
    assert _has(res, "ok", "Туши, утиль: 30 совпадает с актом")
    res = _run(_save(db, ACT, date="2026-12-11"), FRESH + [_line("Оленина в тушах утиль", 30)])
    assert _has(res, "info", "утиль могли не взвешивать") and not _msgs(res, "error")


def test_mixed_fresh_and_frozen_lines_warn(db):
    res = _run(_save(db, ACT), [_line("Язык мороженый", 12.5), _line("Сердце свежее", 3)])
    assert _has(res, "warn", "смешаны свежие и замороженные")


def test_neutral_nonfood_line_is_not_counted_as_fresh_or_frozen(db):
    res = _run(_save(db, {"Язык финноз": {"w_d": 2.0}}), [_line("Язык мороженый", 12.5), _line("Субпродукты непищевые", 2.0)])
    assert not _has(res, "warn", "смешаны")


# ---------- сырьё и живой вес у свежего шаблона ----------

def test_heads_match_and_live_weight_summary(db):
    res = _run(_save(db, HEADS_ACT), FRESH, raw={"heads": 10, "weight": 800})
    assert _has(res, "ok", "Сырьё: 10 голов — как в акте")
    assert _has(res, "info", "Живой вес 800 кг, в среднем 80.0 кг на голову")
    assert _has(res, "info", "туши 620 кг = 77.5% живого веса")


def test_heads_mismatch_and_missing(db):
    act_id = _save(db, HEADS_ACT)
    assert _has(_run(act_id, FRESH, raw={"heads": 9}), "error", "в шаблоне 9 голов, по акту 10")
    assert _has(_run(act_id, FRESH, raw={}), "warn", "число голов) не найдено")


# ---------- замороженный шаблон и выморозка ----------

def _frozen_case(db, product, raw=100.0):
    act = {"Язык": {"w_d": raw, "w_f": product}}
    return _run(_save(db, act), [_line("Язык мороженый", product)], raw={"lines": [_line("Язык", raw)]})


def test_freeze_in_norm(db):
    mid = (cr.FREEZE_MIN + cr.FREEZE_MAX) / 2
    res = _frozen_case(db, round(100 - mid, 3))
    assert res["frozen"] is True
    assert _has(res, "ok", "Языки: выморозка") and not _msgs(res, "warn") and not _msgs(res, "error")


def test_freeze_outside_norm_warns(db):
    res = _frozen_case(db, round(100 - (cr.FREEZE_MAX + 3), 3))
    assert _has(res, "warn", "выморозка") and _has(res, "warn", "вне")


def test_product_heavier_than_raw_is_an_error(db):
    res = _frozen_case(db, 101.0)
    assert _has(res, "error", "продукции 101 больше, чем сырья 100")


def test_frozen_without_raw_page_explains_why_no_freeze_check(db):
    res = _run(_save(db, {"Язык": {"w_d": 100.0, "w_f": 97.5}}), [_line("Язык мороженый", 97.5)])
    assert _has(res, "info", "выморозка по шаблону не считается")


def test_issues_are_sorted_errors_first(db):
    res = _run(_save(db, ACT), [_line("Оленина охлаждённая в тушах", 499), _line("Язык свежий", 12.5), _line("Непонятно", 1)])
    order = {"error": 0, "warn": 1, "info": 2, "ok": 3}
    levels = [order[i["level"]] for i in res["issues"]]
    assert levels == sorted(levels) and levels[0] == 0
