"""Отчёт для сверки с бухгалтером (recon_report): числа, которые попадают в Excel и на предпросмотр.
Формулы Excel вычисляются мини-вычислителем из tests/xlsx_eval.py, поэтому проверяются итоговые числа, а не текст формул."""
import datetime

import openpyxl
import pytest

from app import recon_report as rr, statuses
from tests.helpers import make_act, owner
from tests.xlsx_eval import Book, find_row

REPORT_DATE = datetime.date(2026, 12, 23)


def rows(free=None, finnoz=None, provarka=None, util=None):
    """(голов, кг) для строк акта: свободная реализация, финноз, проварка, утиль."""
    out = {}
    for name, v in (("Оленина, овал", free), ("Оленина, ФИННОЗ", finnoz), ("Оленина, ПРОВАРКА", provarka), ("Оленина, УТИЛЬ", util)):
        if v:
            out[name] = {"qty_d": v[0], "w_d": v[1]}
    return out


@pytest.fixture
def season(db):
    """Три убойника, шесть владельцев и акт прошлого года.
    Тазовский 10.12: бригада № 5 (СПК) и Иванов; Антипаюта 10.12: два акта (Мохако, Петров и отдельно Сидоров);
    Гыда 11.12: акт без разбивки по владельцам; Тазовский 2025-06-01: другой год."""
    def save(**kw):
        return db.save_act(make_act(**kw), "act.xlsx")
    a = save(point="tazovsky", date="2026-12-10", fingerprint="a", scopes={
        "__total__": owner("Все владельцы", rows=rows(free=(13, 650.0), finnoz=(2, 100.0), util=(1, 20.0))),
        "br5": owner("Бригада № 5, 10.12.2026", "spk", rows(free=(10, 500.0), finnoz=(2, 100.0), util=(1, 20.0))),
        "iv": owner("Иванов Иван", "private", rows(free=(3, 150.0)))})
    b = save(point="antipauta", date="2026-12-10", fingerprint="b", scopes={
        "mh": owner("Мохако", "private", rows(free=(5, 250.0), provarka=(1, 50.0))),
        "pe": owner("Петров П.", "private", rows(free=(2, 100.0)))})
    b2 = save(point="antipauta", date="2026-12-10", fingerprint="b2", scopes={"si": owner("Сидоров С.", "private", rows(free=(1, 50.0)))})
    c = save(point="gyda", date="2026-12-11", fingerprint="c", scopes={"__total__": owner("Все владельцы", "", rows(free=(4, 200.0)))})
    d = save(point="tazovsky", date="2025-06-01", fingerprint="d", scopes={"x": owner("Прошлогодний", "private", rows(free=(9, 900.0)))})
    statuses.mark("tazovsky", "2026-12-10", "br5", slaughtered=True)
    statuses.mark("antipauta", "2026-12-10", "mh", slaughtered=True)
    statuses.mark("antipauta", "2026-12-10", "pe", slaughtered=True)
    return {"a": a, "b": b, "b2": b2, "c": c, "d": d}


def acts_of(year=2026, **kw):
    return rr.collect_acts(year, **kw)


def wb_of(model, **kw):
    wb = openpyxl.load_workbook(__import__("io").BytesIO(rr.build_xlsx_bytes(model, REPORT_DATE, **kw)))
    return wb, Book(wb)


def row_values(book, sheet, row, cols):
    return [book.value(sheet, row, c) for c in cols]


# ---------- мелкие функции ----------

def test_fdate():
    assert rr.fdate("2026-12-10") == "10.12.2026"
    assert rr.fdate("2026-12-10", weekday=True) == "10.12.2026, чт"
    assert rr.fdate("2026-12-14", weekday=True).endswith("пн")


def test_company_only_spk_of_tazovsky_is_spk():
    assert rr._company("tazovsky", "spk") == rr.COMPANY_SPK
    assert rr._company("tazovsky", "private") == rr.COMPANY_OOO
    assert rr._company("antipauta", "spk") == rr.COMPANY_OOO


@pytest.mark.parametrize("point,otype,name,total,kind", [
    ("tazovsky", "spk", "Бригада № 5", False, "brigade"),
    ("antipauta", "spk", "Бригада № 1", False, "private"),
    ("antipauta", "private", "Мохако", False, "spok"),
    ("antipauta", "private", "СПОК Мохако", False, "spok"),
    ("gyda", "private", "КФХ Иванов", False, "spok"),
    ("gyda", "private", "Спокойный Иван", False, "private"),
    ("gyda", "private", "Иванов Иван", False, "private"),
    ("gyda", "", "Все владельцы", True, "total"),
])
def test_kind(point, otype, name, total, kind):
    assert rr._kind(point, otype, name, total) == kind


def test_act_in_apk_and_notes():
    r = lambda *flags: {"rows": [{"slaughtered": f, "is_total": False} for f in flags]}
    assert rr.act_in_apk(r(True, True)) == "да"
    assert rr.act_in_apk(r(True, False)) == "частично"
    assert rr.act_in_apk(r(False)) == "нет"
    assert rr.act_in_apk(r()) == "нет"
    assert rr.act_notes("gyda", {"rows": [{"is_total": True}]}, 2) == "актов на эту дату: 2; нет разбивки по владельцам"
    assert rr.act_notes("gyda", {"rows": [{"is_total": False}]}, 1) == ""


# ---------- сбор данных из базы ----------

def test_collect_numbers_names_and_marks(season):
    acts = {(a["point"], a["date"], a["id"]): a for a in acts_of()}
    taz = next(a for a in acts.values() if a["point"] == "tazovsky")
    names = [o["name"] for o in taz["owners"]]
    assert "Все владельцы (акт без разбивки)" not in names              # итог не дублирует настоящих владельцев
    br = next(o for o in taz["owners"] if o["name"] == "Бригада № 5")   # дата в хвосте названия убрана
    assert (br["fh"], br["fk"], br["ph"], br["pk"], br["uh"], br["uk"]) == (10, 500.0, 2, 100.0, 1, 20.0)
    assert br["slaughtered"] is True and br["owner_type"] == "spk"
    iv = next(o for o in taz["owners"] if o["name"] == "Иванов Иван")
    assert iv["slaughtered"] is False and (iv["fh"], iv["fk"]) == (3, 150.0)


def test_collect_act_without_split_is_one_total_row(season):
    gyda = next(a for a in acts_of() if a["point"] == "gyda")
    assert [(o["name"], o["is_total"], o["fh"], o["fk"]) for o in gyda["owners"]] == [("Все владельцы (акт без разбивки)", True, 4, 200.0)]


def test_collect_filters_by_year_and_period(season):
    assert len(rr.collect_acts()) == 5
    assert len(acts_of(2026)) == 4 and len(acts_of(2025)) == 1
    assert {a["date"] for a in acts_of(None, since="2026-12-11")} == {"2026-12-11"}
    assert {a["date"] for a in acts_of(None, until="2026-12-10")} == {"2026-12-10", "2025-06-01"}


# ---------- модель отчёта ----------

def test_model_orders_dates_and_points_like_the_accountant_table(season):
    model = rr.build_model(acts_of())
    assert [d for d, _ in model["dates"]] == ["2026-12-10", "2026-12-11"]
    assert list(model["dates"][0][1]) == ["antipauta", "tazovsky"]                # порядок убойников: Антипаюта, Гыда, Тазовский
    assert set(model["acts_by_point"]) == {"antipauta", "gyda", "tazovsky"}
    antipauta_rows = model["dates"][0][1]["antipauta"]
    assert len(antipauta_rows) == 3 and {r["act_id"] for r in antipauta_rows} == {season["b"], season["b2"]}


def test_model_of_nothing_is_empty():
    assert rr.build_model([]) == {"dates": [], "acts_by_point": {}}


# ---------- Excel: итоговые числа ----------

def test_workbook_sheets_and_grand_totals(season):
    wb, book = wb_of(rr.build_model(acts_of()), period="2026")
    assert wb.sheetnames == ["По датам", "Итоги", "Акты по убойникам"]
    r = find_row(wb, "По датам", 4, "ВСЕГО")
    # свободная реализация (голов, кг), переработка (голов, кг), итого (голов, кг), утиль (голов, кг)
    assert row_values(book, "По датам", r, range(6, 14)) == [25, 1250, 3, 150, 28, 1400, 1, 20]


def test_workbook_daily_and_point_totals(season):
    wb, book = wb_of(rr.build_model(acts_of()))
    day = find_row(wb, "По датам", 4, "ИТОГО за 10.12.2026")
    assert row_values(book, "По датам", day, (6, 7, 8, 9)) == [21, 1050, 3, 150]                     # Антипаюта 8/400 + Тазовский 13/650 ...
    taz = find_row(wb, "По датам", 4, "Итого Тазовский за 10.12.2026")
    assert row_values(book, "По датам", taz, (6, 7, 8, 9, 12, 13)) == [13, 650, 2, 100, 1, 20]
    ant = find_row(wb, "По датам", 4, "Итого Антипаюта за 10.12.2026")
    assert row_values(book, "По датам", ant, (6, 7, 8, 9)) == [8, 400, 1, 50]
    gy = find_row(wb, "По датам", 4, "ИТОГО за 11.12.2026")
    assert row_values(book, "По датам", gy, (6, 7)) == [4, 200]


def test_non_slaughtered_rows_are_highlighted_and_marked_no(season):
    wb, _ = wb_of(rr.build_model(acts_of()))
    ws = wb["По датам"]
    r = find_row(wb, "По датам", 4, "Иванов Иван")
    assert ws.cell(r, 14).value == "нет" and ws.cell(r, 1).fill.fgColor.rgb.endswith("FFF2CC")
    r2 = find_row(wb, "По датам", 4, "Бригада № 5")
    assert ws.cell(r2, 14).value == "да" and ws.cell(r2, 1).fill.fgColor.rgb in ("00000000", "0")


def test_totals_sheet_companies_and_apk_part(season):
    wb, book = wb_of(rr.build_model(acts_of()))
    S = "Итоги"
    ooo = find_row(wb, S, 1, "ИТОГО ООО")
    spk = find_row(wb, S, 1, "ИТОГО СПК")
    all_ = find_row(wb, S, 1, "ВСЕГО ООО + СПК")
    cols = (5, 6, 7, 8, 9, 10, 11, 12, 13, 14)     # своб. голов/кг, перераб. голов/кг, итого голов/кг, утиль голов/кг, АПК голов/кг
    assert row_values(book, S, ooo, cols) == [15, 750, 1, 50, 16, 800, 0, 0, 8, 400]       # в АПК только «забиты»: Мохако 6/300 и Петров 2/100
    assert row_values(book, S, spk, cols) == [10, 500, 2, 100, 12, 600, 1, 20, 12, 600]
    assert row_values(book, S, all_, cols) == [25, 1250, 3, 150, 28, 1400, 1, 20, 20, 1000]


def test_each_act_is_counted_once_in_the_grand_total(season):
    wb, book = wb_of(rr.build_model(acts_of()))
    S = "Итоги"
    counts = {t: book.value(S, find_row(wb, S, 1, t), 3) for t in ("ИТОГО ООО", "ИТОГО СПК", "ВСЕГО ООО + СПК")}
    # ООО: Тазовский (частник Иванов), Антипаюта ×2, Гыда = 4 акта; СПК: Тазовский = 1; всего 4, потому что Тазовский учтён и там, и там
    assert counts == {"ИТОГО ООО": 4, "ИТОГО СПК": 1, "ВСЕГО ООО + СПК": 4}


def test_sheet_totals_match_each_other(season):
    wb, book = wb_of(rr.build_model(acts_of()))
    by_dates = find_row(wb, "По датам", 4, "ВСЕГО")
    total = find_row(wb, "Итоги", 1, "ВСЕГО ООО + СПК")
    left = row_values(book, "По датам", by_dates, range(6, 14))
    right = row_values(book, "Итоги", total, range(5, 13))
    assert left == right


# ---------- Excel: итоги с начала года ----------

BASELINE = {"tazovsky": {"private": [100, 5000, 10, 500, 0, 0], "spok": [20, 1000, 0, 0, 0, 0]},
            "antipauta": {"private": [50, 2500, 0, 0, 0, 0]}}
BASELINE_SPK = {"private": [30, 1500, 5, 250, 0, 0]}


def test_year_totals_add_january_to_period(season):
    wb, book = wb_of(rr.build_model(acts_of()), baseline=BASELINE, baseline_spk=BASELINE_SPK)
    S = "Итоги"
    cols = (5, 6, 7, 8, 9, 10)
    ooo = find_row(wb, S, 1, "ООО ЗА ГОД")
    spk = find_row(wb, S, 1, "СПК ЗА ГОД")
    both = find_row(wb, S, 1, "ВСЕГО ЗА ГОД ООО + СПК")
    # ООО: январь 100+20+50 голов и 5000+1000+2500 кг; перераб. 10 голов, 500 кг; плюс период ООО: 15/750 и 1/50
    assert row_values(book, S, ooo, cols) == [185, 9250, 11, 550, 196, 9800]
    # СПК: январь 30/1500 и 5/250 + период 10/500 и 2/100
    assert row_values(book, S, spk, cols) == [40, 2000, 7, 350, 47, 2350]
    assert row_values(book, S, both, cols) == [225, 11250, 18, 900, 243, 12150]


def test_year_block_is_absent_without_baseline(season):
    wb, _ = wb_of(rr.build_model(acts_of()))
    texts = [c.value for row in wb["Итоги"].iter_rows() for c in row if isinstance(c.value, str)]
    assert any("Итоги с начала года не показаны" in t for t in texts)
    assert not any(t.startswith("ООО ЗА ГОД") for t in texts)


# ---------- лист «Акты по убойникам» и предпросмотр ----------

def test_acts_sheet_counts_and_notes(season):
    wb, _ = wb_of(rr.build_model(acts_of()))
    ws = wb["Акты по убойникам"]
    head = find_row(wb, "Акты по убойникам", 1, "Антипаюта: актов 2")
    assert ws.cell(head, 1).value == "Антипаюта: актов 2, дней с убоем 1"
    notes = [ws.cell(head + 2 + i, 9).value for i in range(2)]
    assert notes == ["актов на эту дату: 2", "актов на эту дату: 2"]
    gyda = find_row(wb, "Акты по убойникам", 1, "Гыда: актов 1")
    assert ws.cell(gyda + 2, 9).value == "нет разбивки по владельцам"


def test_preview_html_marks_unmarked_rows_and_escapes_names(db):
    db.save_act(make_act(point="tazovsky", date="2026-12-10", scopes={"o": owner("<b>Иванов</b> & Ко", "private", rows(free=(2, 1234.5)))}), "a.xlsx")
    html = rr.preview_html(rr.build_model(acts_of()))
    assert "&lt;b&gt;Иванов&lt;/b&gt; &amp; Ко" in html and "<b>Иванов</b>" not in html
    assert "class='n'" in html                                         # «забиты» не стоит: строка выделена
    assert "1 234.50" in html                                          # тысячи через пробел
    assert "Итого Тазовский" in html
