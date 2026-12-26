"""Просмотр описей: рисование листов как в Excel, дерево, страница, скачивание, удаление."""
import io
import json

import pytest
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app import act_store, inventories_page as ip, inventory_store as st, inventory_view as iv

OWNER = "ЧОХ Ядне Денис Нерчувич, Тазовская тундра"


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")


def _book(tags=("RU1", 643099000000001)):
    wb = Workbook()
    ws = wb.active
    ws.title = "Отбор 1"
    ws.cell(2, 2, "отобранных в соответствии с Актом от 25.12.2026г. №______")
    ws.cell(4, 2, OWNER)
    ws.merge_cells("B4:F4")
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["H"].hidden = True
    ws.cell(7, 3, "идентификационный номер/кличка")
    ws.cell(7, 6, "пол")
    ws.cell(7, 7, "возраст")
    ws.cell(7, 3).font = Font(bold=True, name="Arial", sz=12)
    ws.cell(7, 3).fill = PatternFill("solid", fgColor="FFFF00")
    ws.cell(7, 3).alignment = Alignment(horizontal="center", wrap_text=True)
    ws.cell(7, 3).border = Border(left=Side(style="thin"))
    for n, t in enumerate(tags, start=9):
        ws.cell(n, 3, t)
        ws.cell(n, 6, "ж")
        ws.cell(n, 7, "5 лет")
    ws.cell(9, 8, "скрытая колонка")
    ws.cell(12, 1, 3.0)
    ws.row_dimensions[3].hidden = True
    ws.cell(3, 2, "скрытая строка")
    ws2 = wb.create_sheet("РБП 1")
    ws2.cell(1, 1, "Результат")
    ws3 = wb.create_sheet("Скрытый")
    ws3.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cells(sheet):
    return [c for r in sheet["rows"] for c in r["cells"]]


def test_fmt():
    assert iv.fmt(643099000000001.0) == "643099000000001" and iv.fmt(3.5) == "3.5" and iv.fmt(None) == ""
    assert iv.fmt(True) == "ИСТИНА"


def test_sheets_visible_only_and_titles():
    sheets = iv.sheet_views(_book())
    assert [s["name"] for s in sheets] == ["Отбор 1", "РБП 1"]


def test_merged_cell_hidden_row_and_column_are_handled():
    s = iv.sheet_views(_book())[0]
    texts = [c["t"] for c in _cells(s)]
    assert "скрытая строка" not in texts and "скрытая колонка" not in texts
    owner = next(c for c in _cells(s) if c["t"] == OWNER)
    assert owner["cs"] == 5 and owner["rs"] == 1
    assert texts.count(OWNER) == 1


def test_numbers_become_text_and_styles_are_kept():
    s = iv.sheet_views(_book())[0]
    texts = [c["t"] for c in _cells(s)]
    assert "643099000000001" in texts and "3" in texts
    head = next(c for c in _cells(s) if c["t"] == "идентификационный номер/кличка")
    assert "font-weight:700" in head["css"] and "#FFFF00" in head["css"] and "text-align:center" in head["css"]
    assert "border-left:1px solid" in head["css"] and "Arial" in head["css"]
    assert 30 * 7 < max(s["cols"])


def test_empty_tree_and_page():
    assert "Описей пока нет" in ip.tree_html(None)
    assert "Выберите опись слева" in ip.page(None)


def test_tree_order_and_selection():
    a = st.save_inventory("gyda", _book(), "a.xlsx")
    b = st.save_inventory("antipauta", _book(), "b.xlsx")
    assert [p["point"] for p in ip.tree()] == ["antipauta", "gyda"]
    html = ip.tree_html(b)
    assert html.count('class="ai sel"') == 1 and f"/inventories?inv={a}" in html and "25.12.2026" in html and "2 гол." in html


def test_page_shows_sheet_tabs_zoom_and_search():
    i = st.save_inventory("tazovsky", _book(), "Отбо проб 25.12.2026.xlsx")
    page = ip.page(i)
    assert "Тазовский · 25.12.2026" in page and 'class="xl"' in page and "РБП 1" in page and "Скрытый" not in page
    assert f"/inventories?inv={i}&sheet=1" in page and "Скачать исходный файл" in page and 'id="find"' in page and 'id="zoom"' in page
    second = ip.page(i, 1)
    assert "Результат" in second and "идентификационный номер" not in second
    assert "идентификационный номер" in ip.page(i, 99)


def test_missing_or_broken_inventory_does_not_break_the_page(monkeypatch):
    assert "Опись не найдена" in ip.page(999)
    i = st.save_inventory("gyda", _book(), "a.xlsx")
    monkeypatch.setattr(ip.inventory_view, "sheet_views", lambda c: (_ for _ in ()).throw(ValueError("плохой файл")))
    assert "Не удалось открыть опись: плохой файл" in ip.page(i)


def test_routes_download_and_delete():
    i = st.save_inventory("gyda", _book(), "Отбо проб 25.12.2026.xlsx")
    assert "Загруженные описи" in ip.inventories_page(i)
    r = ip.download(i)
    assert r.status_code == 200 and r.body[:2] == b"PK" and "attachment" in r.headers["content-disposition"]
    assert ip.download(999).status_code == 404
    d = ip.delete(i)
    assert d.status_code == 303 and d.headers["location"] == "/inventories" and st.list_inventories() == []


def test_home_button_for_inventories_in_gve_mode():
    from app import gve
    html = ("<div class='hm-bar'><a class='b' href='/apk'>Отчёт для АПК</a><a class='b' href='/plan'>План дня</a>"
            "<a class='b' href='/acts'>Все загруженные акты</a></div>")
    out = json.loads(gve.strip_home(json.dumps({"html": html}, ensure_ascii=False)))["html"]
    assert "<a class='b' href='/inventories'>Все загруженные описи</a>" in out and "/apk" not in out
    assert out.index("Все загруженные акты") < out.index("Все загруженные описи")
    again = json.loads(gve.strip_home(json.dumps({"html": out}, ensure_ascii=False)))["html"]
    assert again.count("Все загруженные описи") == 1
    assert "Все загруженные описи" not in json.loads(gve.strip_home(json.dumps({"html": "<p>без кнопок</p>"})))["html"]
