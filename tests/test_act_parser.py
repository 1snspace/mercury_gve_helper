"""Тесты разбора актов. Запуск из корня проекта: pytest -q"""
import openpyxl
import pytest
from openpyxl.utils import get_column_letter as L
from app import act_parser

SUB = ["кол-во", "вес парной", "вес замороженный"]


def build(path, owners, rows, total_title="ИТОГО ПО ЛИСТУ", formulas=False, with_total=True):
    """rows: [(название, [(qty, w_d, w_f) на каждого владельца])]"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Лист1"
    ws["B2"] = "п.Тазовский"
    ws["B4"] = "Показатель"
    cols = [4 + 3 * i for i in range(len(owners))]
    for c, name in zip(cols, owners):
        ws.cell(4, c, name)
    tc = 22
    if with_total:
        ws.cell(4, tc, total_title)
    for c0 in range(4, 4 + 27, 3):
        for j, lab in enumerate(SUB):
            ws.cell(5, c0 + j, lab)
    for r, (name, vals) in enumerate(rows, start=6):
        ws.cell(r, 2, name)
        for c, (q, wd, wf) in zip(cols, vals):
            ws.cell(r, c, q)
            ws.cell(r, c + 1, wd)
            ws.cell(r, c + 2, (f"={L(c + 1)}{r}*0.98" if formulas and wd else wf))
        if with_total:
            for j in range(3):
                ws.cell(r, tc + j, "=" + "+".join(f"{L(c + j)}{r}" for c in cols))
    ws.cell(6 + len(rows), 2, "Сдал:")
    wb.save(path)


def test_reads_owner_values_and_date_from_filename(tmp_path):
    p = tmp_path / "a.xlsx"
    build(p, ["Лапсуй Юрий Лумбович"], [("Язык", [(None, 15.0, 14.17)]), ("Оленина, овал ", [(37, 1859.8, 1820.18)])])
    r = act_parser.parse_act(str(p), "Убой Таз ООО за 17.12.2026.xlsx")
    assert r["point"] == "tazovsky" and r["date"] == "2026-12-17"
    sc = r["scopes"]["Лапсуй Юрий Лумбович"]["rows"]
    assert sc["Язык"]["w_f"] == 14.17 and sc["Оленина, овал"]["qty_d"] == 37


def test_no_date_is_an_error(tmp_path):
    p = tmp_path / "a.xlsx"
    build(p, ["Лапсуй Юрий Лумбович"], [("Язык", [(None, 15.0, 14.17)])])
    with pytest.raises(ValueError):
        act_parser.parse_act(str(p), "akt.xlsx")


def test_formulas_without_cache_warn_but_do_not_block(tmp_path):
    p = tmp_path / "f.xlsx"
    build(p, ["Лапсуй Юрий Лумбович"], [("Язык", [(None, 15.0, None)])], formulas=True)
    r = act_parser.parse_act(str(p), "Убой Таз ООО за 17.12.2026.xlsx")       # загрузка проходит
    assert any("формулы без сохранённых значений" in n for n in r["notes"])
    assert r["notes"][0].startswith("⚠")                                       # важное — первым


def test_high_freeze_is_only_a_note(tmp_path):
    p = tmp_path / "h.xlsx"
    build(p, ["Лапсуй Юрий Лумбович"], [("Язык", [(None, 100.0, 30.0)]), ("Сердце", [(None, 100.0, 97.5)])])
    r = act_parser.parse_act(str(p), "Убой Таз ООО за 17.12.2026.xlsx")
    assert r["date"] == "2026-12-17"                                           # акт всё равно загружен
    assert any("необычная выморозка" in n and "Язык" in n for n in r["notes"])
    assert not any("Сердце: выморозка" in n for n in r["notes"])


def test_owner_without_frozen_weight_is_a_note(tmp_path):
    p = tmp_path / "n.xlsx"
    build(p, ["Лапсуй Юрий Лумбович"], [("Язык", [(None, 50.0, None)])])
    r = act_parser.parse_act(str(p), "Убой Таз ООО за 17.12.2026.xlsx")
    assert any("нет замороженного" in n for n in r["notes"])


def test_checks_never_raise(monkeypatch, tmp_path):
    from app import act_checks
    monkeypatch.setattr(act_checks, "soft_notes", lambda *a, **k: 1 / 0)
    p = tmp_path / "a.xlsx"
    build(p, ["Лапсуй Юрий Лумбович"], [("Язык", [(None, 15.0, 14.17)])])
    assert act_parser.parse_act(str(p), "Убой Таз ООО за 17.12.2026.xlsx")["date"] == "2026-12-17"
