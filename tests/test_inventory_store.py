import io

import pytest
from openpyxl import Workbook

from app import act_store, inventory_store as st

OWNER = "ЧОХ Ядне Денис Нерчувич, Тазовская тундра"


def _page(ws, top, rows):
    ws.cell(top + 1, 2, "отобранных в соответствии с Актом от 25.12.2026г. №______")
    ws.cell(top + 3, 2, OWNER)
    h = top + 6
    ws.cell(h + 1, 3, "идентификационный номер/кличка")
    ws.cell(h + 1, 6, "пол")
    ws.cell(h + 1, 7, "возраст")
    for n, (tag, _d, _e, sex, age) in enumerate(rows, start=h + 3):
        ws.cell(n, 3, tag)
        ws.cell(n, 6, sex)
        ws.cell(n, 7, age)


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")


def _xlsx(tags=("RU1", "RU2")):
    wb = Workbook()
    ws = wb.active
    ws.title = "Отбор 1"
    _page(ws, 1, [(t, "00000000", 1, "ж", "5 лет") for t in tags])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_iso_date():
    assert st.iso_date("Отбо проб 25.12.2026.xlsx") == "2026-12-25"
    assert st.iso_date("31.02.2026") == ""
    assert st.iso_date("без даты") == ""


def test_save_list_get(tmp_path):
    inv_id = st.save_inventory("tazovsky", _xlsx(), "opis.xlsx")
    items = st.list_inventories()
    assert len(items) == 1 and items[0]["id"] == inv_id
    assert items[0]["date"] == "2026-12-25" and items[0]["point_name"] == "Тазовский"
    assert items[0]["owners"] == 1 and items[0]["animals"] == 2
    inv = st.get_inventory(inv_id)
    assert [a["tag"] for a in inv["groups"][0]["animals"]] == ["RU1", "RU2"]


def test_same_point_and_date_is_replaced():
    st.save_inventory("gyda", _xlsx(), "a.xlsx")
    st.save_inventory("gyda", _xlsx(("RU9",)), "b.xlsx")
    items = st.list_inventories()
    assert len(items) == 1 and items[0]["animals"] == 1 and items[0]["filename"] == "b.xlsx"


def test_source_and_delete():
    content = _xlsx()
    inv_id = st.save_inventory("antipauta", content, "opis.xlsx")
    assert st.get_source(inv_id) == ("opis.xlsx", content)
    st.delete_inventory(inv_id)
    assert st.list_inventories() == [] and st.get_inventory(inv_id) is None and st.get_source(inv_id) is None


def test_errors():
    with pytest.raises(ValueError):
        st.save_inventory("nowhere", _xlsx(), "x.xlsx")
    wb = Workbook()
    wb.active.cell(1, 1, "пусто")
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(ValueError):
        st.save_inventory("gyda", buf.getvalue(), "x.xlsx")
