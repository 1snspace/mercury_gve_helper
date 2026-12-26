"""Загрузка описей: обработчик загрузки, список для вкладок убойников и скрипт карточки в режиме ГВЭ."""
import asyncio
import io
import json

import pytest
from openpyxl import Workbook

from app import act_store, gve, inventory_store as st, inventory_upload as ip

OWNER = "ЧОХ Ядне Денис Нерчувич, Тазовская тундра"


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")


def _xlsx(tags=("RU1", "RU2"), act_date="25.12.2026"):
    wb = Workbook()
    ws = wb.active
    ws.title = "Отбор 1"
    ws.cell(2, 2, f"отобранных в соответствии с Актом от {act_date}г. №______")
    ws.cell(4, 2, OWNER)
    ws.cell(7, 3, "идентификационный номер/кличка")
    ws.cell(7, 6, "пол")
    ws.cell(7, 7, "возраст")
    for n, t in enumerate(tags, start=9):
        ws.cell(n, 3, t)
        ws.cell(n, 6, "м")
        ws.cell(n, 7, "9 лет")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_upload_saves_and_reports():
    r = ip.handle_upload("tazovsky", "Отбо проб и РБП 25.12.2026.xlsx", _xlsx())
    assert r["ok"] and r["label"] == "Тазовский 25.12.2026" and r["owners"] == 1 and r["animals"] == 2 and r["replaced"] is False
    assert [i["id"] for i in st.list_inventories()] == [r["id"]]


def test_second_upload_for_the_same_day_replaces():
    ip.handle_upload("gyda", "a.xlsx", _xlsx())
    r = ip.handle_upload("gyda", "b.xlsx", _xlsx(("RU9",)))
    assert r["ok"] and r["replaced"] is True and r["animals"] == 1
    assert len(st.list_inventories()) == 1
    other = ip.handle_upload("antipauta", "a.xlsx", _xlsx())
    assert other["replaced"] is False and len(st.list_inventories()) == 2


@pytest.mark.parametrize("point,content", [("nowhere", None), ("gyda", b"not an xlsx")])
def test_bad_upload_gives_an_error_and_saves_nothing(point, content):
    r = ip.handle_upload(point, "x.xlsx", _xlsx() if content is None else content)
    assert "error" in r and r["error"].startswith("Ошибка чтения файла") and st.list_inventories() == []


def test_upload_without_a_date_is_refused_with_a_clear_message():
    wb = Workbook()
    ws = wb.active
    ws.cell(7, 3, "идентификационный номер")
    ws.cell(7, 6, "пол")
    ws.cell(7, 7, "возраст")
    ws.cell(9, 6, "м")
    buf = io.BytesIO()
    wb.save(buf)
    r = ip.handle_upload("gyda", "opis.xlsx", buf.getvalue())
    assert "дат" in r["error"] and st.list_inventories() == []


def test_list_for_a_point_tab_only_shows_that_point():
    ip.handle_upload("gyda", "a.xlsx", _xlsx())
    ip.handle_upload("tazovsky", "b.xlsx", _xlsx(act_date="21.12.2026"))
    data = json.loads(ip.api_list("tazovsky").body)
    assert len(data) == 1 and data[0]["date"] == "2026-12-21" and data[0]["animals"] == 2
    assert len(json.loads(ip.api_list().body)) == 2


def test_route_reads_the_uploaded_file():
    class Up:
        filename = "Отбо проб 16.12.2026.xlsx"

        async def read(self):
            return _xlsx(act_date="16.12.2026")

    r = asyncio.run(ip.api_upload(Up(), "antipauta"))
    assert json.loads(r.body)["label"] == "Антипаюта 16.12.2026"


def test_gve_admin_gets_the_upload_card_script_once():
    page = "<html><body><script>function renderPoint(){}</script></body></html>"
    out = gve.gve_admin(page)
    assert out.count("inventory-upload") == 1 and out.index("inventory-upload") < out.index("</body>")
    assert "/inventories/api/upload" in out and "Загрузить опись" in out
    assert gve.gve_admin(out).count("inventory-upload") == 1
    assert "Меркурий" not in out
    assert "inventory-upload" not in gve.gve_admin("<h1>без тела страницы</h1>")
