"""Отчёт для научной работы (science_report): финнозные, бруцеллёзные (проварка) туши и утиль за убойный период.
Формулы Excel вычисляются мини-вычислителем из tests/xlsx_eval.py, поэтому проверяются итоговые числа, которые увидит читатель."""
import datetime
import io

import openpyxl
import pytest

from app import dashboard, science_report as sc
from tests.helpers import make_act, owner
from tests.xlsx_eval import Book, find_row

TODAY = datetime.date(2026, 12, 23)


def rows(free=None, finnoz=None, provarka=None, util=None, adults=None, calves=None):
    """(голов, кг) для строк акта: овал, финноз, проварка, утиль, 1 категория (взр) и (телята)."""
    names = (("Оленина, овал", free), ("Оленина, ФИННОЗ", finnoz), ("Оленина, ПРОВАРКА", provarka), ("Оленина, УТИЛЬ", util),
             ("Оленина, 1 категория (взр)", adults), ("Оленина, 1 категория (телята)", calves))
    return {name: {"qty_d": v[0], "w_d": v[1]} for name, v in names if v}


@pytest.fixture
def season(db):
    """Антипаюта: 3 акта за 2 дня (два владельца; один владелец; свободная реализация только по категориям, два акта в один день);
    Гыда: акт без разбивки по владельцам; Тазовский: бригада СПК и частник, плюс блок «Все владельцы» (не должен удваивать цифры);
    акт Тазовского за прошлый сезон."""
    def save(**kw):
        return db.save_act(make_act(**kw), "act.xlsx")
    save(point="antipauta", date="2026-11-20", fingerprint="a1", scopes={
        "a": owner("Иванов", "private", rows(free=(10, 500.0), finnoz=(2, 100.0), provarka=(1, 50.0), util=(1, 20.0))),
        "b": owner("Петров", "private", rows(free=(5, 250.0), finnoz=(1, 40.0)))})
    save(point="antipauta", date="2026-11-21", fingerprint="a2", scopes={
        "a": owner("Иванов", "private", rows(free=(8, 400.0), provarka=(2, 90.0), util=(2, 35.5)))})
    save(point="antipauta", date="2026-11-21", fingerprint="a3", scopes={
        "a": owner("Сидоров", "private", rows(adults=(3, 150.0), calves=(1, 50.0)))})
    save(point="gyda", date="2026-12-02", fingerprint="g1", scopes={
        "__total__": owner("Все владельцы", "", rows(free=(20, 1000.0), finnoz=(3, 120.0), provarka=(1, 45.0)))})
    save(point="tazovsky", date="2026-12-10", fingerprint="t1", scopes={
        "__total__": owner("Все владельцы", "", rows(free=(36, 1800.0), finnoz=(5, 200.0), provarka=(1, 45.5), util=(1, 25.0))),
        "br": owner("Бригада № 5", "spk", rows(free=(30, 1500.0), finnoz=(5, 200.0), util=(1, 25.0))),
        "pr": owner("Частник", "private", rows(free=(6, 300.0), provarka=(1, 45.5)))})
    save(point="tazovsky", date="2025-03-01", fingerprint="t0", scopes={"x": owner("Старый сезон", "private", rows(free=(9, 900.0), finnoz=(9, 90.0)))})


def model_of(**kw):
    return sc.build_model(sc.collect_acts(**kw))


def book_of(model, period="Период: тест"):
    wb = openpyxl.load_workbook(io.BytesIO(sc.build_xlsx_bytes(model, TODAY, period)))
    return wb, Book(wb)


def vals(book, sheet, row, cols):
    return [book.value(sheet, row, c) for c in cols]


def n(stats, key):
    return stats["n"][key]["h"], stats["n"][key]["kg"]


# ---------- основа ----------

def test_category_names_match_dashboard():
    assert (sc.FINNOZ, sc.PROVARKA) == ("Оленина, ФИННОЗ", "Оленина, ПРОВАРКА")
    assert sc.UTIL == dashboard.UTIL == "Оленина, УТИЛЬ"


@pytest.mark.parametrize("raw,ok", [("2026-12-10", "2026-12-10"), ("10.12.2026", None), ("2026-13-45", None), ("", None), (None, None),
                                    ("2026-1-1", None), ("'; drop table", None)])
def test_clean_date(raw, ok):
    assert sc.clean_date(raw) == ok


def test_share_of_zero_total_is_none():
    assert sc.share(1, 4) == 0.25
    assert sc.share(0, 4) == 0
    assert sc.share(3, 0) is None


def test_act_numbers_free_falls_back_to_categories_and_ignores_junk():
    got = sc.act_numbers(rows(adults=(3, 150.0), calves=(1, 50.0), finnoz=(2, 100.4)))
    assert got["free"] == {"h": 4, "kg": 200.0}
    assert got["finnoz"] == {"h": 2, "kg": 100.4}
    assert got["provarka"] == {"h": 0, "kg": 0.0} and got["util"] == {"h": 0, "kg": 0.0}
    junk = {"Оленина, ФИННОЗ": {"qty_d": "много", "w_d": None}}
    assert sc.act_numbers(junk)["finnoz"] == {"h": 0, "kg": 0.0}


# ---------- сбор и модель ----------

def test_collect_sums_owners_and_does_not_double_count_total_block(season):
    acts = {(a["point"], a["date"], a["filename"]): a for a in sc.collect_acts()}
    taz = next(a for a in acts.values() if a["point"] == "tazovsky" and a["date"] == "2026-12-10")
    assert taz["n"]["free"] == {"h": 36, "kg": 1800.0}               # бригада 30 + частник 6, блок «Все владельцы» не прибавлен
    assert taz["n"]["finnoz"] == {"h": 5, "kg": 200.0}
    gyda = next(a for a in acts.values() if a["point"] == "gyda")
    assert gyda["n"]["free"] == {"h": 20, "kg": 1000.0}               # акт без разбивки: берётся блок «Все владельцы»


def test_collect_period_filters(season):
    assert len(sc.collect_acts()) == 6
    assert {a["date"] for a in sc.collect_acts(since="2026-11-01")} == {"2026-11-20", "2026-11-21", "2026-12-02", "2026-12-10"}
    assert {a["date"] for a in sc.collect_acts(until="2026-11-20")} == {"2025-03-01", "2026-11-20"}
    assert [a["date"] for a in sc.collect_acts(since="2026-12-02", until="2026-12-02")] == ["2026-12-02"]


def test_model_totals_per_point_and_overall(season):
    m = model_of(since="2026-11-01")
    assert list(m["points"]) == ["antipauta", "gyda", "tazovsky"]
    ant, gy, taz, ov = m["points"]["antipauta"], m["points"]["gyda"], m["points"]["tazovsky"], m["overall"]
    assert (n(ant, "free"), n(ant, "finnoz"), n(ant, "provarka"), n(ant, "util")) == ((27, 1350.0), (3, 140.0), (3, 140.0), (3, 55.5))
    assert (ant["total_h"], ant["total_kg"]) == (36, 1685.5)
    assert (n(gy, "free"), n(gy, "finnoz"), n(gy, "provarka"), n(gy, "util")) == ((20, 1000.0), (3, 120.0), (1, 45.0), (0, 0.0))
    assert (n(taz, "free"), n(taz, "finnoz"), n(taz, "provarka"), n(taz, "util")) == ((36, 1800.0), (5, 200.0), (1, 45.5), (1, 25.0))
    assert (n(ov, "free"), n(ov, "finnoz"), n(ov, "provarka"), n(ov, "util")) == ((83, 4150.0), (11, 460.0), (5, 230.5), (4, 80.5))
    assert (ov["total_h"], ov["total_kg"]) == (103, 4921.0)
    for k in sc.KEYS:                                                  # общий итог = сумма по убойникам
        assert ov["n"][k]["h"] == sum(p["n"][k]["h"] for p in m["points"].values())
        assert ov["n"][k]["kg"] == round(sum(p["n"][k]["kg"] for p in m["points"].values()), 2)


def test_model_counts_acts_days_and_period(season):
    m = model_of(since="2026-11-01")
    assert [(p, s["acts"], s["days"], s["first"], s["last"]) for p, s in m["points"].items()] == [
        ("antipauta", 3, 2, "2026-11-20", "2026-11-21"), ("gyda", 1, 1, "2026-12-02", "2026-12-02"), ("tazovsky", 1, 1, "2026-12-10", "2026-12-10")]
    ov = m["overall"]
    assert (ov["acts"], ov["days"], ov["first"], ov["last"]) == (5, 4, "2026-11-20", "2026-12-10")


def test_whole_period_includes_previous_season(season):
    ov = model_of()["overall"]
    assert ov["acts"] == 6 and ov["first"] == "2025-03-01"
    assert ov["n"]["finnoz"]["h"] == 11 + 9


def test_by_date_merges_acts_of_one_day(season):
    days = model_of(since="2026-11-01")["by_date"]["antipauta"]
    assert [(d["date"], d["acts"]) for d in days] == [("2026-11-20", 1), ("2026-11-21", 2)]
    assert days[1]["n"]["free"] == {"h": 12, "kg": 600.0}              # 8 + 4 (категории взр + телята)
    assert days[1]["n"]["util"] == {"h": 2, "kg": 35.5}


def test_empty_model():
    m = sc.build_model([])
    assert m["points"] == {} and m["acts"] == [] and m["overall"]["acts"] == 0 and m["overall"]["first"] is None
    assert m["overall"]["total_h"] == 0


# ---------- Excel ----------

def test_sheets_in_order_and_only_points_with_acts(season):
    wb, _ = book_of(model_of(since="2026-11-01"))
    assert wb.sheetnames == ["Общий итог", "По убойникам", "Антипаюта", "Гыда", "Тазовский", "Данные по актам"]
    wb2, _ = book_of(model_of(since="2026-12-10"))
    assert wb2.sheetnames == ["Общий итог", "По убойникам", "Тазовский", "Данные по актам"]


def test_overall_sheet_numbers_and_shares(season):
    wb, b = book_of(model_of(since="2026-11-01"))
    S = "Общий итог"
    assert [wb[S].cell(r, 1).value for r in range(6, 11)] == ["Свободная реализация (овал)", "Финнозные туши", "Бруцеллёзные туши (проварка)", "Утиль", "Всего"]
    assert [b.value(S, r, 2) for r in range(6, 11)] == [83, 11, 5, 4, 103]
    assert [b.value(S, r, 4) for r in range(6, 11)] == [4150, 460, 230.5, 80.5, 4921]
    assert b.value(S, 7, 3) == pytest.approx(11 / 103)
    assert b.value(S, 8, 3) == pytest.approx(5 / 103)
    assert b.value(S, 9, 3) == pytest.approx(4 / 103)
    assert b.value(S, 7, 5) == pytest.approx(460 / 4921)
    assert "Актов: 5 · дней убоя: 4 · первый акт: 20.11.2026 · последний акт: 10.12.2026" == wb[S]["A3"].value


def test_points_sheet_each_row_and_total(season):
    wb, b = book_of(model_of(since="2026-11-01"))
    S = "По убойникам"
    ant, gy, taz = (find_row(wb, S, 1, t) for t in ("Антипаюта", "Гыда", "Тазовский"))
    allr = find_row(wb, S, 1, "Все убойники")
    heads = (6, 7, 8, 9, 10)
    assert vals(b, S, ant, (2, 3)) == [3, 2]
    assert vals(b, S, ant, heads) == [27, 3, 3, 3, 36]
    assert vals(b, S, gy, heads) == [20, 3, 1, 0, 24]
    assert vals(b, S, taz, heads) == [36, 5, 1, 1, 43]
    assert vals(b, S, allr, heads) == [83, 11, 5, 4, 103]
    assert vals(b, S, allr, (14, 15, 16, 17, 18)) == [4150, 460, 230.5, 80.5, 4921]
    assert vals(b, S, allr, (2, 3)) == [5, 4]                          # актов - сумма по убойникам; дней убоя - число разных дат (см. тест ниже)
    assert b.value(S, taz, 11) == pytest.approx(5 / 43) and b.value(S, taz, 12) == pytest.approx(1 / 43) and b.value(S, taz, 13) == pytest.approx(1 / 43)
    assert b.value(S, ant, 20) == pytest.approx(140 / 1685.5)
    assert wb[S].cell(ant, 4).value == "20.11.2026" and wb[S].cell(ant, 5).value == "21.11.2026"
    assert b.value(S, gy, 13) == 0                                     # на Гыде утиля нет: доля 0, а не пусто


def test_total_days_is_distinct_dates_not_sum_of_points(db):
    for point, fp in (("antipauta", "x1"), ("gyda", "x2")):
        db.save_act(make_act(point=point, date="2026-12-01", fingerprint=fp, scopes={"a": owner("И", "private", rows(free=(1, 50.0)))}), "a.xlsx")
    wb, b = book_of(model_of())
    allr = find_row(wb, "По убойникам", 1, "Все убойники")
    assert b.value("По убойникам", allr, 3) == 1                      # оба убойника работали в один день


def test_data_sheet_one_row_per_act_and_matches_summary(season):
    wb, b = book_of(model_of(since="2026-11-01"))
    ws = wb["Данные по актам"]
    assert [c.value for c in ws[1]][:3] == ["Убойник", "Дата", "Файл акта"]
    data = [r for r in range(2, ws.max_row + 1)]
    assert len(data) == 5
    assert [ws.cell(r, 1).value for r in data] == ["Антипаюта", "Антипаюта", "Антипаюта", "Гыда", "Тазовский"]
    assert ws.cell(2, 2).value == datetime.datetime(2026, 11, 20) and ws.cell(2, 2).number_format == "DD.MM.YYYY"
    assert vals(b, "Данные по актам", 2, range(4, 14)) == [15, 750, 3, 140, 1, 50, 1, 20, 20, 960]
    assert sum(b.value("Данные по актам", r, 12) for r in data) == 103                  # всего голов
    assert sum(b.value("Данные по актам", r, 13) for r in data) == 4921                 # всего кг


def test_point_sheet_by_date_with_totals_and_shares(season):
    wb, b = book_of(model_of(since="2026-11-01"))
    S = "Антипаюта"
    assert wb[S].cell(5, 1).value == datetime.datetime(2026, 11, 20) and wb[S].cell(6, 1).value == datetime.datetime(2026, 11, 21)
    assert vals(b, S, 5, range(2, 13)) == [1, 15, 3, 1, 1, 20, 750, 140, 50, 20, 960]
    assert vals(b, S, 6, range(2, 13)) == [2, 12, 0, 2, 2, 16, 600, 0, 90, 35.5, 725.5]
    tot = find_row(wb, S, 1, "Итого")
    assert vals(b, S, tot, range(2, 13)) == [3, 27, 3, 3, 3, 36, 1350, 140, 140, 55.5, 1685.5]
    share_row = tot + 1
    assert wb[S].cell(share_row, 1).value == "Доля от всех, %"
    assert b.value(S, share_row, 4) == pytest.approx(3 / 36) and b.value(S, share_row, 5) == pytest.approx(3 / 36)
    assert b.value(S, share_row, 10) == pytest.approx(140 / 1685.5)


def test_summary_sheets_agree_with_each_other_and_with_data(season):
    wb, b = book_of(model_of(since="2026-11-01"))
    allr = find_row(wb, "По убойникам", 1, "Все убойники")
    heads = vals(b, "По убойникам", allr, (6, 7, 8, 9))
    assert heads == [b.value("Общий итог", r, 2) for r in (6, 7, 8, 9)]
    per_point = {}
    for name in ("Антипаюта", "Гыда", "Тазовский"):
        t = find_row(wb, name, 1, "Итого")
        per_point[name] = vals(b, name, t, (3, 4, 5, 6))
    assert [sum(x) for x in zip(*per_point.values())] == heads


def test_empty_report_builds_with_blank_shares():
    wb, b = book_of(sc.build_model([]))
    assert wb.sheetnames == ["Общий итог", "По убойникам", "Данные по актам"]
    assert [b.value("Общий итог", r, 2) for r in range(6, 11)] == [0, 0, 0, 0, 0]
    assert all(wb["Общий итог"].cell(r, 3).value is None for r in range(6, 10))
    allr = find_row(wb, "По убойникам", 1, "Все убойники")
    assert b.value("По убойникам", allr, 2) == 0


def test_period_text():
    assert sc.period_text(None, None) == "Период: весь убойный период (все загруженные акты)"
    assert sc.period_text("2026-11-01", "2026-12-31") == "Период: с 01.11.2026 по 31.12.2026"
    assert sc.period_text(None, "2026-12-31") == "Период: по 31.12.2026"
    assert sc.period_text("2026-11-01", None) == "Период: с 01.11.2026"


# ---------- предпросмотр ----------

def test_preview_overall_and_points_views(season):
    m = model_of(since="2026-11-01")
    overall = sc.preview_html(m, "all")
    assert "Общий итог по всем убойникам" in overall and "Антипаюта" not in overall
    assert "Финнозные туши</td><td>11</td><td>10.68 %</td><td>460.00</td><td>9.35 %</td>" in overall
    points = sc.preview_html(m, "points")
    assert all(f"<h3>{name}</h3>" in points for name in ("Антипаюта", "Гыда", "Тазовский")) and "Общий итог" not in points
    assert "Актов: 3 · дней убоя: 2 · с 20.11.2026 по 21.11.2026" in points
    assert sc.preview_html(sc.build_model([]), "all") == ""


def test_page_html_tabs_form_and_download_link(season):
    page = sc.page_html(model_of(since="2026-11-01"), "2026-11-01", "", "points", "<style></style>")
    assert "<b>По каждому убойнику отдельно</b>" in page and "view=all'>Общий по всем убойникам</a>" in page
    assert "/nauka.xlsx?since=2026-11-01&until=" in page
    assert "value='2026-11-01'" in page
    none = sc.page_html(sc.build_model([]), "", "", "bad-view")
    assert "За выбранный период актов нет" in none and "<b>Общий по всем убойникам</b>" in none     # неизвестный режим = общий
