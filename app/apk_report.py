"""Сводный отчёт для АПК: нарастающий итог за календарный год (январь + убойная кампания с ноября).

Вход - список записей (по одной на акт и владельца):
  {"point": "tazovsky|antipauta|gyda", "owner": "ФИО, «Бригада № 5» или «Мохако»", "kind": "private|spok|brigade",
   "free_heads": int, "free_kg": float, "proc_heads": int, "proc_kg": float, "util_heads": int, "util_kg": float}
Данные января (до начала кампании) лежат в data/apk_baseline.json и подставляются как первый блок отчёта.
Утиль выводится отдельными колонками I:J и в «Итого заготовлено мяса» (G:H) не входит.
"""
import html, io, json, os, re
from collections import OrderedDict
from copy import copy
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "templates", "otchet_apk_shablon.xlsx")
BASELINE_PATH = os.path.join(ROOT, "data", "apk_baseline.json")
FROZEN_SHEET = "С января по ноябрь"
SHEET_OOO, SHEET_SPK = "ООО С ноября", "СПК С ноября"
POINT_TITLE = OrderedDict([("antipauta", "Убойный комплекс с.Антипаюта"), ("gyda", "Убойный комплекс с.Гыда"),
                           ("tazovsky", "Убойный комплекс п.Тазовский")])
JAN_TITLE = {"tazovsky": "Убойник п. Тазовский", "antipauta": "Убойник п. Антипаюта", "gyda": "Убойник с. Гыда"}
JAN_ORDER = ("tazovsky", "antipauta", "gyda")
SPOK_TITLE = 'СПОК "МОХАКО"'
SIGN_NAME = "Альшин С.К."
VAL_COLS = (3, 4, 5, 6, 9, 10)          # C D E F I J: своб. голов/кг, перераб. голов/кг, утиль голов/кг
LAST_COL = 10
_DATE_TAIL = re.compile(r"\s+\d{1,2}[.,]\d{1,2}[.,]\d{2,4}$")


def _clean(s):
    s = re.sub(r"\s+", " ", (s or "")).strip()
    return _DATE_TAIL.sub("", s).strip()


def _key(s):
    return _clean(s).replace("ё", "е").replace("Ё", "Е").casefold()


def _brigade_key(name):
    """«Бригада № 5, 26.11.2026» и «Бригада №5» - одна бригада."""
    m = re.search(r"бригад\w*\s*(?:№|n|no)?\s*(\d+)", _key(name))
    return ("бригада № " + m.group(1)) if m else _key(name)


def _vals(v):
    v = list(v or [])
    return (v + [0] * 6)[:6]


def load_baseline(year):
    """Данные до начала кампании за год: {point: {"private": [6 чисел], "spok": [6 чисел]}}."""
    try:
        with open(BASELINE_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return (data.get(str(year)) or {}).get("ooo") or {}


def load_baseline_spk(year):
    """Данные СПК до начала кампании: {"private": [6 чисел]} - строка «Частный сектор» за январь-ноябрь."""
    try:
        with open(BASELINE_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return (data.get(str(year)) or {}).get("spk") or {}


def aggregate(records):
    """-> {"ooo": {point: {"spok": [rows], "private": [rows]}}, "spk": [rows]}; владельцы без повторов."""
    acc = OrderedDict()
    for r in records:
        kind = r.get("kind") or "private"
        owner = SPOK_TITLE if kind == "spok" else r["owner"]
        key = (r["point"], kind, _brigade_key(owner) if kind == "brigade" else _key(owner))
        if key not in acc:
            title = ("Бригада № " + key[2].split("№")[-1].strip()) if kind == "brigade" and "№" in key[2] else _clean(owner)
            acc[key] = {"name": title, "fh": 0, "fk": 0.0, "ph": 0, "pk": 0.0, "uh": 0, "uk": 0.0}
        a = acc[key]
        a["fh"] += int(r.get("free_heads") or 0); a["fk"] += float(r.get("free_kg") or 0)
        a["ph"] += int(r.get("proc_heads") or 0); a["pk"] += float(r.get("proc_kg") or 0)
        a["uh"] += int(r.get("util_heads") or 0); a["uk"] += float(r.get("util_kg") or 0)
    out = {"ooo": OrderedDict(), "spk": []}
    srt = lambda rows: sorted(rows, key=lambda x: _key(x["name"]))
    for (point, kind, _), a in acc.items():
        a["fk"], a["pk"], a["uk"] = round(a["fk"], 2), round(a["pk"], 2), round(a["uk"], 2)
        if kind == "brigade":
            out["spk"].append(a)
        else:
            sec = out["ooo"].setdefault(point, {"spok": [], "private": []})
            sec["spok" if kind == "spok" else "private"].append(a)
    out["spk"] = srt(out["spk"])
    for sec in out["ooo"].values():
        sec["spok"], sec["private"] = srt(sec["spok"]), srt(sec["private"])
    out["ooo"] = OrderedDict((p, out["ooo"][p]) for p in POINT_TITLE if p in out["ooo"])
    return out


def _row(v):
    fh, fk, ph, pk, uh, uk = _vals(v)
    return {"fh": fh, "fk": fk, "ph": ph, "pk": pk, "uh": uh, "uk": uk}


def _tot(rows):
    return {"fh": sum(r["fh"] for r in rows), "fk": round(sum(r["fk"] for r in rows), 2),
            "ph": sum(r["ph"] for r in rows), "pk": round(sum(r["pk"] for r in rows), 2),
            "uh": sum(r["uh"] for r in rows), "uk": round(sum(r["uk"] for r in rows), 2)}


def _jan_sections(baseline):
    """Блок января: [(точка, заголовок, [(название, строка)])] в порядке отчёта."""
    out = []
    for point in JAN_ORDER:
        sec = (baseline or {}).get(point)
        if not sec:
            continue
        kids = [(t, _row(sec[k])) for k, t in (("private", "Частный сектор"), ("spok", SPOK_TITLE)) if k in sec]
        out.append((point, JAN_TITLE[point], kids))
    return out


def preview_rows(agg, baseline=None):
    """Строки предпросмотра: (уровень, название, своб. голов, кг, перераб. голов, кг, итого голов, кг, утиль голов, кг)."""
    rows, grand = [], []
    fmt = lambda lvl, name, t: rows.append((lvl, name, t["fh"], t["fk"], t["ph"], t["pk"], t["fh"] + t["ph"],
                                            round(t["fk"] + t["pk"], 2), t["uh"], t["uk"]))
    jan = _jan_sections(baseline)
    for _, title, kids in jan:
        allr = [r for _, r in kids]
        fmt("section", title, _tot(allr)); grand += allr
        for t, r in kids:
            fmt("row", t, r)
    if jan:
        rows.append(("gap",) + ("",) * 9)
        rows.append(("label", "С НОЯБРЯ") + ("",) * 8)
    for point, sec in agg["ooo"].items():
        allr = sec["spok"] + sec["private"]
        fmt("section", POINT_TITLE[point], _tot(allr)); grand += allr
        for r in sec["spok"]:
            fmt("row", r["name"], r)
        if sec["private"]:
            fmt("sub", "Частный сектор в том числе:", _tot(sec["private"]))
            for r in sec["private"]:
                fmt("row", r["name"], r)
    fmt("total", "ИТОГО по ООО «Тазовские олени»", _tot(grand))
    rows.append(("gap",) + ("",) * 9)
    if agg["spk"]:
        fmt("section", "СПК «Тазовский»: убойный комплекс п.Тазовский (бригады)", _tot(agg["spk"]))
        for r in agg["spk"]:
            fmt("row", r["name"], r)
        fmt("total", "ИТОГО по СПК «Тазовский»", _tot(agg["spk"]))
    return rows


def preview_html(records, baseline=None):
    agg = aggregate(records)
    f0, f1 = (lambda v: f"{v:,.0f}".replace(",", " ")), (lambda v: f"{v:,.2f}".replace(",", " "))
    st = {"section": "background:#f1e6e2;font-weight:bold", "sub": "font-weight:bold",
          "total": "background:#e8e8e8;font-weight:bold", "label": "font-weight:bold;text-align:center", "row": "", "gap": ""}
    body = ""
    for lvl, name, *v in preview_rows(agg, baseline):
        if lvl == "gap":
            body += "<tr><td colspan='9' style='border:0'>&nbsp;</td></tr>"; continue
        if lvl == "label":
            body += f"<tr style='{st[lvl]}'><td colspan='9'>{html.escape(name)}</td></tr>"; continue
        pad = "padding-left:24px" if lvl == "row" else ""
        cells = "".join(f"<td style='text-align:right'>{(f0 if i % 2 == 0 else f1)(x)}</td>" for i, x in enumerate(v))
        body += f"<tr style='{st[lvl]}'><td style='{pad}'>{html.escape(name)}</td>{cells}</tr>"
    head = ("<tr><th rowspan=2>Поставщик</th><th colspan=2>Свободная реализация</th><th colspan=2>Переработка</th>"
            "<th colspan=2>Итого</th><th colspan=2>Утиль</th></tr>"
            "<tr><th>голов</th><th>кг</th><th>голов</th><th>кг</th><th>голов</th><th>кг</th><th>голов</th><th>кг</th></tr>")
    return f"<table>{head}{body}</table>"


_thin = Side(style="thin")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
FILL_SECTION = PatternFill("solid", fgColor="D8D8D8")   # серый фон строки убойника
FILL_SUB = PatternFill("solid", fgColor="B8CCE4")       # голубой фон строки «в том числе»


def _put(ws, r, name, t, lvl, num=None):
    """t - словарь строки или список из 6 чисел. Итого (G:H) - формулы, утиль в них не входит."""
    ws.cell(r, 1, num)
    ws.cell(r, 2, name)
    vals = [t["fh"], t["fk"], t["ph"], t["pk"], t["uh"], t["uk"]] if isinstance(t, dict) else _vals(t)
    for col, v in zip(VAL_COLS, vals):
        ws.cell(r, col, v)
    ws.cell(r, 7, f"=C{r}+E{r}")
    ws.cell(r, 8, f"=D{r}+F{r}")
    bold = lvl in ("section", "sub", "total")
    fill = FILL_SECTION if lvl == "section" else FILL_SUB if lvl == "sub" else PatternFill()
    for c in range(1, LAST_COL + 1):
        cell = ws.cell(r, c)
        cell.border = BORDER
        cell.fill = copy(fill)
        cell.font = Font(name="Times New Roman", size=11, bold=bold)
        cell.number_format = "#,##0" if c in (3, 5, 7, 9) else "#,##0.00" if c > 2 else "General"
        if c == 1:
            cell.alignment = Alignment(horizontal="center", vertical="center" if lvl in ("section", "sub") else None)
        elif c == 2:
            cell.alignment = Alignment(horizontal="left", vertical="center" if lvl in ("section", "sub") else None,
                                       indent=2 if lvl == "row" else 0, wrap_text=True)
        else:
            cell.alignment = Alignment(horizontal="center", vertical="center" if lvl in ("section", "sub") else "top")


def _sum_formula(ws, r, col, rows):
    L = openpyxl.utils.get_column_letter(col)
    ws.cell(r, col, "=" + "+".join(f"{L}{x}" for x in rows) if rows else 0)


def _fill_section_totals(ws, r, children):
    for col in VAL_COLS:
        _sum_formula(ws, r, col, children)


def _clear(ws, first):
    """Очищает значения и оформление строк, чтобы стили шаблона не «переезжали» на другие строки."""
    for rng in list(ws.merged_cells.ranges):
        if rng.min_row >= first:
            ws.unmerge_cells(str(rng))
    for r in range(first, ws.max_row + 1):
        for c in range(1, LAST_COL + 1):
            cell = ws.cell(r, c)
            cell.value = None
            cell.border = Border()
            cell.fill = PatternFill()
            cell.font = Font(name="Times New Roman", size=11)
            cell.alignment = Alignment()
        ws.row_dimensions[r].height = None


def _util_header(ws):
    """Шапка колонок «Утиль» (I:J) по образцу «Итого заготовлено мяса» (G:H)."""
    for src, dst in (("G7", "I7"), ("H7", "J7"), ("G8", "I8"), ("H8", "J8")):
        ws[dst]._style = copy(ws[src]._style)
    ws["I7"], ws["I8"], ws["J8"] = "Утиль", "голов", "убойный вес, кг"
    if "I7:J7" not in [str(m) for m in ws.merged_cells.ranges]:
        ws.merge_cells("I7:J7")
    for L, src in (("I", "G"), ("J", "H")):
        w = ws.column_dimensions[src].width
        ws.column_dimensions[L].width = w if w else 16


def _separator(ws, r, text, first_col=1):
    ws.cell(r, first_col, text)
    ws.merge_cells(start_row=r, start_column=first_col, end_row=r, end_column=LAST_COL)
    ws.cell(r, first_col).font = Font(name="Times New Roman", size=11, bold=True)
    ws.cell(r, first_col).alignment = Alignment(horizontal="center")


def build_workbook(records, report_date, baseline=None, template=TEMPLATE):
    """Листы «ООО {год}» и «СПК {год}». baseline - блок января (см. load_baseline); лист «С января по ноябрь» не выводится."""
    agg = aggregate(records)
    wb = openpyxl.load_workbook(template)
    if FROZEN_SHEET in wb.sheetnames:
        del wb[FROZEN_SHEET]
    d, year = report_date.strftime("%d.%m.%Y"), report_date.year

    ws = wb[SHEET_OOO]
    ws.title = f"ООО {year}"
    _clear(ws, 9); _util_header(ws)
    ws["A4"] = f"по состоянию на ____________{d}______________"
    r, top, n = 9, [], 0
    jan = _jan_sections(baseline)
    if jan:
        _separator(ws, r, "С ЯНВАРЯ ПО НОЯБРЬ"); r += 1
    for _, title, kids in jan:
        n += 1; sr = r; r += 1
        _put(ws, sr, title, [0] * 6, "section", n)
        rows_ = []
        for t, v in kids:
            _put(ws, r, t, v, "row"); rows_.append(r); r += 1
        _fill_section_totals(ws, sr, rows_); top.append(sr)
    if jan:
        _separator(ws, r, "С НОЯБРЯ"); r += 1
    n = 0
    for point, sec in agg["ooo"].items():
        n += 1; sr = r; r += 1
        _put(ws, sr, POINT_TITLE[point], [0] * 6, "section", n)
        kids = []
        for x in sec["spok"]:
            _put(ws, r, x["name"], x, "row"); kids.append(r); r += 1
        if sec["private"]:
            pr = r; r += 1; persons = []
            for x in sec["private"]:
                _put(ws, r, x["name"], x, "row"); persons.append(r); r += 1
            _put(ws, pr, "Частный сектор в том числе:", [0] * 6, "sub")
            _fill_section_totals(ws, pr, persons); kids.append(pr)
        _fill_section_totals(ws, sr, kids); top.append(sr)
    tr = r
    _put(ws, tr, "Итого:", [0] * 6, "total")
    _fill_section_totals(ws, tr, top)
    ws.cell(tr + 3, 2, "Главный ветеринарный врач"); ws.cell(tr + 3, 4, SIGN_NAME)

    ws = wb[SHEET_SPK]
    ws.title = f"СПК {year}"
    _clear(ws, 9); _util_header(ws)
    ws["A4"] = f"по состоянию на ____________{d}______________"
    jan_priv = load_baseline_spk(year).get("private") if baseline else None
    sr = 9
    _put(ws, sr, "Убойный комплекс п.Тазовский", [0] * 6, "section")
    r, top = sr + 1, []
    if jan_priv:
        _separator(ws, r, "С ЯНВАРЯ ПО НОЯБРЬ", first_col=2); r += 1
        _put(ws, r, "Частный сектор:", jan_priv, "sub", 1); top.append(r); r += 1
        _separator(ws, r, "С НОЯБРЯ", first_col=2); r += 1
    hr = r
    _put(ws, hr, "Собственное стадо, в том числе:", [0] * 6, "sub", None if jan_priv else 1)
    top.append(hr); r += 1
    kids = []
    for x in agg["spk"]:
        _put(ws, r, x["name"], x, "row"); kids.append(r); r += 1
    _fill_section_totals(ws, hr, kids)
    _fill_section_totals(ws, sr, top)
    _put(ws, r, "Итого:", [0] * 6, "total")
    _fill_section_totals(ws, r, [sr])
    ws.cell(r + 3, 2, "Главный ветеринарный врач"); ws.cell(r + 3, 4, SIGN_NAME)
    return wb


def build_xlsx_bytes(records, report_date, baseline=None):
    buf = io.BytesIO()
    build_workbook(records, report_date, baseline).save(buf)
    return buf.getvalue()
