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
    assert keys(items) == [("tazovsky", "br", "fresh"), ("tazovsky", "br", "food"), ("tazovsky", "br", "nonfood"),
                           ("tazovsky", "pr", "fresh"), ("antipauta", "iv", "fresh")]
    assert [it["n"] for it in items] == [1, 2, 3, 4, 5]
    assert [it["part_title"] for it in items[:3]] == ["Парное", "Заморозка пищевая", "Заморозка непищевая"]    # порядок: парное, пищевая, непищевая
    assert [it["next"] for it in items] == [True, False, False, False, False]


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
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    dp.set_done("tazovsky", "2026-12-10", "br", "food", True)
    items = dp.plan("2026-12-10")
    assert [it["next"] for it in items] == [False, False, True, False, False]
    for part in ("nonfood",):
        dp.set_done("tazovsky", "2026-12-10", "br", part, True)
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


def test_page_shows_queue_progress_and_actions(day):
    dp.set_done("tazovsky", "2026-12-10", "br", "fresh", True)
    items = dp.plan()
    page = dp.page_html(items, dp.days_summary(items), "2026-12-10", "<style></style>")
    assert "План дня 10.12.2026" in page and "Готово <b>1</b> из <b>5</b>, осталось <b>4</b>" in page
    assert page.count("▶ следующая") == 1 and "✔ готово" in page
    assert "Заморозка пищевая" in page and "Заморозка непищевая" in page and "позиций: 2 · 509.00 кг" in page
    assert "action='/plan/mark'" in page and "name='done' value='0'" in page and "name='done' value='1'" in page
    assert "<a href='/plan?day=2026-12-09'>09.12.2026</a> (0/2, осталось 2)" in page


def test_page_escapes_names_and_handles_no_acts(db):
    db.save_act(make_act(point="tazovsky", date="2026-12-10", scopes={"<x>": owner("<b>Ива'нов</b>", "private", {"Оленина, овал": r(1, 50.0)})}), "a.xlsx")
    items = dp.plan()
    page = dp.page_html(items, dp.days_summary(items), "2026-12-10")
    assert "&lt;b&gt;Ива&#x27;нов&lt;/b&gt;" in page and "<b>Ива'нов</b>" not in page and "value='&lt;x&gt;'" in page
    assert "Загруженных актов нет" in dp.page_html([], [], None)
