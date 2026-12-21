"""Тесты подбора сырья для заморозки по записям журнала."""
import pytest
from app import act_store, raw_freeze

ACT = {"date": "2026-12-18", "label": "Тазовский 18.12.2026", "rows": {
    "Оленина, овал": {"w_d": 1859.8, "qty_d": 37}, "Оленина, ФИННОЗ": {"w_d": 112.6, "qty_d": 3},
    "Оленина, ПРОВАРКА": {"w_d": 117.9, "qty_d": 2}, "Язык": {"w_d": 15.0}}}


@pytest.fixture(autouse=True)
def fake_act(monkeypatch):
    monkeypatch.setattr(act_store, "get_act", lambda i, s=None: ACT)


def row(i, left=112.6, name="Оленина в тушах и полутушах свежее", stamp="Ветеринарный штамп", date="18.12.2026"):
    return {"id": i, "name": name, "left": left, "date": date, "stamp": stamp}


FINNOZ = {"key": "carcass:finnoz", "kind": "carcass", "cat": "finnoz", "volume": 112.6}


def test_two_equal_weights_ask_for_choice():
    r = raw_freeze.raw_freeze_match({"actId": 1, "need": FINNOZ, "rows": [row("A"), row("B")]})
    assert r["picks"] == [] and len(r["candidates"]) == 2


def test_excluding_used_record_leaves_one():
    rows = [x for x in [row("A"), row("B")] if x["id"] != "A"]               # так фильтрует расширение
    r = raw_freeze.raw_freeze_match({"actId": 1, "need": FINNOZ, "rows": rows})
    assert [p["id"] for p in r["picks"]] == ["B"]


def test_oval_stamp_is_not_taken_for_finnoz():
    r = raw_freeze.raw_freeze_match({"actId": 1, "need": FINNOZ, "rows": [row("A", stamp="овальное клеймо"), row("B")]})
    assert [p["id"] for p in r["picks"]] == ["B"]


def test_other_date_is_ignored():
    r = raw_freeze.raw_freeze_match({"actId": 1, "need": FINNOZ, "rows": [row("A", date="17.12.2026")]})
    assert r["picks"] == [] and not r.get("candidates")


def test_frozen_records_are_never_raw():
    r = raw_freeze.raw_freeze_match({"actId": 1, "need": FINNOZ, "rows": [row("A", name="Оленина в тушах замороженная")]})
    assert r["picks"] == []


def test_plan_skips_what_is_already_in_raw():
    lines = [{"name": "Оленина в тушах и полутушах замороженная", "volume": 100, "unit": "кг"}]
    raw = [{"name": "Оленина в тушах и полутушах свежее", "volume": 112.6, "unit": "кг"}]
    plan = raw_freeze.raw_freeze_plan({"actId": 1, "lines": lines, "rawLines": raw})
    have = {n["key"]: n["have"] for n in plan["needs"]}
    assert have["carcass:finnoz"] is True and have["carcass:provarka"] is False
