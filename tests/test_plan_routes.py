"""Страница /plan и обмен с расширением: функции вызываются напрямую (без сервера), проверяется то, что получит браузер и расширение."""
import json

import pytest

pytest.importorskip("fastapi")

from app import day_plan, plan                              # noqa: E402
from tests.test_day_plan import day, r, CARC_F, LIVER_F      # noqa: E402,F401  (набор актов для проверок)
from tests.helpers import make_act, owner                    # noqa: E402


def payload(resp):
    return json.loads(resp.body)


def test_page_opens_on_the_nearest_day_with_open_transactions(day):
    assert "План дня 10.12.2026" in plan.plan_page()
    assert "План дня 09.12.2026" in plan.plan_page(day="2026-12-09")
    for it in day_plan.plan("2026-12-10"):
        day_plan.set_done(it["point"], it["day"], it["owner"], it["part"], True)
    assert "План дня 09.12.2026" in plan.plan_page()          # за 10.12 всё готово, открыт остаётся только 09.12


def test_page_tree_selection_in_the_url(day):
    page = plan.plan_page(point="tazovsky", day="2026-12-10", company="spk")
    assert "<h3>Тазовский · СПК «Тазовский»</h3>" in page and "Частник" not in page
    assert "<h3>Гыда</h3>" in plan.plan_page(point="gyda")                       # у Гыды только 09.12 - выбирается сам


def test_page_junk_parameters_are_ignored(day):
    page = plan.plan_page(point="'; drop table", day="'; drop table", company="<script>")
    assert "План дня 10.12.2026" in page and "drop table" not in page and "<script>" not in page


def test_old_days_are_available_too(db):
    db.save_act(make_act(point="tazovsky", date="2026-01-05", scopes={"a": owner("Иванов", "private", {"Оленина, овал": r(1, 50.0)})}), "a.xlsx")
    assert "План дня 05.01.2026" in plan.plan_page()


def test_empty_database(db):
    assert "Загруженных актов нет" in plan.plan_page()


def test_manual_mark_redirects_back_and_changes_the_queue(day):
    resp = plan.plan_mark(point="tazovsky", day="2026-12-10", owner="br", part="fresh", done="1")
    assert resp.status_code == 303 and resp.headers["location"] == "/plan?day=2026-12-10"
    back = plan.plan_mark(point="tazovsky", day="2026-12-10", owner="br", part="fresh", done="1", vp="tazovsky", vc="spk")
    assert back.headers["location"] == "/plan?point=tazovsky&day=2026-12-10&company=spk"          # возвращает на ту же ветку дерева
    junk = plan.plan_mark(point="tazovsky", day="2026-12-10", owner="br", part="fresh", done="1", vp="x&y", vc="<b>")
    assert junk.headers["location"] == "/plan?day=2026-12-10"
    assert next(it for it in day_plan.plan("2026-12-10") if it["owner"] == "br" and it["part"] == "fresh")["done"]
    plan.plan_mark(point="tazovsky", day="2026-12-10", owner="br", part="fresh", done="0")
    assert not next(it for it in day_plan.plan("2026-12-10") if it["owner"] == "br" and it["part"] == "fresh")["done"]


def test_manual_mark_ignores_things_not_in_the_plan(day):
    plan.plan_mark(point="tazovsky", day="2026-12-10", owner="pr", part="food", done="1")     # у частника заморозки нет
    plan.plan_mark(point="tazovsky", day="not-a-date", owner="br", part="fresh", done="1")
    assert day_plan.explicit_marks() == {}


def test_extension_reports_a_finished_transaction(day):
    act_id = next(a["id"] for a in day_plan.collect_acts() if a["point"] == "tazovsky")
    res = plan.api_plan_done({"actId": act_id, "actScope": "br", "lines": [CARC_F, LIVER_F], "frozen": True, "tx": "77"})
    assert res["ok"] and res["parts"] == ["food"]
    assert day_plan.explicit_marks()[("tazovsky", "2026-12-10", "br", "food")]["tx"] == "77"


def test_extension_errors_are_returned_not_raised(day):
    assert "error" in plan.api_plan_done({"actId": 999, "lines": []})
    assert "Ошибка отметки в плане дня" in plan.api_plan_done({"actId": "abc"})["error"]


def test_plan_json_for_the_next_stage(day):
    data = payload(plan.api_plan(day="2026-12-10"))
    assert data["day"] == "2026-12-10"
    assert [(it["owner"], it["part"]) for it in data["items"]] == [("iv", "fresh"), ("br", "fresh"), ("br", "food"), ("br", "nonfood"), ("pr", "fresh")]
    bad = plan.api_plan(day="вчера")
    assert bad.status_code == 400 and "error" in payload(bad)
