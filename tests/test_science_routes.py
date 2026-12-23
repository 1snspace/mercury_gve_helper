"""Страница /nauka и выгрузка /nauka.xlsx: функции вызываются напрямую (без сервера), проверяется то, что получит браузер."""
import io

import openpyxl
import pytest

pytest.importorskip("fastapi")

from app import science                                    # noqa: E402
from tests.test_science_report import season, rows           # noqa: E402,F401  (набор актов для проверок)


def test_page_shows_overall_by_default_and_points_on_request(season):
    page = science.nauka_preview()
    assert "Общий итог по всем убойникам" in page and "Отчёт для научной работы" in page
    points = science.nauka_preview(view="points")
    assert "<h3>Тазовский</h3>" in points and "<h3>Антипаюта</h3>" in points


def test_page_period_filter_and_junk_dates_are_ignored(season):
    only_new = science.nauka_preview(since="2026-11-01")
    assert "Актов: 5" in only_new and "value='2026-11-01'" in only_new
    junk = science.nauka_preview(since="вчера", until="'; drop table acts; --")
    assert "Актов: 6" in junk and "drop table" not in junk          # мусор в дате не попадает ни в фильтр, ни на страницу


def test_page_without_acts(db):
    assert "За выбранный период актов нет" in science.nauka_preview()


def test_download_is_excel_with_both_views_and_a_safe_file_name(season):
    resp = science.nauka_download(since="2026-11-01")
    assert resp.media_type == science.XLSX
    disposition = resp.headers["Content-Disposition"]
    assert disposition.startswith("attachment; filename*=UTF-8''otchet-dlia-nauchnoi-raboty-") and disposition.endswith(".xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(resp.body))
    assert wb.sheetnames == ["Общий итог", "По убойникам", "Антипаюта", "Гыда", "Тазовский", "Данные по актам"]
    assert wb["Общий итог"]["A2"].value == "Период: с 01.11.2026"
    assert wb["Данные по актам"].max_row == 1 + 5


def test_download_without_acts_still_returns_a_workbook(db):
    wb = openpyxl.load_workbook(io.BytesIO(science.nauka_download().body))
    assert wb.sheetnames == ["Общий итог", "По убойникам", "Данные по актам"]
