from openpyxl import Workbook

from app import inventory_parser as ip

OWNER = "ЧОХ Ядне Денис Нерчувич, Тазовская тундра"


def _page(ws, top, rows):
    ws.cell(top, 2, "Опись проб")
    ws.cell(top + 1, 2, "отобранных в соответствии с Актом от 25.12.2026г. №______")
    ws.cell(top + 3, 2, OWNER)
    h = top + 6
    ws.cell(h, 1, "№ п\\п")
    ws.cell(h, 2, "Данные о животном, группе животных")
    ws.cell(h + 1, 2, "вид")
    ws.cell(h + 1, 3, "идентификационный номер/кличка")
    ws.cell(h + 1, 6, "пол")
    ws.cell(h + 1, 7, "возраст")
    for c, v in zip((1, 2, 3, 6, 7), (1, 2, 3, 4, 5)):
        ws.cell(h + 2, c, v)
    for n, (tag, d, e, sex, age) in enumerate(rows, start=h + 3):
        ws.cell(n, 1, n - h - 2)
        ws.cell(n, 2, "сев. олень")
        ws.cell(n, 3, tag)
        ws.cell(n, 4, d)
        ws.cell(n, 5, e)
        ws.cell(n, 6, sex)
        ws.cell(n, 7, age)


def _book(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Отбор 1"
    _page(ws, 1, [("RU17ca1a492", "00000000", 2419, "ж", "10 лет"), (643099000000001, None, None, "м", "9 лет")])
    _page(ws, 20, [("RU1698756c4", "00000000", 2434, "м", "6 лет"), (643099000000002, None, None, "ж", "7 мес.")])
    rbp = wb.create_sheet(" РБП 1")
    rbp.cell(5, 1, "№ п\\п")
    rbp.cell(5, 9, "Результат исследований")
    path = tmp_path / "opis.xlsx"
    wb.save(path)
    return path


def test_pages_are_merged_into_one_group(tmp_path):
    groups = ip.parse_inventory(_book(tmp_path))
    assert len(groups) == 1
    g = groups[0]
    assert g["sheet_name"] == "Отбор 1" and g["owner"] == OWNER
    assert g["inventory_date"] == "25.12.2026" and g["page_count"] == 2
    assert [a["row_number"] for a in g["animals"]] == [1, 2, 3, 4]


def test_animals_fields(tmp_path):
    a = ip.parse_inventory(_book(tmp_path))[0]["animals"]
    assert [x["tag"] for x in a] == ["RU17ca1a492", "643099000000001", "RU1698756c4", "643099000000002"]
    assert [x["sex"] for x in a] == ["ж", "м", "м", "ж"]
    assert [x["age"] for x in a] == ["10 лет", "9 лет", "6 лет", "7 мес."]
    assert all(x["weight"] == 0.0 for x in a)


def test_sheet_without_header_is_skipped(tmp_path):
    wb = Workbook()
    wb.active.cell(1, 1, "ничего")
    path = tmp_path / "empty.xlsx"
    wb.save(path)
    assert ip.parse_inventory(path) == []


def test_helpers():
    assert ip.find_date(["Акт от 25.12.2026г."]) == "25.12.2026"
    assert ip.find_date([None, "нет даты"]) == ""
    assert ip.is_header([None, "вид", "идентификационный номер", "пол", "возраст"])
    assert not ip.is_header(["пол", "возраст"])
