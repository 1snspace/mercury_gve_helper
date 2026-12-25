"""Страница «Все загруженные акты»: дерево, просмотр в формате шаблона, правка ячеек и возврат правок."""
import json
import os

import pytest

from app import act_editor as ae, acts_page as ap, act_store
from tests.helpers import make_act, owner

needs_templates = pytest.mark.skipif(not all(os.path.exists(p) for p in ae.TEMPLATES.values()), reason="нет шаблонов актов в templates/")

ADULT, HEAD, OVAL, ALL = "Оленина, 1 категория (взр)", "Головы", "Оленина, овал", "Северный олень (всего)"


def r(qd=None, wd=None, qf=None, wf=None):
    return {k: v for k, v in (("qty_d", qd), ("w_d", wd), ("qty_f", qf), ("w_f", wf)) if v is not None}


def meat(q, wd, wf):
    """Владелец, как его кладёт разбор акта: взрослые, овал и всего."""
    return {ADULT: r(q, wd, q, wf), OVAL: r(q, wd, q, wf), ALL: r(q, wd, q, wf), HEAD: r(q, q * 5.2, None, q * 5.0)}


@pytest.fixture
def day(db):
    """Тазовский 10.12: бригада СПК (10 голов) и частник (5); Антипаюта 10.12: двое, замороженный вес только в ИТОГО; Гыда 09.12 без разбивки."""
    tot = {n: {f: (a.get(f) or 0) + (b.get(f) or 0) for f in ("qty_d", "w_d", "qty_f", "w_f")} for n in meat(1, 1, 1)
           for a, b in [(meat(10, 500.0, 485.0)[n], meat(5, 250.0, 242.5)[n])]}
    db.save_act(make_act(point="tazovsky", date="2026-12-10", fingerprint="t", scopes={
        "__total__": owner("Все владельцы", "", tot), "br": owner("Бригада № 5", "spk", meat(10, 500.0, 485.0)),
        "pr": owner("Частник", "private", meat(5, 250.0, 242.5))}), "t.xlsx")
    db.save_act(make_act(point="antipauta", date="2026-12-10", fingerprint="a", scopes={
        "__total__": owner("Все владельцы", "", {ADULT: r(9, 450.0, None, 436.0), OVAL: r(9, 450.0, None, 436.0), ALL: r(9, 450.0, None, 436.0)}),
        "iv": owner("Иванов", "private", {ADULT: r(6, 300.0), OVAL: r(6, 300.0), ALL: r(6, 300.0)}),
        "pe": owner("Петров", "private", {ADULT: r(3, 150.0), OVAL: r(3, 150.0), ALL: r(3, 150.0)})}), "a.xlsx")
    db.save_act(make_act(point="gyda", date="2026-12-09", fingerprint="g", scopes={
        "__total__": owner("Все владельцы", "", meat(4, 200.0, 194.0))}), "g.xlsx")


def ids(db):
    return {(a["point"], a["date"]): a["id"] for a in db.list_acts()}


def data(db, act_id):
    return ap._raw(act_id)["data"]


def norm(x):
    """Данные акта для сравнения: числа как float (15 и 15.0 - одно и то же), пустое значение и отсутствие ключа равны."""
    if isinstance(x, dict):
        return {k: norm(v) for k, v in sorted(x.items()) if v is not None}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else x


# ---------- дерево ----------

def test_tree_groups_by_point_company_and_newest_date_first(day, db):
    db.save_act(make_act(point="tazovsky", date="2026-12-12", fingerprint="t2", scopes={"br": owner("Бригада № 5", "spk", meat(2, 100.0, 97.0))}), "t2.xlsx")
    t = ap.tree()
    assert [p["point"] for p in t] == ["antipauta", "gyda", "tazovsky"]                       # убойники в порядке плана
    taz = t[2]
    assert [c["code"] for c in taz["companies"]] == ["ooo", "spk"] and taz["single"] is False
    ooo, spk = taz["companies"]
    assert [a["date"] for a in spk["acts"]] == ["2026-12-12", "2026-12-10"]                    # новые сверху
    assert [a["date"] for a in ooo["acts"]] == ["2026-12-10"]                                  # в акте 12.12 частников нет
    assert (spk["acts"][1]["owners"], ooo["acts"][0]["owners"]) == (1, 1)
    assert t[0]["single"] is True and t[1]["single"] is True


def test_tree_html_marks_the_selected_act_and_edits(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    page = ap.tree_html(i, "spk")
    assert f'/acts?act={i}&company=spk' in page and f'/acts?act={i}&company=ooo' in page
    assert page.count('class="ai sel"') == 1 and "Тазовский" in page and "СПК «Тазовский»" in page
    assert "✎" not in page


def test_empty_base_page(db):
    assert "Актов пока нет" in ap.tree_html(None, "")
    assert "Выберите акт слева" in ap.page(None)


# ---------- просмотр ----------

@needs_templates
def test_view_has_owners_of_the_chosen_company_only(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    spk, ooo, both = ap.build_view(i, "spk"), ap.build_view(i, "ooo"), ap.build_view(i, "")
    assert [o["label"] for o in spk["act"]["owners"]] == ["Бригада № 5"] and spk["keys"] == ["br"]
    assert [o["label"] for o in ooo["act"]["owners"]] == ["Частник"] and ooo["keys"] == ["pr"]
    assert len(both["act"]["owners"]) == 2 and both["keys"] == ["br", "pr"]
    assert ap.build_view(9999) is None


@needs_templates
def test_page_shows_the_act_like_the_template_with_freeze(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    page = ap.page(i, "spk")
    assert "Показатель" in page and "Сводный акт приема передачи" in page and 'class="xl"' in page      # рисовальщик редактора актов
    assert 'data-k="0|Оленина, 1 категория (взр)|w_d"' in page and 'value="500.0"' in page
    assert "Выморозка" in page and "500.00 → 485.00" in page and "3.00%" in page
    assert "Скачать по шаблону" in page and f"/acts/{i}/delete" in page
    assert f"const ACT={i}," in page and 'COMPANY="spk"' in page


@needs_templates
def test_total_only_act_is_one_owner(day, db):
    i = ids(db)[("gyda", "2026-12-09")]
    v = ap.build_view(i)
    assert [o["label"] for o in v["act"]["owners"]] == ["Все владельцы"] and v["keys"] == ["__total__"]
    assert "Выморозка" in ap.page(i)


@needs_templates
def test_unopenable_act_does_not_break_the_page(day, db, monkeypatch):
    i = ids(db)[("gyda", "2026-12-09")]
    monkeypatch.setattr(ap, "build_view", lambda *a: (_ for _ in ()).throw(ValueError("плохие данные")))
    page = ap.page(i)
    assert "Не удалось открыть акт: плохие данные" in page and "Загруженные акты" in page


@needs_templates
def test_download_is_an_xlsx_by_template(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    resp = ap.download(i, "spk")
    assert resp.status_code == 200 and resp.body[:2] == b"PK"
    assert ap.download(9999).status_code == 404


# ---------- правка ----------

@needs_templates
def test_edit_changes_the_act_in_place_and_remembers_the_old_value(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    before = db.get_act(i, "br")
    view, err = ap.edit_cell(i, "spk", "0", ADULT, "w_d", "520,5")
    assert err is None and view is not None
    d = data(db, i)
    assert d["scopes"]["br"]["rows"][ADULT]["w_d"] == 520.5 and d["scopes"]["br"]["rows"][OVAL]["w_d"] == 520.5     # строки-суммы пересчитаны
    assert d["scopes"]["br"]["rows"][ALL]["w_d"] == 520.5
    assert d["scopes"]["pr"]["rows"][ADULT]["w_d"] == 250.0                                                           # чужой владелец не тронут
    assert d["scopes"]["__total__"]["rows"][ADULT]["w_d"] == 770.5 and d["scopes"]["__total__"]["rows"][OVAL]["w_d"] == 770.5
    assert d["edits"][f"br|{ADULT}|w_d"]["old"] == 500.0 and d["edits"][f"br|{ADULT}|w_d"]["new"] == 520.5
    after = db.get_act(i, "br")
    assert after["scope"] == before["scope"] and after["id"] == i and after["label"] == before["label"]              # ключи и подписи на месте
    assert [a["id"] for a in db.list_acts()].count(i) == 1


@needs_templates
def test_second_edit_keeps_the_very_first_old_value_and_typing_back_cancels_it(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    ap.edit_cell(i, "spk", "0", ADULT, "w_d", "510")
    ap.edit_cell(i, "spk", "0", ADULT, "w_d", "530")
    assert data(db, i)["edits"][f"br|{ADULT}|w_d"] == {"old": 500.0, "new": 530.0, "at": data(db, i)["edits"][f"br|{ADULT}|w_d"]["at"]}
    ap.edit_cell(i, "spk", "0", ADULT, "w_d", "500")
    assert "edits" not in data(db, i)


@needs_templates
def test_company_view_maps_the_owner_index_to_the_right_scope(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    ap.edit_cell(i, "ooo", "0", ADULT, "w_d", "260")                      # в виде «ООО» владелец 0 - это частник
    d = data(db, i)
    assert d["scopes"]["pr"]["rows"][ADULT]["w_d"] == 260.0 and d["scopes"]["br"]["rows"][ADULT]["w_d"] == 500.0
    assert f"pr|{ADULT}|w_d" in d["edits"]


@needs_templates
def test_empty_value_clears_the_cell(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    ap.edit_cell(i, "spk", "0", HEAD, "w_f", None)
    assert data(db, i)["scopes"]["br"]["rows"][HEAD]["w_f"] is None and data(db, i)["edits"][f"br|{HEAD}|w_f"]["new"] is None


@needs_templates
@pytest.mark.parametrize("owner_,field", [("5", "w_d"), ("-1", "w_d"), ("x", "w_d"), ("0", "bogus")])
def test_bad_cells_are_refused_and_nothing_is_written(day, db, owner_, field):
    i = ids(db)[("tazovsky", "2026-12-10")]
    snapshot = norm(data(db, i))
    view, err = ap.edit_cell(i, "", owner_, ADULT, field, "1")
    assert view is None and err == "Неверная ячейка"
    assert norm(data(db, i)) == snapshot
    assert ap.edit_cell(9999, "", "0", ADULT, "w_d", "1") == (None, "Акт не найден")


@needs_templates
def test_revert_one_and_revert_all(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    original = norm(data(db, i)["scopes"])
    ap.edit_cell(i, "", "0", ADULT, "w_d", "520")
    ap.edit_cell(i, "", "1", ADULT, "w_d", "260")
    assert len(data(db, i)["edits"]) == 2
    view, err = ap.revert(i, "", f"br|{ADULT}|w_d")
    assert err is None and list(data(db, i)["edits"]) == [f"pr|{ADULT}|w_d"]
    assert data(db, i)["scopes"]["br"]["rows"][ADULT]["w_d"] == 500.0 and data(db, i)["scopes"]["pr"]["rows"][ADULT]["w_d"] == 260.0
    ap.revert(i, "")
    assert "edits" not in data(db, i) and norm(data(db, i)["scopes"]) == original
    assert ap.revert(i, "", "нет|такой|правки")[1] == "Такой правки нет"


@needs_templates
def test_edited_cells_are_highlighted_and_listed(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    ap.edit_cell(i, "spk", "0", ADULT, "w_d", "520")
    page = ap.page(i, "spk")
    assert "xi manual" in page and "Исправлено вручную (1)" in page and f'data-revert="br|{ADULT}|w_d"' in page and "Вернуть все исходные значения (1)" in page
    assert "✎1" in ap.tree_html(i, "spk")


@needs_templates
def test_total_only_frozen_weight_is_shown_distributed_and_saved_with_the_first_edit(day, db):
    """Антипаюта: замороженный вес указан только в ИТОГО - в таблице он разложен по парному весу и помечен как расчёт."""
    i = ids(db)[("antipauta", "2026-12-10")]
    v = ap.build_view(i)
    assert [o["label"] for o in v["act"]["owners"]] == ["Иванов", "Петров"]
    w_f = [o["rows"][ADULT]["w_f"] for o in v["act"]["owners"]]
    assert round(sum(w_f), 2) == 436.0 and w_f[0] > w_f[1] and v["act"]["totals_f"][ADULT] == 436.0
    assert v["act"]["status"][f"0|{ADULT}|w_f"] == "dist" and v["dist"] == {(0, ADULT), (1, ADULT)}
    assert data(db, i)["scopes"]["iv"]["rows"][ADULT].get("w_f") is None            # просто открыв акт, в базе ничего не меняем
    ap.edit_cell(i, "", "0", ADULT, "w_f", "300")
    d = data(db, i)
    assert d["scopes"]["iv"]["rows"][ADULT]["w_f"] == 300.0 and d["scopes"]["pe"]["rows"][ADULT]["w_f"] == w_f[1]    # доля второго сохранена вместе
    assert list(d["edits"]) == [f"iv|{ADULT}|w_f"]                                                                  # а правка одна
    assert round(d["scopes"]["__total__"]["rows"][ADULT]["w_f"], 2) == round(300.0 + w_f[1], 2)


@needs_templates
def test_total_edit_distributes_over_owners_and_revert_restores_every_owner(day, db):
    i = ids(db)[("antipauta", "2026-12-10")]
    before = [o["rows"][ADULT]["w_f"] for o in ap.build_view(i)["act"]["owners"]]
    view, err = ap.edit_cell(i, "", "T", ADULT, "w_f", "440")
    assert err is None
    d = data(db, i)
    assert round(d["scopes"]["iv"]["rows"][ADULT]["w_f"] + d["scopes"]["pe"]["rows"][ADULT]["w_f"], 2) == 440.0
    assert d["scopes"]["__total__"]["rows"][ADULT]["w_f"] == 440.0 and len(d["edits"]) == 2
    assert ap.build_view(i)["act"]["status"][f"T|{ADULT}|w_f"] == "manual" and 'xi manual' in ap.page(i)         # подсвечено и ИТОГО
    ap.revert(i, "")
    d = data(db, i)
    assert "edits" not in d and [d["scopes"]["iv"]["rows"][ADULT]["w_f"], d["scopes"]["pe"]["rows"][ADULT]["w_f"]] == before
    assert round(d["scopes"]["__total__"]["rows"][ADULT]["w_f"], 2) == 436.0


@needs_templates
@pytest.mark.parametrize("value", [None, "", "0", "-5", "abc"])
def test_total_edit_needs_a_positive_number(day, db, value):
    i = ids(db)[("antipauta", "2026-12-10")]
    assert ap.edit_cell(i, "", "T", ADULT, "w_f", value) == (None, "Введите общий замороженный вес больше нуля")
    assert "edits" not in data(db, i)


@needs_templates
def test_owners_own_frozen_weights_are_shown_and_kept_as_they_are(day, db):
    """Тазовский: у бригады выморозка 3,0%, у частника 2,0% - ничего не усредняется ни при просмотре, ни при правке соседа."""
    i = ids(db)[("tazovsky", "2026-12-10")]
    ap.edit_cell(i, "", "1", ADULT, "w_f", "245")                               # частник: 250 -> 245 (2,0%)
    v = ap.build_view(i)
    assert [o["rows"][ADULT]["w_f"] for o in v["act"]["owners"]] == [485.0, 245.0]
    assert v["act"]["totals_f"][ADULT] == 730.0 and not v["dist"]
    ap.edit_cell(i, "", "0", ADULT, "w_d", "510")                               # правим бригаду: частник не меняется
    assert data(db, i)["scopes"]["pr"]["rows"][ADULT]["w_f"] == 245.0 and data(db, i)["scopes"]["br"]["rows"][ADULT]["w_f"] == 485.0
    assert data(db, i)["scopes"]["__total__"]["rows"][ADULT]["w_f"] == 730.0


@needs_templates
def test_total_edit_works_for_every_point(day, db):
    i = ids(db)[("tazovsky", "2026-12-10")]
    assert ap.edit_cell(i, "", "T", ADULT, "w_f", "720")[1] is None
    d = data(db, i)
    assert round(d["scopes"]["br"]["rows"][ADULT]["w_f"] + d["scopes"]["pr"]["rows"][ADULT]["w_f"], 2) == 720.0


@needs_templates
def test_company_view_does_not_spread_the_day_total_over_a_part_of_the_owners(day, db):
    i = ids(db)[("antipauta", "2026-12-10")]
    full = [o["rows"][ADULT]["w_f"] for o in ap.build_view(i)["act"]["owners"]]
    one = ap.build_view(i, "ooo")["act"]["owners"]
    assert [o["rows"][ADULT]["w_f"] for o in one] == full                   # доли считаются по всему акту, а не по показанным


# ---------- адреса и защита ----------

class Req:
    def __init__(self, body, helper="1"):
        self._b, self.headers = body, ({"x-helper": helper} if helper else {})

    async def json(self):
        return self._b


@needs_templates
def test_routes_require_the_helper_header_and_answer_with_html(day, db):
    import asyncio
    i = ids(db)[("tazovsky", "2026-12-10")]
    body = {"company": "spk", "owner": "0", "row": ADULT, "field": "w_d", "value": "510"}
    denied = asyncio.run(ap.api_cell(i, Req(body, helper="")))
    assert denied.status_code == 403 and "edits" not in data(db, i)
    ok = asyncio.run(ap.api_cell(i, Req(body)))
    reply = json.loads(ok.body)
    assert ok.status_code == 200 and reply["ok"] and "Исправлено вручную (1)" in reply["html"]
    bad = asyncio.run(ap.api_cell(i, Req({**body, "field": "bogus"})))
    assert bad.status_code == 400 and json.loads(bad.body)["error"] == "Неверная ячейка"
    rev = asyncio.run(ap.api_revert(i, Req({"company": "spk"})))
    assert rev.status_code == 200 and "edits" not in data(db, i)
    assert asyncio.run(ap.api_revert(i, Req({}, helper=""))).status_code == 403


def test_old_links_go_to_the_new_page():
    resp = ap.old_act_link(7)
    assert resp.status_code == 303 and resp.headers["location"] == "/acts?act=7"
