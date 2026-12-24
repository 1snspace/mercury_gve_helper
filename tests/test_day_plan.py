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
    assert "Бригада № 5" in page and "Частник" not in page and "Иванов" not in page            # частник и Антипаюта не в выбранной ветке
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
