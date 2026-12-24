"""Страница /plan и обмен с расширением: функции вызываются напрямую (без сервера), проверяется то, что получит браузер и расширение."""
import asyncio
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
    assert "<h3>Тазовский · СПК «Тазовский»</h3>" in page and "Частник" not in page.split("<th>№</th>", 1)[1]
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


# ---------- названия шаблонов ----------

class FakeRequest:
    def __init__(self, data):
        self.data = data

    async def form(self):
        return self.data


def save_templates(data):
    return asyncio.run(plan.plan_templates_save(FakeRequest(data)))


def test_templates_are_saved_and_the_view_is_remembered(day):
    resp = save_templates({"t_tazovsky_spk_food": "новое пищ", "t_gyda_ooo_fresh": "новое парное", "day": "2026-12-10", "vp": "tazovsky", "vc": "spk"})
    assert resp.status_code == 303
    assert resp.headers["location"] == "/plan?point=tazovsky&day=2026-12-10&company=spk&saved=1#templates"
    names = day_plan.template_names()
    assert names[("tazovsky", "spk", "food")] == "новое пищ" and names[("gyda", "ooo", "fresh")] == "новое парное"
    page = plan.plan_page(point="tazovsky", day="2026-12-10", company="spk", saved="1")
    assert "Названия шаблонов сохранены" in page and "value='новое пищ'" in page and "<small>новое пищ</small>" in page
    assert "Названия шаблонов сохранены" not in plan.plan_page(point="tazovsky", day="2026-12-10", company="spk")


def test_template_form_without_view_and_with_junk(day):
    resp = save_templates({"t_gyda_ooo_food": "x", "day": "вчера", "vp": "x&y", "vc": "<b>", "t_evil_ooo_food": "y", "other": "z"})
    assert resp.headers["location"] == "/plan?saved=1#templates"
    assert day_plan.template_names()[("gyda", "ooo", "food")] == "x" and len(day_plan.explicit_marks()) == 0
    with day_plan._tconn() as c:
        assert c.execute("SELECT COUNT(*) FROM plan_templates").fetchone()[0] == 1          # чужие поля ничего не записали


def test_empty_field_in_the_form_resets_the_name(day):
    save_templates({"t_gyda_ooo_food": "временное"})
    save_templates({"t_gyda_ooo_food": ""})
    assert day_plan.template_names()[("gyda", "ooo", "food")] == "пищ за 08.12"


def test_templates_api_for_the_extension(day):
    day_plan.set_template_names({("tazovsky", "ooo", "nonfood"): "изменённое"})
    data = payload(plan.api_plan_templates())
    assert data["rows_per_page"] == 20 and len(data["templates"]) == 12
    assert [(t["point"], t["company"], t["part"]) for t in data["templates"]][:4] == [
        ("antipauta", "ooo", "fresh"), ("antipauta", "ooo", "food"), ("antipauta", "ooo", "nonfood"), ("gyda", "ooo", "fresh")]
    assert {(t["point"], t["company"], t["part"]): t["name"] for t in data["templates"]}[("tazovsky", "ooo", "nonfood")] == "изменённое"


def test_plan_json_has_template_names(day):
    items = payload(plan.api_plan(day="2026-12-10"))["items"]
    assert [it["template"] for it in items] == ["правильное пример", "свежее за 2026 год", "заморозка пищ 2026 год",
                                               "заморозка непищ за 2026 год", "Семен всех зарезать"]


# ---------- запуск очереди ----------

def test_run_request_from_the_page(day):
    resp = plan.plan_run(point="tazovsky", day="2026-12-10", mode="frozen", vp="tazovsky", vc="spk")
    assert resp.status_code == 303 and resp.headers["location"] == "/plan?point=tazovsky&day=2026-12-10&company=spk"
    assert day_plan.get_run()["mode"] == "frozen"
    page = plan.plan_page(point="tazovsky", day="2026-12-10")
    assert "Ждёт запуска в Меркурии" in page and "▶ Заморозка: осталось 2" in page
    plan.plan_run_clear(day="2026-12-10", vp="tazovsky", vc="")
    assert day_plan.get_run() is None and "Ждёт запуска" not in plan.plan_page(point="tazovsky", day="2026-12-10")


def test_run_request_junk_is_ignored(day):
    resp = plan.plan_run(point="tazovsky", day="вчера", mode="frozen", vp="x&y", vc="<b>")
    assert resp.headers["location"] == "/plan" and day_plan.get_run() is None
    plan.plan_run(point="tazovsky", day="2026-12-10", mode="всё", vp="", vc="")
    plan.plan_run(point="antipauta", day="2026-12-10", mode="frozen", vp="", vc="")          # у Антипаюты заморозки нет
    assert day_plan.get_run() is None


def test_queue_api_for_the_extension(day):
    assert payload(plan.api_plan_queue()) == {"run": None, "items": [], "rows_per_page": 20}
    plan.plan_run(point="tazovsky", day="2026-12-10", mode="fresh", vp="", vc="")
    data = payload(plan.api_plan_queue())
    assert data["run"]["mode"] == "fresh" and data["run"]["total"] == 2
    assert [(i["owner"], i["part"], i["template"]) for i in data["items"]] == [("br", "fresh", "свежее за 2026 год"), ("pr", "fresh", "Семен всех зарезать")]


# ---------- живой вес ----------

class FakeForm(dict):
    def getlist(self, name):
        v = self.get(name, [])
        return v if isinstance(v, list) else [v]


def save_weights(data):
    return asyncio.run(plan.plan_weights_save(FakeRequest(FakeForm(data))))


def test_weights_are_saved_from_the_page(day):
    resp = save_weights({"wk": ["tazovsky|2026-12-10|br", "tazovsky|2026-12-10|pr"], "wv": ["3 333", ""], "day": "2026-12-10", "vp": "tazovsky", "vc": "spk"})
    assert resp.status_code == 303 and resp.headers["location"] == "/plan?point=tazovsky&day=2026-12-10&company=spk&saved=w#weights"
    assert day_plan.live_weights() == {("tazovsky", "2026-12-10", "br"): 3333.0}
    page = plan.plan_page(point="tazovsky", day="2026-12-10", company="spk", saved="w")
    assert "Веса сохранены" in page and "value='3333'" in page and "Не введён вес: Частник" in page
    assert "Веса сохранены" not in plan.plan_page(point="tazovsky", day="2026-12-10", company="spk")
    assert "Названия шаблонов сохранены" not in page


def test_weights_form_junk_is_ignored(day):
    resp = save_weights({"wk": ["nowhere|2026-12-10|x", "мусор"], "wv": ["5", "6"], "day": "вчера", "vp": "x&y", "vc": "<b>"})
    assert resp.headers["location"] == "/plan?saved=w#weights" and day_plan.live_weights() == {}
    assert save_weights({"day": "2026-12-10"}).status_code == 303                      # форма без полей не ломает страницу


def test_weight_can_be_cleared_from_the_page(day):
    save_weights({"wk": ["tazovsky|2026-12-10|br"], "wv": ["100"]})
    save_weights({"wk": ["tazovsky|2026-12-10|br"], "wv": [""]})
    assert day_plan.live_weights() == {}


def test_queue_api_carries_weights(day):
    save_weights({"wk": ["tazovsky|2026-12-10|br"], "wv": ["3333"]})
    plan.plan_run(point="tazovsky", day="2026-12-10", mode="fresh", vp="", vc="")
    got = {i["owner"]: i["live_weight"] for i in payload(plan.api_plan_queue())["items"]}
    assert got == {"br": 3333.0, "pr": None}
