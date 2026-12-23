"""Автозаполнение карточки по акту: что именно скрипт подставит в Меркурий («Заполнить по акту», «Весь день»).
Ожидания, зависящие от rules.json (сроки, коды клейм, этикетки), берутся из самих модулей, а не вписаны числами."""
import math
from datetime import date, timedelta

from tests.helpers import make_act, owner
from app import autofill, card_rules as cr

DAY = date(2026, 12, 10)
TAZ = "tazovsky"


def _save(db, rows, owner_type="private", point=TAZ):
    return db.save_act(make_act(point=point, date=DAY.isoformat(), scopes={"o": owner("Иванов", owner_type, rows)}), "a.xlsx")


def _dmy(d):
    return {"day": d.day, "month": d.month, "year": d.year}


# ---------- ошибки: скрипт должен остановиться и сказать, что делать ----------

def test_no_act_selected(db):
    assert "Выберите акт" in autofill.build_expected({"productName": "Язык мороженый"})["error"]


def test_act_not_found(db):
    assert autofill.build_expected({"actId": 999, "productName": "Язык мороженый"}) == {"error": "Акт не найден"}


def test_unknown_product(db):
    act_id = _save(db, {})
    res = autofill.build_expected({"actId": act_id, "productName": "Что-то неизвестное"})
    assert "Не распознана продукция" in res["error"]


def test_carcass_needs_category(db):
    act_id = _save(db, {})
    res = autofill.build_expected({"actId": act_id, "productName": "Оленина охлаждённая в тушах"})
    assert "выберите категорию" in res["error"]


# ---------- свежие и замороженные туши ----------

CARCASS_ROWS = {"Оленина, овал": {"qty_d": 10, "w_d": 500.0, "qty_f": 10, "w_f": 487.5}}


def test_fresh_carcass(db):
    act_id = _save(db, CARCASS_ROWS)
    res = autofill.build_expected({"actId": act_id, "productName": "Оленина охлаждённая в тушах", "category": "free"})
    f = res["fields"]
    assert (f["unit"], f["perishable"], f["vse"]) == ("кг", True, 1)
    assert f["made"] == _dmy(DAY)
    assert f["until"] == _dmy(DAY + timedelta(days=cr.FRESH_DAYS))
    assert f["volume"] == "500"                                        # парной вес
    assert f["notice"] == autofill.NOTICE["free"]
    assert res["purpose"] == cr.PURPOSE_CARCASS["free_fresh"] and res["frozen"] is False
    assert res["packing"]["marking"] == f'Овальное клеймо "{cr.CODES[TAZ]}"'


def test_frozen_carcass_uses_frozen_weight_and_next_day(db):
    act_id = _save(db, CARCASS_ROWS)
    res = autofill.build_expected({"actId": act_id, "productName": "Оленина мороженая в тушах", "category": "free"})
    f = res["fields"]
    made = DAY + timedelta(days=cr.FREEZE_DELAY_DAYS)
    assert (f["perishable"], f["vse"]) == (False, 2)
    assert f["made"] == _dmy(made)
    assert f["until"] == _dmy(cr.add_months(made, cr.CARCASS_FROZEN_M))
    assert f["volume"] == "487.5"                                      # вес замороженной по акту
    assert res["frozen"] is True


def test_existing_notice_is_not_overwritten(db):
    act_id = _save(db, CARCASS_ROWS)
    res = autofill.build_expected({"actId": act_id, "productName": "Оленина охлаждённая в тушах свободная реализация",
                                   "notice": "Своё примечание"})
    assert "notice" not in res["fields"]


# ---------- субпродукты, камус, отходы ----------

def test_frozen_tongue_gets_vacuum_and_label_by_owner_type(db):
    rows = {"Язык": {"qty_d": 5, "w_d": 12.5, "qty_f": 5, "w_f": 12.3}}
    private = autofill.build_expected({"actId": _save(db, rows), "productName": "Язык мороженый"})
    spk = autofill.build_expected({"actId": _save(db, rows, owner_type="spk", point="antipauta"), "productName": "Язык мороженый"})
    assert private["fields"]["volume"] == "12.3" and private["kind"] == "tongue"
    assert private["packing"]["marking"] == autofill.LABEL_TEXT
    assert spk["packing"]["marking"] == autofill.LABEL_TEXT_SPK


def test_kamus_is_counted_in_pieces(db):
    act_id = _save(db, {"Камус": {"qty_d": 168, "qty_f": 168}})
    res = autofill.build_expected({"actId": act_id, "productName": "Камус мороженый"})
    assert res["fields"]["unit"] == "шт" and res["fields"]["volume"] == "168"


def test_waste_has_no_perishable_flag_and_no_shelf_life(db):
    act_id = _save(db, {"Биоотходы, кишки": {"w_d": 40.0}})
    res = autofill.build_expected({"actId": act_id, "productName": "Боенские отходы"})
    assert res["kind"] == "waste" and "perishable" not in res["fields"]
    assert res["fields"]["until"] is None
    assert "Срок годности для этой продукции не заполняется" in res["hints"]


def test_missing_value_in_act_warns_and_leaves_volume_empty(db):
    act_id = _save(db, {})                                             # строки «Язык» в акте нет
    res = autofill.build_expected({"actId": act_id, "productName": "Язык мороженый"})
    assert "volume" not in res["fields"]
    assert any("объём не заполнен" in w for w in res["warnings"])


# ---------- маркировка и примечание ----------

def test_marking_text():
    code = cr.CODES[TAZ]
    assert autofill.marking_text("carcass", "free", TAZ) == f'Овальное клеймо "{code}"'
    assert autofill.marking_text("carcass", "finnoz", TAZ) == f'Ветеринарный штамп Обезвреживание "{code}"'
    assert autofill.marking_text("carcass", "provarka", TAZ) == f'Ветеринарный штамп Обезвреживание "{code}"'
    assert autofill.marking_text("carcass", "util", TAZ) == f'Ветеринарный штамп "УТИЛИЗАЦИЯ" "{code}"'
    assert autofill.marking_text("carcass", "free", "unknown-point") is None
    assert autofill.marking_text("tongue", None, TAZ) == autofill.LABEL_TEXT
    assert autofill.marking_text("tongue", None, TAZ, "spk") == autofill.LABEL_TEXT_SPK


def test_notice_matches_template_even_with_trailing_dot_and_quotes():
    card = {"productName": "Оленина свободная реализация в тушах", "notice": autofill.NOTICE["free"] + "."}
    assert autofill.notice_issues(card)[0]["level"] == "ok"


def test_notice_with_wrong_text_is_an_error():
    card = {"productName": "Оленина свободная реализация в тушах",
            "notice": 'Мясо северного оленя категории "промышленная переработка"'}
    res = autofill.notice_issues(card)
    assert res[0]["level"] == "error" and autofill.NOTICE["free"] in res[0]["message"]


def test_notice_is_not_checked_for_other_products_or_empty_notice():
    assert autofill.notice_issues({"productName": "Язык мороженый", "notice": "что угодно"}) == []
    assert autofill.notice_issues({"productName": "Оленина свободная реализация в тушах", "notice": ""}) == []
