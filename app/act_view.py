"""Представление черновика акта в виде таблицы, визуально совпадающей с шаблоном (для вкладки «Редактор актов»)."""
import colorsys
import os
import re

import openpyxl
from openpyxl.utils import get_column_letter as CL

from . import act_editor as ae

SC = 1.0           # масштаб в пикселях; общий масштаб страницы регулируется на странице
LAST_COL = 23      # A..W (Тазовский, Гыда); у Антипаюты A..AI, см. sheet_views
_cache = {}


def _theme_colors(wb):
    xml = getattr(wb, "loaded_theme", None)
    if isinstance(xml, bytes):
        xml = xml.decode("utf-8", "ignore")
    out = {}
    for tag in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"):
        m = re.search(r"<a:%s>.*?(?:lastClr|val)=\"([0-9A-Fa-f]{6})\"" % tag, xml or "", re.S)
        out[tag] = m.group(1) if m else None
    order = ["lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"]
    defaults = ["FFFFFF", "000000", "EEECE1", "1F497D", "4F81BD", "C0504D", "9BBB59", "8064A2", "4BACC6", "F79646"]
    return [out[t] or d for t, d in zip(order, defaults)]


def _tint(hexc, tint):
    r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = l * (1 + tint) if tint < 0 else l * (1 - tint) + tint
    r, g, b = colorsys.hls_to_rgb(h, max(0, min(1, l)), s)
    return "%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def _hex(color, theme):
    if color is None:
        return None
    try:
        if color.type == "rgb" and isinstance(color.rgb, str):
            return "#" + color.rgb[-6:]
        if color.type == "theme" and color.theme is not None and color.theme < len(theme):
            base = theme[color.theme]
            return "#" + (_tint(base, color.tint) if color.tint else base)
    except Exception:
        return None
    return None


def _template(path=None):
    path = path or ae.TEMPLATE
    mt = os.path.getmtime(path)
    cur = _cache.get(path)
    if cur is None or cur["mt"] != mt:
        wb = openpyxl.load_workbook(path)
        ws = wb.active
        widths, hidden = {}, set()
        for key, dim in ws.column_dimensions.items():
            lo = dim.min or openpyxl.utils.column_index_from_string(key)
            for c in range(lo, (dim.max or lo) + 1):
                widths[c] = dim.width
                if dim.hidden:
                    hidden.add(c)
        merges = [r for r in ws.merged_cells.ranges if r.max_row <= 6]
        cur = dict(mt=mt, ws=ws, theme=_theme_colors(wb), widths=widths, hidden=hidden,
                   merges=merges, default_w=ws.sheet_format.defaultColWidth or 8.43)
        _cache[path] = cur
    return cur


def _side(side, theme):
    if side is None or not side.style:
        return "none"
    w = {"thin": 1, "hair": 1, "dotted": 1, "dashed": 1, "medium": 2, "thick": 3}.get(side.style, 1)
    return f"{w}px solid {_hex(side.color, theme) or '#000'}"


def _css(ws, theme, r, c, span=None):
    cell = ws.cell(r, c)
    parts = []
    f = cell.fill
    if f is not None and f.fill_type == "solid":
        bg = _hex(f.fgColor, theme)
        if bg:
            parts.append(f"background:{bg}")
    fo = cell.font
    parts.append("font-family:'%s',serif" % (fo.name or "Calibri"))
    parts.append("font-size:%.1fpx" % ((fo.sz or 11) * 1.333 * SC))
    if fo.b:
        parts.append("font-weight:700")
    if fo.i:
        parts.append("font-style:italic")
    col = _hex(fo.color, theme)
    if col:
        parts.append(f"color:{col}")
    al = cell.alignment
    if al.horizontal in ("center", "right", "left"):
        parts.append(f"text-align:{al.horizontal}")
    parts.append("vertical-align:%s" % {"center": "middle", "top": "top"}.get(al.vertical, "bottom"))
    if al.wrap_text:
        parts.append("white-space:normal")
    r1, c1, r2, c2 = span or (r, c, r, c)
    parts.append("border-left:" + _side(ws.cell(r1, c1).border.left, theme))
    parts.append("border-top:" + _side(ws.cell(r1, c1).border.top, theme))
    parts.append("border-right:" + _side(ws.cell(r1, c2).border.right, theme))
    parts.append("border-bottom:" + _side(ws.cell(r2, c1).border.bottom, theme))
    return ";".join(parts)


def _fmt(x, weight):
    if x is None:
        return ""
    if weight:
        return f"{x:.2f}"
    return str(int(round(x))) if abs(x - round(x)) < 1e-9 else f"{x:g}"


def _display(act, spec):
    """Значения всех ячеек так, как их посчитают формулы выгруженного файла."""
    owners = act["owners"]
    byname = {sp["name"]: sp for sp in spec}
    memo = {}

    def pos(v):
        return v if v is not None and v > 0 else 0

    def val(oi, name, f):
        key = (oi, name, f)
        if key in memo:
            return memo[key]
        sp = byname[name]
        if sp["kind"] in ("total", "sum"):
            if name == "__other" and f == "qty_d":
                out = None
            else:
                out = sum(val(oi, c, f) or 0 for c in sp["children"])
        elif sp["kind"] == "plain":
            out = None
        else:
            out = (owners[oi]["rows"].get(name) or {}).get(f)
        memo[key] = out
        return out

    def raw(oi, name, f):
        sp = byname[name]
        v = val(oi, name, f)
        return v if sp["kind"] in ("total", "sum") else (v if v is not None and v > 0 else None)

    def tot(name, f):
        sp = byname[name]
        if sp["kind"] in ("total", "sum"):
            return None if name == "__other" and f == "qty_d" else sum(tot(c, f) or 0 for c in sp["children"])
        return sum(pos(val(i, name, f)) for i in range(len(owners)))

    return raw, tot


def sheet_views(act):
    variant = ae.variant_of(act["point"])
    anti = variant == "antipauta"
    t = _template(ae.TEMPLATE_ANTIPAUTA if anti else ae.TEMPLATE)
    ws, theme = t["ws"], t["theme"]
    spec = ae.row_spec(variant)
    owners = act["owners"]
    sizes = ae.split_sheets(len(owners), 2)
    slots = 8 if anti else 4
    tcol = 28 if anti else 16
    lcol = tcol + 7
    last_col = lcol
    base = [sum(sizes[:i]) for i in range(len(sizes))]
    raw, tot = _display(act, spec)
    body_end = 6 + len(spec)
    out = []
    for si, k in enumerate(sizes):
        last = si == len(sizes) - 1
        hidden = set(t["hidden"])
        for j in range(k, slots):
            hidden.update(range(4 + 3 * j, 7 + 3 * j))
        if not last:
            hidden.update(range(tcol, tcol + 4))
        if anti:
            hidden.add(tcol + 3)
        vis = [c for c in range(1, last_col + 1)
               if c not in hidden and (t["widths"].get(c) or t["default_w"]) >= 1]
        cols = [max(round(((t["widths"].get(c) or t["default_w"]) * 7 + 5) * SC), 8) for c in vis]
        rows_layout = [(r, r) for r in range(1, 7)]
        rows_layout += [(7 + i, sp["src"]) for i, sp in enumerate(spec)]
        foot_src = 39 if anti else 36
        rows_layout += [(body_end + 1, foot_src - 1)] + [(body_end + 2 + o, foot_src + o) for o in range(5)]
        covered, rows_out = set(), []
        merges = {(m.min_row, m.min_col): m for m in t["merges"]}
        from_merge = {(r, c) for m in t["merges"] for r in range(m.min_row, m.max_row + 1)
                      for c in range(m.min_col, m.max_col + 1)}
        for tr, sr in rows_layout:
            sp = spec[tr - 7] if 7 <= tr <= body_end else None
            h = ws.row_dimensions[sr].height or 15
            cells = []
            for c in vis:
                if (tr, c) in covered:
                    continue
                cs = rs = 1
                span = None
                if tr <= 6 and (tr, c) in merges:
                    m = merges[(tr, c)]
                    vc = [x for x in range(m.min_col, m.max_col + 1) if x in vis]
                    cs, rs = len(vc), m.max_row - m.min_row + 1
                    span = (m.min_row, m.min_col, m.max_row, m.max_col)
                    for rr in range(m.min_row, m.max_row + 1):
                        for cc in range(m.min_col, m.max_col + 1):
                            if (rr, cc) != (tr, c):
                                covered.add((rr, cc))
                elif tr <= 6 and (tr, c) in from_merge:
                    continue
                cell = {"cs": cs, "rs": rs, "css": _css(ws, theme, sr, c, span), "t": "", "k": None, "v": None}
                # содержимое
                if tr == 1:
                    if c == 2:
                        cell["t"] = 'ООО "Тазовские олени"' if variant == "common" else ws["B1"].value
                elif tr == 2:
                    if c == 2:
                        cell["t"] = ae.POINT_PLACE.get(act["point"], "")
                elif tr == 3:
                    if c == 2:
                        cell["t"] = f"Сводный акт приема передачи продукции на склад № {act.get('number') or ''}".rstrip()
                elif tr == 4:
                    if c in (2, 3, lcol):
                        cell["t"] = ws.cell(4, c).value or ""
                    elif 4 <= c < tcol and (c - 4) % 3 == 0 and (c - 4) // 3 < k:
                        cell["name"] = base[si] + (c - 4) // 3
                        cell["t"] = owners[cell["name"]]["name"]
                    elif c == tcol:
                        dt = act["date"].split("-")
                        cell["t"] = f"ИТОГО ЗА {dt[2]}.{dt[1]}.{dt[0]}"
                elif tr == 6:
                    cell["t"] = ws.cell(6, c).value or ""
                elif sp is not None:
                    label = sp["label"] or ws.cell(sr, 2).value
                    unit = sp["unit"] or ws.cell(sr, 3).value
                    if sp["name"] == ae.N_ALL:
                        label = ws.cell(7, 2).value
                    if c == 2 or c == lcol:
                        cell["t"] = label or ""
                    elif c == 3:
                        cell["t"] = unit or ""
                    elif 4 <= c < tcol and sp["kind"] != "plain":
                        j, w = (c - 4) // 3, (c - 4) % 3
                        oi = base[si] + j
                        fld = ae.FIELDS[w]
                        if sp["kind"] in ("leaf", "count"):
                            if anti and fld == "w_f" and sp["group"] in ("meat", "sub"):
                                v = (owners[oi]["rows"].get(sp["name"]) or {}).get(fld)
                                cell["t"] = _fmt(v, True) if v else ""
                            elif sp["kind"] == "leaf" or w == 0:
                                cell["k"] = [oi, sp["name"], fld]
                                cell["v"] = (owners[oi]["rows"].get(sp["name"]) or {}).get(fld)
                        else:
                            cell["t"] = _fmt(raw(oi, sp["name"], fld), w > 0) if not (sp["name"] == "__other" and w == 0) else ""
                    elif tcol <= c <= tcol + 3 and sp["kind"] != "plain" and last:
                        which = ({tcol: "qty_d", tcol + 1: "w_d", tcol + 2: "w_f"} if anti
                                 else {16: "qty_d", 17: "w_d", 19: "w_f"}).get(c)
                        if anti and c == tcol + 2 and sp["kind"] == "leaf" and sp["group"] in ("meat", "sub"):
                            cell["k"] = ["T", sp["name"], "w_f"]
                            cell["v"] = (act.get("totals_f") or {}).get(sp["name"])
                        elif which:
                            v = tot(sp["name"], which)
                            if sp["kind"] == "count" and which != "qty_d":
                                v = None
                            cell["t"] = _fmt(v, which != "qty_d")
                        elif c == tcol + 2 and (sp["name"] in (ae.N_ALL, ae.N_OVAL) or
                                          (sp["group"] in ("meat", "head", "skin", "camus") and sp["name"] != "Мясо обрезь")):
                            cell["t"] = _fmt(tot(sp["name"], "qty_d"), False)
                elif tr > body_end + 1:
                    cell["t"] = ws.cell(sr, c).value or ""
                    if variant != "tazovsky" and c == 4:
                        cell["t"] = ""
                cells.append(cell)
            rows_out.append({"h": round(h * 1.333 * SC), "cells": cells})
        out.append({"name": f"Лист{si + 1}", "cols": cols, "rows": rows_out})
    return out
