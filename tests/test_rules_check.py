"""Проверка правил (rules_check) и страница «Настройки → Правила»: разделы-кнопки, поиск, общее сохранение."""
import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import chrome, rules_check as rc

ROOT = Path(__file__).resolve().parent.parent
GOOD = {
    "tolerance_kg": 0.05, "freeze_percent": {"min": 1.5, "max": 4}, "freeze_tolerance": 1, "freeze_exempt": ["head"], "freeze_delay_days": 1,
    "shelf_life": {"fresh_days": 14, "frozen_carcass_months": 18, "frozen_other_months": 12}, "no_shelf_life_kinds": ["waste"],
    "stamp_codes": {"antipauta": "80-19-05", "tazovsky": "80-19-01", "gyda": "80-19-03"}, "labels": {"private": "Этикетка ООО", "spk": "Этикетка СПК"},
    "sack_kg": {"per": 20, "kamus_per": 50},
    "packaging": {"fresh": {k: "none" for k in rc.KINDS}, "frozen": {k: "ne_act" for k in rc.KINDS}},
    "purpose_by_kind": {k: "food" for k in rc.KINDS if k != "carcass"}, "purpose_carcass": {k: "food" for k in rc.CARCASS_ROWS},
    "purpose_hint": {p: "текст" for p in rc.PURPOSES}, "notice": {k: "текст" for k in rc.NOTICE_KEYS}, "finnoz_util_words": ["печен"],
}


def probs(data):
    return {(p["level"], p["path"]) for p in rc.check(data)}


def changed(path, value):
    d = copy.deepcopy(GOOD)
    cur = d
    keys = path.split(".")
    for k in keys[:-1]:
        cur = cur.setdefault(k, {})
    cur[keys[-1]] = value
    return d


def test_good_rules_have_no_problems():
    assert rc.check(GOOD) == []


def test_the_rules_json_of_the_project_has_no_errors():
    path = ROOT / "rules.json"
    if not path.exists():
        pytest.skip("нет rules.json")
    bad = [p for p in rc.check(json.loads(path.read_text(encoding="utf-8"))) if p["level"] == "error"]
    assert bad == []


@pytest.mark.parametrize("path,value,level", [
    ("tolerance_kg", -1, "error"), ("tolerance_kg", "много", "error"), ("tolerance_kg", 5, "warn"),
    ("freeze_percent", {"min": 4, "max": 4}, "error"), ("freeze_percent", {"min": 5, "max": 4}, "error"), ("freeze_percent", {"min": 0.111, "max": 4}, "warn"),
    ("freeze_percent", {"min": 1, "max": 150}, "error"),
    ("freeze_tolerance", -1, "error"), ("freeze_delay_days", 1.5, "error"), ("freeze_delay_days", 30, "warn"),
    ("shelf_life.fresh_days", 0, "error"), ("shelf_life.frozen_carcass_months", 120, "warn"),
    ("sack_kg.per", 0, "error"), ("sack_kg.kamus_per", "x", "error"),
    ("packaging.frozen.head", "в мешок", "error"), ("packaging.fresh.head", "sack_act", "error"),
    ("purpose_by_kind.heart", "кормить", "error"), ("purpose_carcass.finnoz", "", "error"),
    ("labels.private", "", "error"), ("stamp_codes.gyda", "", "warn"), ("stamp_codes.tazovsky", "801901", "warn"),
    ("notice.util", "", "warn"), ("purpose_hint.util", "", "warn"), ("finnoz_util_words", [], "warn"),
])
def test_problems_are_found_at_the_right_field(path, value, level):
    got = probs(changed(path, value))
    assert any(l == level and (p == path or p.startswith(path + ".")) for l, p in got), got


def test_lists_of_kinds_must_be_known_codes_in_a_list():
    assert ("warn", "freeze_exempt") in probs(changed("freeze_exempt", ["head", "рога"]))
    assert ("error", "no_shelf_life_kinds") in probs(changed("no_shelf_life_kinds", "waste"))


def test_missing_sections_are_warnings_not_errors():
    d = copy.deepcopy(GOOD)
    del d["shelf_life"], d["packaging"]
    got = probs(d)
    assert ("warn", "shelf_life") in got and ("warn", "packaging") in got and not any(l == "error" for l, _ in got)


def test_not_an_object_is_one_error():
    assert rc.check([1, 2]) == [{"level": "error", "path": "", "message": "Правила должны быть объектом JSON"}]


def test_act_editor_numbers_may_be_strings_with_a_comma_or_empty():
    d = changed("act_editor", {"camus_per_head": "4", "round_digits": "1", "k_default": "2,5", "owner_max": 15, "owner_high": 10, "tolerance": "",
                               "k": {"antipauta": {"meat": "3", "sub": "3"}, "tazovsky": {"meat": "", "sub": ""}, "gyda": {"meat": "", "sub": ""}},
                               "other": {"antipauta": {"head": {"adult": 5.2, "calf": "", "pct": 3}}}})
    assert [p for p in rc.check(d) if p["level"] != "info"] == []
    assert any(p["path"] == "act_editor.k.tazovsky.meat" and p["level"] == "info" for p in rc.check(d))


@pytest.mark.parametrize("path,value", [("act_editor.camus_per_head", 0), ("act_editor.round_digits", 1.5), ("act_editor.k_default", 120), ("act_editor.owner_high", 20),
                                        ("act_editor.k.antipauta.meat", "abc"), ("act_editor.other.antipauta.head.adult", 0), ("act_editor.other.antipauta.head.pct", 101)])
def test_act_editor_values_are_checked(path, value):
    base = {"camus_per_head": 4, "round_digits": 1, "k_default": 2.5, "owner_max": 15, "owner_high": 10,
            "k": {"antipauta": {"meat": 3, "sub": 3}}, "other": {"antipauta": {"head": {"adult": 5.2, "calf": "", "pct": 3}}}}
    d = copy.deepcopy(GOOD)
    d["act_editor"] = base
    cur = d
    keys = path.split(".")
    for k in keys[:-1]:
        cur = cur[k]
    cur[keys[-1]] = value
    assert any(p["path"] == path and p["level"] == "error" for p in rc.check(d)), rc.check(d)


def test_problems_are_sorted_errors_first_and_counted():
    d = changed("tolerance_kg", -1)
    d["freeze_percent"] = {"min": 0.1, "max": 4}
    ps = rc.check(d)
    assert [p["level"] for p in ps] == sorted((p["level"] for p in ps), key=lambda x: rc.LEVELS[x])
    assert rc.summary(ps) == {"errors": 1, "warnings": 1, "infos": 0}


def test_routes_check_the_form_values_and_the_saved_rules(monkeypatch):
    monkeypatch.setattr(rc.rules, "load", lambda: GOOD)
    saved = json.loads(rc.api_check_saved().body)
    assert saved["ok"] and saved["errors"] == 0 and saved["problems"] == []

    class Req:
        def __init__(self, body):
            self._b = body

        async def json(self):
            if self._b is None:
                raise ValueError("нет")
            return self._b

    r = asyncio.run(rc.api_check_form(Req(changed("tolerance_kg", -3))))
    assert json.loads(r.body)["errors"] == 1 and r.status_code == 200
    assert asyncio.run(rc.api_check_form(Req(None))).status_code == 400


# ---------- страница /admin ----------

ADMIN = ('<html><head></head><body><header><nav><button data-tab="rules">Правила</button></nav><span class="svc"></span></header>'
         '<section id="tab-rules" class="hidden"><label>Код клейма Гыда (пока не задан)</label></section></body></html>')


def test_admin_page_gets_the_rules_navigation_after_the_settings_script():
    out = chrome.decorate("/admin", ADMIN)
    assert out.index("openSettings=function") < out.index("renderForm=function(){_rf.apply")
    assert "/admin/api/rules/check" in out and "Сохранить всё и применить" in out and "rlSave" in out
    assert "Код клейма Гыда (пока не задан)" not in out and "Код клейма Гыда" in out                       # код уже задан в rules.json
    assert chrome.decorate("/admin", out) == out


def test_the_project_is_connected_to_the_check_routes():
    src = (ROOT / "app" / "ext_api.py").read_text(encoding="utf-8")
    assert "rules_check_router" in src and "app.include_router(rules_check_router)" in src
