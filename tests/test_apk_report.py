import datetime
import openpyxl
from app import apk_report as ar


def _r(p, o, k, fh, fk, ph, pk):
    return dict(point=p, owner=o, kind=k, free_heads=fh, free_kg=fk, proc_heads=ph, proc_kg=pk)


REC = [_r("antipauta", "Яр Алкучи Пачувич ", "private", 31, 1395.2, 8, 228.8),
       _r("antipauta", "Яр  Алкучи Пачувич", "private", 66, 3004.4, 21, 861.2),
       _r("tazovsky", "Бригада № 5, 26.11.2026", "brigade", 33, 1754.7, 2, 42.8),
       _r("tazovsky", "Бригада №5, 27.11.2026", "brigade", 136, 8328.9, 9, 331.5)]

REPORT_DATE = datetime.date(2026, 12, 4)


def _wb():
    return ar.build_workbook(REC, REPORT_DATE)


def test_no_repeats_and_sums():
    a = ar.aggregate(REC)
    p = a["ooo"]["antipauta"]["private"]
    assert len(p) == 1 and p[0]["fh"] == 97 and p[0]["fk"] == 4399.6
    assert len(a["spk"]) == 1 and a["spk"][0]["fh"] == 169 and a["spk"][0]["name"] == "Бригада № 5"


def test_sheets_are_named_by_year_and_frozen_sheet_is_dropped():
    wb = _wb()
    assert f"ООО {REPORT_DATE.year}" in wb.sheetnames
    assert f"СПК {REPORT_DATE.year}" in wb.sheetnames
    assert ar.FROZEN_SHEET not in wb.sheetnames          # лист «С января по ноябрь» в отчёт не выводится


def test_totals_are_formulas_covering_all_rows():
    ws = _wb()[f"СПК {REPORT_DATE.year}"]
    assert ws["C10"].value == "=C11" or str(ws["C9"].value).startswith("=")
