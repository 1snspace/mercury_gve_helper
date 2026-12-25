"""Запуск очереди: только то, что выбрано в дереве /plan (убойник, день, хозяйство); один акт выполняется целиком."""
import pytest

from app import day_plan as dp, plan
from tests.helpers import make_act, owner


def r(qd=None, wd=None, qf=None, wf=None):
    return {k: v for k, v in (("qty_d", qd), ("w_d", wd), ("qty_f", qf), ("w_f", wf)) if v is not None}


@pytest.fixture
def taz(db):
    """Тазовский 16.12: одна бригада СПК (заморозка пищевая и непищевая) и частник ООО (то же самое): всего 4 транзакции заморозки."""
    frozen = {"Оленина, овал": r(10, 500.0, 10, 490.0), "Печень": r(10, 20.0, 10, 19.0), "Шкуры, овал «»": r(10, 60.0, 10, 58.0)}
    db.save_act(make_act(point="tazovsky", date="2026-12-16", fingerprint="t", scopes={
        "br": owner("Бригада № 5", "spk", frozen), "pr": owner("Частник", "private", frozen)}), "t.xlsx")


def keys(items):
    return [(it["company_code"], it["owner"], it["part"]) for it in items]


def test_whole_day_without_a_company_is_as_before(taz):
    assert len(dp.run_items("tazovsky", "2026-12-16", "frozen")) == 4
    assert dp.mode_counts(dp.plan(), "tazovsky", "2026-12-16")["frozen"] == 4


def test_selected_company_gives_only_its_transactions(taz):
    spk = dp.run_items("tazovsky", "2026-12-16", "frozen", None, "spk")
    assert keys(spk) == [("spk", "br", "food"), ("spk", "br", "nonfood")]            # одна бригада: две транзакции, а не четыре
    assert keys(dp.run_items("tazovsky", "2026-12-16", "frozen", None, "ooo")) == [("ooo", "pr", "food"), ("ooo", "pr", "nonfood")]
    assert dp.mode_counts(dp.plan(), "tazovsky", "2026-12-16", "spk") == {"fresh": 1, "frozen": 2}


def test_set_run_remembers_the_company_and_the_extension_gets_only_it(taz):
    assert dp.set_run("tazovsky", "2026-12-16", "frozen", "spk") is True
    run = dp.get_run()
    assert run["company"] == "spk" and run["company_title"] == "СПК «Тазовский»" and run["scope_name"] == "Тазовский · СПК «Тазовский»"
    p = dp.queue_payload()
    assert p["run"]["total"] == 2 and {i["company"] for i in p["items"]} == {"СПК «Тазовский»"} and [i["part"] for i in p["items"]] == ["food", "nonfood"]


def test_run_without_company_keeps_the_whole_point_and_day(taz):
    assert dp.set_run("tazovsky", "2026-12-16", "frozen") is True
    run = dp.get_run()
    assert run["company"] == "" and run["scope_name"] == "Тазовский" and dp.queue_payload()["run"]["total"] == 4


def test_unknown_company_means_all_companies_and_nothing_to_run_is_refused(taz):
    assert dp.set_run("tazovsky", "2026-12-16", "frozen", "кто-то") is True and dp.get_run()["company"] == ""
    dp.clear_run()
    dp.set_done("tazovsky", "2026-12-16", "br", "fresh", True)
    assert dp.set_run("tazovsky", "2026-12-16", "fresh", "spk") is False             # парное бригады уже оформлено: запускать нечего
    assert dp.get_run() is None
    assert dp.set_run("tazovsky", "2026-12-16", "fresh", "ooo") is True


def test_done_transactions_of_the_company_are_skipped(taz):
    dp.set_done("tazovsky", "2026-12-16", "br", "food", True)
    assert keys(dp.run_items("tazovsky", "2026-12-16", "frozen", None, "spk")) == [("spk", "br", "nonfood")]


def test_old_table_without_the_company_column_is_upgraded(taz):
    with dp._rconn() as c:
        c.execute("DROP TABLE plan_run")
        c.execute("CREATE TABLE plan_run(id INTEGER PRIMARY KEY CHECK (id = 1), point TEXT NOT NULL, day TEXT NOT NULL, mode TEXT NOT NULL, created_at TEXT)")
        c.execute("INSERT INTO plan_run VALUES(1, 'tazovsky', '2026-12-16', 'frozen', '16.12.2026 10:00')")
    run = dp.get_run()
    assert run["company"] == "" and dp.queue_payload()["run"]["total"] == 4
    assert dp.set_run("tazovsky", "2026-12-16", "frozen", "spk") is True and dp.get_run()["company"] == "spk"


def test_the_page_shows_the_scope_and_the_counts_of_the_selected_company(taz):
    items = dp.plan()
    sel = dp.resolve_selection(items, "tazovsky", "2026-12-16", "spk")
    page = dp.page_html(items, dp.build_tree(items), sel, "", dp.template_names(), False, None, False)
    assert "▶ Заморозка: осталось 2" in page and "только СПК «Тазовский»" in page and "name='vc' value='spk'" in page
    whole = dp.page_html(items, dp.build_tree(items), dp.resolve_selection(items, "tazovsky", "2026-12-16", ""), "", dp.template_names(), False, None, False)
    assert "▶ Заморозка: осталось 4" in whole and "все владельцы дня" in whole


def test_the_button_of_the_selected_company_starts_only_that_company(taz):
    resp = plan.plan_run(point="tazovsky", day="2026-12-16", mode="frozen", vp="tazovsky", vc="spk")
    assert resp.status_code == 303 and resp.headers["location"] == "/plan?point=tazovsky&day=2026-12-16&company=spk"
    assert dp.get_run()["company"] == "spk" and dp.queue_payload()["run"]["total"] == 2
    page = plan.plan_page(point="tazovsky", day="2026-12-16", company="spk")
    assert "Ждёт запуска в Меркурии" in page and "Тазовский · СПК «Тазовский»" in page and "осталось 2" in page
