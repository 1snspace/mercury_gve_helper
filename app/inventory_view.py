"""Просмотр загруженной описи как в Excel: каждый лист исходного .xlsx превращается в HTML-таблицу.

Сохраняются ширины колонок, высоты строк, объединённые ячейки, заливка, шрифты, рамки и выравнивание
(стили ячеек считает тот же код, что рисует акты в act_view.py). Скрытые строки, колонки и листы не показываются.
"""
import datetime
import io

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string

from .act_view import SC, _css, _theme_colors

MAX_ROWS = 800
MAX_COLS = 60


def fmt(value):
    """Значение ячейки как текст: целые без «.0» и без степени (бирки в 15 цифр), даты как ДД.ММ.ГГГГ."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "ИСТИНА" if value else "ЛОЖЬ"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() and abs(value) < 1e15 else f"{value:.10g}"
    if isinstance(value, datetime.datetime):
        return value.strftime("%d.%m.%Y") if not (value.hour or value.minute or value.second) else value.strftime("%d.%m.%Y %H:%M")
    if isinstance(value, datetime.date):
        return value.strftime("%d.%m.%Y")
    return str(value)


def _widths(ws):
    widths, hidden = {}, set()
    for key, dim in ws.column_dimensions.items():
        lo = dim.min or column_index_from_string(key)
        for c in range(lo, min((dim.max or lo), MAX_COLS) + 1):
            widths[c] = dim.width
            if dim.hidden:
                hidden.add(c)
    return widths, hidden


def _extent(ws):
    """Последняя строка и колонка, где есть значение (но не больше предела)."""
    last_r = last_c = 1
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, MAX_ROWS), max_col=min(ws.max_column, MAX_COLS)):
        for cell in row:
            if cell.value is not None and str(cell.value).strip() != "":
                last_r, last_c = max(last_r, cell.row), max(last_c, cell.column)
    for m in ws.merged_cells.ranges:
        if m.min_row <= last_r and m.min_col <= last_c:
            last_r, last_c = max(last_r, min(m.max_row, MAX_ROWS)), max(last_c, min(m.max_col, MAX_COLS))
    return last_r, last_c


def sheet_view(ws, theme):
    last_r, last_c = _extent(ws)
    widths, hidden_cols = _widths(ws)
    default_w = ws.sheet_format.defaultColWidth or 8.43
    vis = [c for c in range(1, last_c + 1) if c not in hidden_cols and (widths.get(c) or default_w) >= 1]
    vis_set = set(vis)
    cols = [max(round(((widths.get(c) or default_w) * 7 + 5) * SC), 8) for c in vis]
    vis_rows = [r for r in range(1, last_r + 1) if not ws.row_dimensions[r].hidden]
    vis_row_set = set(vis_rows)
    merges = {(m.min_row, m.min_col): m for m in ws.merged_cells.ranges if m.min_row <= last_r and m.min_col <= last_c}
    covered = {(r, c) for m in ws.merged_cells.ranges for r in range(m.min_row, m.max_row + 1)
               for c in range(m.min_col, m.max_col + 1)} - set(merges)
    rows_out = []
    for r in vis_rows:
        cells = []
        for c in vis:
            if (r, c) in covered:
                continue
            cs = rs = 1
            span = None
            m = merges.get((r, c))
            if m:
                cs = sum(1 for x in range(m.min_col, m.max_col + 1) if x in vis_set)
                rs = sum(1 for x in range(m.min_row, m.max_row + 1) if x in vis_row_set)
                span = (m.min_row, m.min_col, m.max_row, m.max_col)
            cells.append({"cs": max(cs, 1), "rs": max(rs, 1), "css": _css(ws, theme, r, c, span), "t": fmt(ws.cell(r, c).value)})
        rows_out.append({"h": round((ws.row_dimensions[r].height or 15) * 1.333 * SC), "cells": cells})
    return {"name": ws.title.strip() or ws.title, "cols": cols, "rows": rows_out, "truncated": ws.max_row > MAX_ROWS}


def sheet_views(content):
    """[{name, cols, rows: [{h, cells: [{cs, rs, css, t}]}], truncated}] по видимым листам исходного файла."""
    wb = load_workbook(io.BytesIO(content), data_only=True)
    theme = _theme_colors(wb)
    return [sheet_view(ws, theme) for ws in wb.worksheets if ws.sheet_state == "visible"]
