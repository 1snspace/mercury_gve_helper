"""План дня (day_plan): очередь транзакций «парное / заморозка пищевая / заморозка непищевая», отметки о готовности, страница /plan."""
import pytest

from app import day_plan as dp, statuses
from tests.helpers import make_act, owner

LIVER_F = {"name": "Печень оленья замороженная", "volume": 19, "unit": "кг"}
HIDE_F = {"name": "Шкуры оленьи сырые замороженные", "volume": 58, "unit": "кг"}
CARC_F = {"name": "Туши и полутуши оленей замороженные, овал", "volume": 490, "unit": "кг"}
CARC_FRESH = {"name": "Туши и полутуши оленей свежие, овал", "volume": 500, "unit": "кг"}
KAMUS_F = {"name": "Камус оленей замороженный", "volume": 40, "unit": "шт"}


def r(qd=None, wd=None, qf=None, wf=None):
    return {k: v for k, v in (("qty_d", qd), ("w_d", wd), ("qty_f", qf), ("w_f", wf)) if v is not None}


@pytest.fixture
def day(db):
    """Тазовский 10.12: бригада № 5 (парное и заморозка, пищевая и непищевая части), частник (только парное, камус без замороженных весов);
    Антипаюта 10.12: один владелец, только парное; Гыда 09.12: акт без разбивки (парное и пищевая заморозка)."""
    db.save_act(make_act(point="tazovsky", date="2026-12-10", fingerprint="t", scopes={
        "br": owner("Бригада № 5", "spk", {"Оленина, овал": r(10, 500.0, 10, 490.0), "Печень": r(10, 20.0, 10, 19.0),
                                          "Шкуры, овал «»": r(10, 60.0, 10, 58.0), "Камус": r(40, None, 40, None)}),
        "pr": owner("Частник", "private", {"Оленина, овал": r(3, 150.0), "Камус": r(6)})}), "t.xlsx")
    db.save_act(make_act(point="antipauta", date="2026-12-10", fingerprint="a", scopes={
        "iv": owner("Иванов", "private", {"Оленина, овал": r(5, 250.0)})}), "a.xlsx")
    db.save_act(make_act(point="gyda", date="2026-12-09", fingerprint="g", scopes={
        "__total__": owner("Все владельцы", "", {"Оленина, овал": r(4, 200.0, 4, 195.0)})}), "g.xlsx")


def keys(items):
    return [(it["point"], it["owner"], it["part"]) for it in items]


# ---------- какая это транзакция ----------

def test_classify_lines():
    assert dp.classify_lines([CARC_FRESH]) == {"frozen": False, "parts": ["fresh"]}
    assert dp.classify_lines([CARC_F, LIVER_F]) == {"frozen": True, "parts": ["food"]}
    assert dp.classify_lines([HIDE_F, KAMUS_F]) == {"frozen": True, "parts": ["nonfood"]}
    assert dp.classify_lines([CARC_F, HIDE_F]) == {"frozen": True, "parts": ["food", "nonfood"]}
    assert dp.classify_lines([{"name": "Что-то непонятное", "volume": 1, "unit": "кг"}]) == {"frozen": False, "parts": []}
    assert dp.classify_lines([]) == {"frozen": False, "parts": []}


def test_classify_trusts_the_extension_decision_on_frozen():
    # шаблон непищевой части: названия без слов «свежие/замороженные» не должны превратиться в парное
    neutral = {"name": "Шкуры оленьи сырые", "volume": 58, "unit": "кг"}
    assert dp.classify_lines([neutral], frozen=True) == {"frozen": True, "parts": ["nonfood"]}
    assert dp.classify_lines([CARC_F], frozen=False) == {"frozen": False, "parts": ["fresh"]}


# ---------- что нужно оформить ----------

def test_needs_of_an_owner_with_all_data(day):
    br = next(o for a in dp.collect_acts() for o in a["owners"] if o["key"] == "br")
    assert br["needs"] == {"fresh": {"positions": 4, "kg": 580.0, "pieces": 40},
                           "food": {"positions": 2, "kg": 509.0, "pieces": 0},
                           "nonfood": {"positions": 2, "kg": 58.0, "pieces": 40}}


def test_frozen_parts_appear_only_when_frozen_weights_exist(day):
    pr = next(o for a in dp.collect_acts() for o in a["owners"] if o["key"] == "pr")
    assert list(pr["needs"]) == ["fresh"]                   # камус есть, а замороженных весов ещё нет - заморозки в плане нет
    assert pr["needs"]["fresh"] == {"positions": 2, "kg": 150.0, "pieces": 6}


def test_total_only_act_is_one_owner(day):
    gyda = next(a for a in dp.collect_acts() if a["point"] == "gyda")
    assert [(o["label"], sorted(o["needs"])) for o in gyda["owners"]] == [("Все владельцы", ["food", "fresh"])]


def test_queue_order_and_numbers(day):
    items = dp.plan("2026-12-10")
    assert keys(items) == [("antipauta", "iv", "fresh"), ("tazovsky", "br", "fresh"), ("tazovsky", "br", "food"),
                           ("tazovsky", "br", "nonfood"), ("tazovsky", "pr", "fresh")]       # убойники в фиксированном порядке, хотя Тазовский загружен первым
    assert [it["n"] for it in items] == [1, 2, 3, 4, 5]
    assert [it["part_title"] for it in items[1:4]] == ["Парное", "Заморозка пищевая", "Заморозка непищевая"]    # порядок: парное, пищевая, непищевая
    assert [it["next"] for it in items] == [True, False, False, False, False]


def test_fixed_point_order_inside_a_day(day, db):
    db.save_act(make_act(point="gyda", date="2026-12-10", fingerprint="g2", scopes={"x": owner("Петров", "private", {"Оленина, овал": r(2, 100.0)})}), "g2.xlsx")
    assert [it["point"] for it in dp.plan("2026-12-10")] == ["antipauta", "gyda", "tazovsky", "tazovsky", "tazovsky", "tazovsky"]
    assert dp.point_rank("antipauta") < dp.point_rank("gyda") < dp.point_rank("tazovsky") < dp.point_rank("новый-убойник")


def test_numbering_restarts_each_day(day):
    items = dp.plan()
    assert [(it["day"], it["n"]) for it in items][:2] == [("2026-12-09", 1), ("2026-12-09", 2)]
    assert [it["n"] for it in items if it["day"] == "2026-12-10"] == [1, 2, 3, 4, 5]


# ---------- что уже готово ----------

def test_nothing_done_by_default(day):
    assert all(not it["done"] and it["source"] == "" for it in dp.plan("2026-12-10"))


def test_old_marks_close_fresh_and_both_frozen_parts_for_old_days(day):
    statuses.mark("tazovsky", "2026-12-10", "pr", slaughtered=True)
    statuses.mark("gyda", "2026-12-09", "__total__", slaughtered=True, frozen=True)
    items = {(it["point"], it["owner"], it["part"]): it for it in dp.plan()}
    assert items[("tazovsky", "pr", "fresh")]["done"] and items[("tazovsky", "pr", "fresh")]["source"] == "mark"
    assert not items[("tazovsky", "br", "fresh")]["done"]
    assert items[("gyda", "__total__", "fresh")]["done"] and items[("gyda", "__total__", "fresh")]["source"] == "mark"
    assert items[("gyda", "__total__", "food")]["done"] and items[("gyda", "__total__", "food")]["source"] == "mark"


def test_explicit_record_beats_old_marks(day):
    statuses.mark("tazovsky", "2026-12-10", "br", slaughtered=True, frozen=True)
    dp.set_done("tazovsky", "2026-12-10", "br", "food", True)
    items = {it["part"]: it for it in dp.plan("2026-12-10") if it["owner"] == "br"}
    assert items["fresh"]["done"] and items["fresh"]["source"] == "mark"      # парное - по прежней отметке «забиты»
    assert items["food"]["done"] and items["food"]["source"] == "plan"
    # прежняя отметка «заморожены» ставится после каждой части, поэтому непищевую она одна не закрывает, пока есть записи плана
    assert not items["nonfood"]["done"]


def test_manual_undo_overrides_old_mark(day):
    statuses.mark("tazovsky", "2026-12-10", "br", slaughtered=True)
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", False)
    fresh = next(it for it in dp.plan("2026-12-10") if it["owner"] == "br" and it["part"] == "fresh")
    assert not fresh["done"] and fresh["source"] == "plan"


def test_next_item_moves_forward_as_work_is_done(day):
    dp.set_done("antipauta", "2026-12-10", "iv", "fresh", True)
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    dp.set_done("tazovsky", "2026-12-10", "br", "food", True)
    items = dp.plan("2026-12-10")
    assert [it["next"] for it in items] == [False, False, False, True, False]
    dp.set_done("tazovsky", "2026-12-10", "br", "nonfood", True)
    assert next(it for it in dp.plan("2026-12-10") if it["next"])["owner"] == "pr"


def test_set_done_rejects_unknown_part(day):
    with pytest.raises(ValueError):
        dp.set_done("tazovsky", "2026-12-10", "br", "wrong", True)


# ---------- сообщение расширения «транзакция оформлена» ----------

def test_record_done_from_extension_marks_the_right_part(day):
    act_id = next(a["id"] for a in dp.collect_acts() if a["point"] == "tazovsky")
    res = dp.record_done({"actId": act_id, "actScope": "br", "lines": [CARC_F, LIVER_F], "frozen": True, "tx": "12345"})
    assert res == {"ok": True, "label": "Тазовский 10.12.2026 · Бригада № 5", "parts": ["food"]}
    items = {it["part"]: it for it in dp.plan("2026-12-10") if it["owner"] == "br"}
    assert items["food"]["done"] and items["food"]["source"] == "plan"
    assert not items["fresh"]["done"] and not items["nonfood"]["done"]


def test_record_done_errors(day):
    assert dp.record_done({"actId": 999, "lines": [CARC_F]})["error"] == "Акт не найден"
    assert dp.record_done({})["error"] == "Акт не найден"
    act_id = next(a["id"] for a in dp.collect_acts() if a["point"] == "tazovsky")
    assert "Не удалось определить часть" in dp.record_done({"actId": act_id, "actScope": "br", "lines": []})["error"]


def test_manual_mark_only_for_items_in_the_plan(day):
    assert dp.mark_item("tazovsky", "2026-12-10", "br", "nonfood", True) is True
    assert dp.mark_item("tazovsky", "2026-12-10", "pr", "food", True) is False       # у частника заморозки в плане нет
    assert dp.mark_item("tazovsky", "2026-12-11", "br", "fresh", True) is False       # в этот день актов нет
    assert len(dp.explicit_marks()) == 1


# ---------- сводка по дням и страница ----------

def test_days_summary_and_default_day(day):
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    summary = dp.days_summary(dp.plan())
    assert summary == [{"day": "2026-12-10", "total": 5, "done": 1, "open": 4}, {"day": "2026-12-09", "total": 2, "done": 0, "open": 2}]
    assert dp.default_day(summary) == "2026-12-10"
    done = [{"day": "2026-12-10", "total": 1, "done": 1, "open": 0}, {"day": "2026-12-09", "total": 1, "done": 1, "open": 0}]
    assert dp.default_day(done) == "2026-12-10"
    assert dp.default_day([]) is None
    mixed = [{"day": "2026-12-10", "total": 1, "done": 1, "open": 0}, {"day": "2026-12-09", "total": 1, "done": 0, "open": 1}]
    assert dp.default_day(mixed) == "2026-12-09"                  # неоформленное за прошлые дни важнее


# ---------- хозяйства, дерево и выбор ----------

@pytest.mark.parametrize("point,otype,company", [("tazovsky", "spk", dp.COMPANY_SPK), ("tazovsky", "private", dp.COMPANY_OOO),
                                                 ("antipauta", "spk", dp.COMPANY_OOO), ("gyda", "private", dp.COMPANY_OOO), ("tazovsky", "", dp.COMPANY_OOO)])
def test_company_of(point, otype, company):
    assert dp.company_of(point, otype) == company


def test_company_rule_is_the_same_as_in_the_accountant_report():
    from app import recon_report
    for point in ("tazovsky", "antipauta", "gyda"):
        for otype in ("spk", "private", ""):
            assert ("СПК" in dp.company_of(point, otype)) == ("СПК" in recon_report._company(point, otype))


def test_tree_points_days_and_companies(day):
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    tree = dp.build_tree(dp.plan())
    assert [p["point"] for p in tree] == ["antipauta", "gyda", "tazovsky"]                    # фиксированный порядок
    taz = tree[2]
    assert (taz["total"], taz["done"], taz["open"]) == (4, 1, 3)
    assert [d["day"] for d in taz["days"]] == ["2026-12-10"]
    comps = {c["code"]: (c["company"], c["total"], c["done"]) for c in taz["days"][0]["companies"]}
    assert comps == {"ooo": (dp.COMPANY_OOO, 1, 0), "spk": (dp.COMPANY_SPK, 3, 1)}           # частник - ООО, бригада - СПК
    assert [c["code"] for c in tree[0]["days"][0]["companies"]] == ["ooo"]                    # у Антипаюты одно хозяйство


def test_tree_days_are_newest_first(db):
    for d in ("2026-12-01", "2026-12-03", "2026-12-02"):
        db.save_act(make_act(point="gyda", date=d, fingerprint=d, scopes={"a": owner("И", "private", {"Оленина, овал": r(1, 50.0)})}), "a.xlsx")
    assert [d["day"] for d in dp.build_tree(dp.plan())[0]["days"]] == ["2026-12-03", "2026-12-02", "2026-12-01"]


def test_filter_items(day):
    items = dp.plan()
    assert len(dp.filter_items(items)) == 7
    assert len(dp.filter_items(items, point="tazovsky")) == 4
    assert len(dp.filter_items(items, point="tazovsky", day="2026-12-10", company="spk")) == 3
    assert len(dp.filter_items(items, day="2026-12-10")) == 5
    assert dp.filter_items(items, point="gyda", company="spk") == []


def test_resolve_selection_defaults_and_validation(day):
    items = dp.plan()
    assert dp.resolve_selection(items) == {"point": "", "day": "2026-12-10", "company": ""}
    assert dp.resolve_selection(items, "tazovsky", "2026-12-10", "spk") == {"point": "tazovsky", "day": "2026-12-10", "company": "spk"}
    assert dp.resolve_selection(items, "gyda") == {"point": "gyda", "day": "2026-12-09", "company": ""}         # у Гыды только 09.12
    assert dp.resolve_selection(items, "gyda", "2026-12-10") == {"point": "gyda", "day": "2026-12-09", "company": ""}
    assert dp.resolve_selection(items, "tazovsky", "2026-12-10", "xxx")["company"] == ""
    assert dp.resolve_selection(items, "antipauta", "2026-12-10", "spk")["company"] == ""                     # СПК у Антипаюты нет
    assert dp.resolve_selection(items, "нет-такого")["point"] == ""
    assert dp.resolve_selection([], "tazovsky") == {"point": "", "day": "", "company": ""}


def sel_of(items, **kw):
    return dp.resolve_selection(items, **kw)


def test_page_shows_the_selected_branch_and_hides_the_rest(day):
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    items = dp.plan()
    sel = sel_of(items, point="tazovsky", day="2026-12-10", company="spk")
    page = dp.page_html(items, dp.build_tree(items), sel, "<style></style>")
    assert "План дня 10.12.2026" in page and "<h3>Тазовский · СПК «Тазовский»</h3>" in page
    assert "Готово <b>1</b> из <b>3</b>, осталось <b>2</b> (весь день: 5)" in page
    table = page.split("<th>№</th>", 1)[1]                                                      # таблица очереди (таблица весов выше показывает весь день убойника)
    assert "Бригада № 5" in page and "Частник" not in table and "Иванов" not in page            # частник и Антипаюта не в выбранной ветке
    assert page.count("▶ следующая") == 0                                                       # следующая в этом дне - Антипаюта, её здесь нет
    assert "Заморозка пищевая" in page and "позиций: 2 · 509.00 кг" in page


def test_page_tree_links_and_progress(day):
    items = dp.plan()
    page = dp.page_html(items, dp.build_tree(items), sel_of(items, point="tazovsky", day="2026-12-10"), "")
    assert "<a href='/plan?point=tazovsky&day=2026-12-10'>10.12.2026</a> <small>0/4</small>" in page
    assert "<a href='/plan?point=tazovsky&day=2026-12-10&company=spk'>СПК «Тазовский»</a> <small>0/3</small>" in page
    assert "<a href='/plan?point=tazovsky&day=2026-12-10&company=ooo'>ООО «Тазовские олени»</a> <small>0/1</small>" in page
    assert page.index("Антипаюта") < page.index("Гыда") < page.index("Тазовский")                  # порядок убойников в дереве
    assert "<details open><summary class='sel'><a href='/plan?point=tazovsky&day=2026-12-10'>" in page   # выбранный день раскрыт и подсвечен


def test_page_whole_day_shows_all_points_in_queue_order(day):
    items = dp.plan()
    page = dp.page_html(items, dp.build_tree(items), sel_of(items), "")
    assert "<h3>все убойники</h3>" in page and page.count("▶ следующая") == 1
    assert page.index("Иванов") < page.index("Бригада № 5")                                       # Антипаюта раньше Тазовского
    assert "name='vp' value=''" in page and "name='vc' value=''" in page


def test_manual_mark_form_remembers_the_view(day):
    items = dp.plan()
    page = dp.page_html(items, dp.build_tree(items), sel_of(items, point="tazovsky", day="2026-12-10", company="spk"), "")
    assert "name='vp' value='tazovsky'" in page and "name='vc' value='spk'" in page
    assert "action='/plan/mark'" in page and "name='done' value='1'" in page


def test_page_escapes_names_and_handles_no_acts(db):
    db.save_act(make_act(point="tazovsky", date="2026-12-10", scopes={"<x>": owner("<b>Ива'нов</b>", "private", {"Оленина, овал": r(1, 50.0)})}), "a.xlsx")
    items = dp.plan()
    page = dp.page_html(items, dp.build_tree(items), sel_of(items), "")
    assert "&lt;b&gt;Ива&#x27;нов&lt;/b&gt;" in page and "<b>Ива'нов</b>" not in page and "value='&lt;x&gt;'" in page
    assert "Загруженных актов нет" in dp.page_html([], [], sel_of([]))


# ---------- названия шаблонов Меркурия ----------

OWNER_TEMPLATES = {      # так шаблоны названы в Меркурии на 24.12.2026
    ("antipauta", "ooo"): ("правильное пример", "для семы новый заморозка пищ ноя дек 2026", "для семы заморозка непищ ноя дек 2026"),
    ("tazovsky", "ooo"): ("Семен всех зарезать", "заморозка пищ за 2026год", "заморозка непищ за 2026"),
    ("tazovsky", "spk"): ("свежее за 2026 год", "заморозка пищ 2026 год", "заморозка непищ за 2026 год"),
    ("gyda", "ooo"): ("9.12 свежее", "пищ за 08.12", "непищ за 08.12"),
}


def test_default_template_names_are_the_ones_from_mercury(db):
    names = dp.template_names()
    assert len(names) == 12
    for (point, code), (fresh, food, nonfood) in OWNER_TEMPLATES.items():
        assert (names[(point, code, "fresh")], names[(point, code, "food")], names[(point, code, "nonfood")]) == (fresh, food, nonfood)


def test_template_groups_cover_every_company_of_every_point():
    assert dp.TEMPLATE_GROUPS == (("antipauta", "ooo"), ("gyda", "ooo"), ("tazovsky", "ooo"), ("tazovsky", "spk"))
    assert dp.TEMPLATE_ROWS_PER_PAGE == 20
    assert set(dp.DEFAULT_TEMPLATES) == {(p, c, part) for p, c in dp.TEMPLATE_GROUPS for part in dp.PART_KEYS}


def test_changed_name_replaces_only_that_template(db):
    assert dp.set_template_names({("gyda", "ooo", "food"): "  пищ за 10.12  "}) == 1
    names = dp.template_names()
    assert names[("gyda", "ooo", "food")] == "пищ за 10.12"                   # пробелы по краям убраны
    assert names[("gyda", "ooo", "fresh")] == "9.12 свежее" and names[("tazovsky", "spk", "food")] == "заморозка пищ 2026 год"


def test_empty_or_default_name_returns_to_default(db):
    dp.set_template_names({("gyda", "ooo", "food"): "другое"})
    dp.set_template_names({("gyda", "ooo", "food"): "   "})
    assert dp.template_names()[("gyda", "ooo", "food")] == "пищ за 08.12"
    with dp._tconn() as c:
        assert c.execute("SELECT COUNT(*) FROM plan_templates").fetchone()[0] == 0          # пустая запись не остаётся в базе
    dp.set_template_names({("gyda", "ooo", "food"): "другое"})
    dp.set_template_names({("gyda", "ooo", "food"): "пищ за 08.12"})
    assert dp.template_names()[("gyda", "ooo", "food")] == "пищ за 08.12"
    with dp._tconn() as c:
        assert c.execute("SELECT COUNT(*) FROM plan_templates").fetchone()[0] == 0


def test_unknown_keys_and_ugly_names_are_handled(db):
    assert dp.set_template_names({("antipauta", "spk", "fresh"): "лишнее", ("nowhere", "ooo", "food"): "лишнее"}) == 0   # у Антипаюты СПК нет
    dp.set_template_names({("gyda", "ooo", "fresh"): "строка\nс переводом\r\nстроки"})
    assert dp.template_names()[("gyda", "ooo", "fresh")] == "строка с переводом  строки"
    dp.set_template_names({("gyda", "ooo", "nonfood"): "я" * 500})
    assert len(dp.template_names()[("gyda", "ooo", "nonfood")]) == dp.TEMPLATE_NAME_MAX


def test_each_plan_item_knows_its_template(day):
    items = {(it["point"], it["owner"], it["part"]): it["template"] for it in dp.plan("2026-12-10")}
    assert items[("antipauta", "iv", "fresh")] == "правильное пример"
    assert items[("tazovsky", "pr", "fresh")] == "Семен всех зарезать"                         # частник Тазовского - ООО
    assert items[("tazovsky", "br", "fresh")] == "свежее за 2026 год"                           # бригада - СПК
    assert items[("tazovsky", "br", "food")] == "заморозка пищ 2026 год"
    assert items[("tazovsky", "br", "nonfood")] == "заморозка непищ за 2026 год"
    assert dp.plan("2026-12-09")[1]["template"] == "пищ за 08.12"                              # Гыда, пищевая заморозка


def test_renamed_template_reaches_the_plan(day):
    dp.set_template_names({("tazovsky", "spk", "food"): "новое название"})
    food = next(it for it in dp.plan("2026-12-10") if it["owner"] == "br" and it["part"] == "food")
    assert food["template"] == "новое название"


def test_form_fields_roundtrip():
    form = {"t_gyda_ooo_food": "а", "t_tazovsky_spk_fresh": "б", "day": "2026-12-10", "t_x_y_z": "в", "t_antipauta_spk_fresh": "г"}
    assert dp.parse_template_form(form) == {("gyda", "ooo", "food"): "а", ("tazovsky", "spk", "fresh"): "б"}
    assert dp.field_name("tazovsky", "spk", "nonfood") == "t_tazovsky_spk_nonfood"


def test_group_titles():
    assert [dp.group_title(p, c) for p, c in dp.TEMPLATE_GROUPS] == ["Антипаюта", "Гыда", "Тазовский · ООО «Тазовские олени»", "Тазовский · СПК «Тазовский»"]


def test_page_has_an_editable_template_table(day):
    dp.set_template_names({("gyda", "ooo", "food"): 'с "кавычками" и \'апострофом\' <b>'})
    items = dp.plan()
    page = dp.page_html(items, dp.build_tree(items), sel_of(items, point="tazovsky", day="2026-12-10", company="spk"), "", dp.template_names())
    assert "<details id='templates'" in page and "action='/plan/templates'" in page and "по 20 шаблонов" in page
    assert page.count("<input name='t_") == 12
    assert "name='t_tazovsky_spk_food' value='заморозка пищ 2026 год'" in page
    assert "value='с &quot;кавычками&quot; и &#x27;апострофом&#x27; &lt;b&gt;'" in page and "<b>'" not in page
    assert "name='vp' value='tazovsky'" in page and "name='vc' value='spk'" in page and "name='day' value='2026-12-10'" in page
    assert "Шаблон Меркурия" in page and "<small>заморозка пищ 2026 год</small>" in page          # шаблон виден и в таблице очереди
    assert "Названия шаблонов сохранены" not in page
    saved = dp.page_html(items, dp.build_tree(items), sel_of(items), "", None, True)
    assert "Названия шаблонов сохранены" in saved and "value='правильное пример'" in saved           # без переданных названий - значения по умолчанию


# ---------- запуск очереди в Меркурии ----------

def keys2(items):
    return [(it["owner"], it["part"]) for it in items]


def test_fresh_run_takes_every_owner_of_the_day(day):
    assert keys2(dp.run_items("tazovsky", "2026-12-10", "fresh")) == [("br", "fresh"), ("pr", "fresh")]


def test_frozen_run_is_food_then_nonfood_for_each_owner(db):
    db.save_act(make_act(point="tazovsky", date="2026-12-16", scopes={
        "a": owner("Бригада № 1", "spk", {"Оленина, овал": r(1, 100.0, 1, 95.0), "Шкуры, овал «»": r(1, 10.0, 1, 9.0)}),
        "b": owner("Бригада № 2", "spk", {"Оленина, овал": r(1, 80.0, 1, 76.0), "Шкуры, овал «»": r(1, 8.0, 1, 7.0)})}), "t.xlsx")
    assert keys2(dp.run_items("tazovsky", "2026-12-16", "frozen")) == [("a", "food"), ("a", "nonfood"), ("b", "food"), ("b", "nonfood")]


def test_done_transactions_are_not_in_the_run(day):
    dp.set_done("tazovsky", "2026-12-10", "br", "food", True)
    assert keys2(dp.run_items("tazovsky", "2026-12-10", "frozen")) == [("br", "nonfood")]
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    assert keys2(dp.run_items("tazovsky", "2026-12-10", "fresh")) == [("pr", "fresh")]


def test_other_points_and_days_are_not_mixed_in(day):
    assert dp.run_items("antipauta", "2026-12-10", "frozen") == []
    assert [it["point"] for it in dp.run_items("gyda", "2026-12-09", "frozen")] == ["gyda"]
    assert dp.run_items("tazovsky", "2026-12-09", "fresh") == []


def test_mode_counts(day):
    assert dp.mode_counts(dp.plan(), "tazovsky", "2026-12-10") == {"fresh": 2, "frozen": 2}
    assert dp.mode_counts(dp.plan(), "antipauta", "2026-12-10") == {"fresh": 1, "frozen": 0}


def test_run_request_is_stored_replaced_and_cleared(day):
    assert dp.get_run() is None
    assert dp.set_run("tazovsky", "2026-12-10", "frozen") is True
    run = dp.get_run()
    assert (run["point"], run["day"], run["mode"], run["mode_title"], run["point_name"]) == ("tazovsky", "2026-12-10", "frozen", "Заморозка", "Тазовский")
    assert dp.set_run("antipauta", "2026-12-10", "fresh") is True
    assert dp.get_run()["point"] == "antipauta"                     # новый запрос заменяет прежний
    dp.clear_run()
    assert dp.get_run() is None


def test_run_request_is_refused_when_there_is_nothing_to_do(day):
    assert dp.set_run("antipauta", "2026-12-10", "frozen") is False     # заморозки у Антипаюты нет
    assert dp.set_run("tazovsky", "2026-12-10", "everything") is False
    assert dp.set_run("nowhere", "2026-12-10", "fresh") is False
    assert dp.set_run("tazovsky", "2026-12-11", "fresh") is False
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    dp.set_done("tazovsky", "2026-12-10", "pr", "fresh", True)
    assert dp.set_run("tazovsky", "2026-12-10", "fresh") is False       # всё уже оформлено
    assert dp.get_run() is None


def test_queue_payload_for_the_extension(day):
    assert dp.queue_payload() == {"run": None, "items": [], "rows_per_page": 20}
    dp.set_run("tazovsky", "2026-12-10", "frozen")
    p = dp.queue_payload()
    assert p["run"]["total"] == 2 and p["rows_per_page"] == 20
    first = p["items"][0]
    assert first == {"n": 3, "point": "tazovsky", "point_name": "Тазовский", "day": "2026-12-10", "owner": "br", "label": "Бригада № 5",
                     "company": "СПК «Тазовский»", "part": "food", "part_title": "Заморозка пищевая", "template": "заморозка пищ 2026 год",
                     "act_id": first["act_id"], "act_scope": "br", "act_label": "Тазовский 10.12.2026 · Бригада № 5", "heads": None, "live_weight": None}
    assert [i["part"] for i in p["items"]] == ["food", "nonfood"]


def test_payload_reflects_progress_made_after_the_request(day):
    dp.set_run("tazovsky", "2026-12-10", "frozen")
    dp.set_done("tazovsky", "2026-12-10", "br", "food", True)
    p = dp.queue_payload()
    assert p["run"]["total"] == 1 and [i["part"] for i in p["items"]] == ["nonfood"]


def test_act_label_without_owner_suffix_for_an_act_without_owners(day):
    dp.set_run("gyda", "2026-12-09", "frozen")
    assert dp.queue_payload()["items"][0]["act_label"] == "Гыда 09.12.2026"


def test_run_bar_shows_counts_and_disables_empty_modes(day):
    items = dp.plan()
    sel = sel_of(items, point="antipauta", day="2026-12-10")
    page = dp.page_html(items, dp.build_tree(items), sel, "")
    assert "▶ Зарезка: осталось 1" in page and "<button disabled>▶ Заморозка: осталось 0" in page
    assert "action='/plan/run'" in page and "name='mode' value='fresh'" in page and "name='mode' value='frozen'" in page
    taz = dp.page_html(items, dp.build_tree(items), sel_of(items, point="tazovsky", day="2026-12-10"), "")
    assert "▶ Зарезка: осталось 2" in taz and "▶ Заморозка: осталось 2" in taz and "все владельцы дня" in taz


def test_run_bar_needs_a_point_and_shows_the_pending_run(day):
    items = dp.plan()
    page = dp.page_html(items, dp.build_tree(items), sel_of(items), "")
    assert "action='/plan/run'" not in page and "выберите в дереве убойника и день" in page
    dp.set_run("tazovsky", "2026-12-10", "frozen")
    run = dp.queue_payload()["run"]
    page = dp.page_html(items, dp.build_tree(items), sel_of(items, point="tazovsky", day="2026-12-10"), "", None, False, run)
    assert "Ждёт запуска в Меркурии: <b>Тазовский · 10.12.2026 · заморозка</b> (осталось 2)" in page and "action='/plan/run/clear'" in page


# ---------- живой вес животных ----------

@pytest.fixture
def herd(db):
    """Тазовский 16.12: бригада с 32 головами и частник с 6; Гыда 16.12 без числа голов."""
    db.save_act(make_act(point="tazovsky", date="2026-12-16", fingerprint="h", scopes={
        "br": owner("Бригада № 5", "spk", {"Северный олень (всего)": r(32), "Оленина, овал": r(32, 1500.0)}),
        "pr": owner("Частник", "private", {"Головы": r(6), "Оленина, овал": r(6, 300.0)})}), "h.xlsx")
    db.save_act(make_act(point="gyda", date="2026-12-16", fingerprint="g16", scopes={
        "__total__": owner("Все владельцы", "", {"Оленина, овал": r(4, 200.0)})}), "g16.xlsx")


@pytest.mark.parametrize("text,value", [("3333", 3333.0), ("3 333,5", 3333.5), ("3\u00a0333.5 кг", 3333.5), ("  1500КГ ", 1500.0), ("0,001", 0.001)])
def test_weight_is_parsed_from_human_text(text, value):
    assert dp.parse_weight(text) == (value, None)


@pytest.mark.parametrize("text", ["", "   ", None])
def test_empty_weight_is_not_an_error(text):
    assert dp.parse_weight(text) == (None, None)


@pytest.mark.parametrize("text", ["abc", "0", "-5", "100001", "1e9", "nan", "inf", "12 34 кг тонн"])
def test_bad_weight_is_refused(text):
    v, err = dp.parse_weight(text)
    assert v is None and err


def test_weight_is_shown_without_extra_zeros():
    assert [dp.fmt_weight(v) for v in (3333.0, 3333.5, 0.25, None)] == ["3333", "3333,5", "0,25", ""]


def test_heads_come_from_the_act(herd):
    got = {(a["point"], o["key"]): o["heads"] for a in dp.collect_acts("2026-12-16") for o in a["owners"]}
    assert got == {("gyda", "__total__"): None, ("tazovsky", "br"): 32, ("tazovsky", "pr"): 6}


def test_weights_are_saved_per_owner_and_day(herd):
    res = dp.set_live_weights({("tazovsky", "2026-12-16", "br"): "3 333", ("tazovsky", "2026-12-16", "pr"): "190,5"})
    assert res == {"saved": 2, "cleared": 0, "bad": []}
    assert dp.live_weights() == {("tazovsky", "2026-12-16", "br"): 3333.0, ("tazovsky", "2026-12-16", "pr"): 190.5}
    assert dp.live_weight("tazovsky", "2026-12-16", "br") == 3333.0 and dp.live_weight("tazovsky", "2026-12-17", "br") is None


def test_weight_can_be_changed_and_cleared(herd):
    k = ("tazovsky", "2026-12-16", "br")
    dp.set_live_weights({k: "3000"})
    dp.set_live_weights({k: "3100"})
    assert dp.live_weight(*k) == 3100.0
    assert dp.set_live_weights({k: ""}) == {"saved": 0, "cleared": 1, "bad": []}
    assert dp.live_weight(*k) is None
    assert dp.set_live_weights({k: ""})["cleared"] == 0                 # стирать нечего


def test_bad_weight_keeps_the_old_value(herd):
    k = ("tazovsky", "2026-12-16", "br")
    dp.set_live_weights({k: "3000"})
    res = dp.set_live_weights({k: "много", ("tazovsky", "2026-12-16", "pr"): "190"})
    assert res["saved"] == 1 and res["bad"] == [(k, "не число")]
    assert dp.live_weight(*k) == 3000.0


def test_form_fields_become_weights():
    keys = ["tazovsky|2026-12-16|br", "gyda|2026-12-16|__total__", "nowhere|2026-12-16|x", "tazovsky|вчера|br", "tazovsky|2026-12-16|", "мусор", "tazovsky|2026-12-16|a|b"]
    vals = ["3333", "100", "5", "6", "7", "8", "9"]
    assert dp.parse_weight_form(keys, vals) == {("tazovsky", "2026-12-16", "br"): "3333", ("gyda", "2026-12-16", "__total__"): "100",
                                                ("tazovsky", "2026-12-16", "a|b"): "9"}
    assert dp.parse_weight_form(None, None) == {} and dp.parse_weight_form(["a|b|c"], []) == {}


def test_only_the_fresh_items_carry_weight_and_heads(herd):
    dp.set_live_weights({("tazovsky", "2026-12-16", "br"): "3333"})
    items = dp.plan("2026-12-16")
    br = [it for it in items if it["owner"] == "br"]
    assert [(it["part"], it["heads"], it["live_weight"]) for it in br] == [("fresh", 32, 3333.0)]
    pr = next(it for it in items if it["owner"] == "pr")
    assert (pr["heads"], pr["live_weight"]) == (6, None)


def test_frozen_items_have_no_weight(day):
    dp.set_live_weights({("tazovsky", "2026-12-10", "br"): "1000"})
    froz = [it for it in dp.plan("2026-12-10") if it["part"] in ("food", "nonfood")]
    assert froz and all(it["live_weight"] is None and it["heads"] is None for it in froz)


def test_missing_weights_lists_only_open_fresh_items(herd):
    items = dp.plan("2026-12-16")
    assert [it["owner"] for it in dp.missing_weights(items, "tazovsky", "2026-12-16")] == ["br", "pr"]
    dp.set_live_weights({("tazovsky", "2026-12-16", "br"): "3333"})
    dp.set_done("tazovsky", "2026-12-16", "pr", "fresh", True)
    assert dp.missing_weights(dp.plan("2026-12-16"), "tazovsky", "2026-12-16") == []
    assert [it["owner"] for it in dp.missing_weights(dp.plan("2026-12-16"), "gyda", "2026-12-16")] == ["__total__"]


def test_queue_payload_has_weights(herd):
    dp.set_live_weights({("tazovsky", "2026-12-16", "br"): "3333.5"})
    dp.set_run("tazovsky", "2026-12-16", "fresh")
    got = {i["owner"]: (i["heads"], i["live_weight"]) for i in dp.queue_payload()["items"]}
    assert got == {"br": (32, 3333.5), "pr": (6, None)}


def test_weights_table_on_the_page(herd):
    dp.set_live_weights({("tazovsky", "2026-12-16", "br"): "3333,5"})
    items = dp.plan()
    sel = sel_of(items, point="tazovsky", day="2026-12-16", company="spk")
    page = dp.page_html(items, dp.build_tree(items), sel, "")
    assert "action='/plan/weights'" in page and "Живой вес животных (для парного)" in page
    assert "name='wk' value='tazovsky|2026-12-16|br'" in page and "name='wk' value='tazovsky|2026-12-16|pr'" in page    # оба хозяйства дня сразу
    assert "name='wv' value='3333,5'" in page and "name='wv' value='' size" in page
    assert "<td>32</td>" in page and "<td>6</td>" in page
    assert "Не введён вес: Частник" in page and "Веса сохранены" not in page
    assert "Веса сохранены" in dp.page_html(items, dp.build_tree(items), sel, "", None, False, None, True)


def test_weights_table_is_not_shown_without_a_point_or_fresh_items(herd, day):
    items = dp.plan()
    assert "action='/plan/weights'" not in dp.page_html(items, dp.build_tree(items), sel_of(items), "")


def test_no_missing_weights_note_when_everything_is_entered(herd):
    dp.set_live_weights({("tazovsky", "2026-12-16", "br"): "3333", ("tazovsky", "2026-12-16", "pr"): "190"})
    items = dp.plan()
    page = dp.page_html(items, dp.build_tree(items), sel_of(items, point="tazovsky", day="2026-12-16"), "")
    assert "Не введён вес" not in page


def test_weight_fields_are_escaped(herd):
    items = dp.plan()
    items[0]["label"] = "<b>x</b>"
    page = dp.page_html(items, dp.build_tree(items), sel_of(items, point=items[0]["point"], day=items[0]["day"]), "")
    assert "<b>x</b>" not in page


def test_raw_plan_returns_the_weight_from_the_plan(herd):
    from app import raw_plan
    act = next(a for a in dp.collect_acts("2026-12-16") if a["point"] == "tazovsky")
    data = {"actId": act["id"], "actScope": "br"}
    assert raw_plan.raw_plan(data)["weight"] is None
    dp.set_live_weights({("tazovsky", "2026-12-16", "br"): "3333"})
    res = raw_plan.raw_plan(data)
    assert (res["heads"], res["weight"], res["owner"]) == (32, 3333.0, "Бригада № 5")
    assert raw_plan.raw_plan({"actId": act["id"], "actScope": "pr"})["weight"] is None      # у другого владельца вес свой
