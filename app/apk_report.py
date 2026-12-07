"""Сводный отчёт для АПК: суммы по убойщикам за кампанию (только парное мясо).
Вход - список записей (по одной на акт и владельца):
  {"point": "tazovsky|antipauta|gyda", "owner": "ФИО или «Бригада № 5»", "kind": "private|spok|brigade",
   "free_heads": int, "free_kg": float, "proc_heads": int, "proc_kg": float}
Лист «С января по ноябрь» не меняется никогда: берётся из шаблона как есть."""
import html, io, os, re
from collections import OrderedDict
import openpyxl
from openpyxl.styles import Alignment, Border, Font, Side

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "otchet_apk_shablon.xlsx")
FROZEN_SHEET = "С января по ноябрь"
SHEET_OOO, SHEET_SPK = "ООО С ноября", "СПК С ноября"
POINT_TITLE = OrderedDict([("antipauta", "Убойный комплекс с.Антипаюта"), ("gyda", "Убойный комплекс с.Гыда"),
                           ("tazovsky", "Убойный комплекс п.Тазовский")])
SIGN_NAME = "Альшин С.К."


def _key(s):
    return re.sub(r"\s+", " ", (s or "").replace("ё", "е").replace("Ё", "Е")).strip().casefold()


def _clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def _brigade_key(name):
    """«Бригада № 5, 26.11.2026» и «Бригада №5» - одна бригада."""
    m = re.search(r"бригад\w*\s*(?:№|n|no)?\s*(\d+)", _key(name))
    return ("бригада № " + m.group(1)) if m else _key(name)


def aggregate(records):
    """-> {"ooo": {point: {"spok": [rows], "private": [rows]}}, "spk": [rows]}; без повторов владельцев."""
    acc = OrderedDict()
    for r in records:
        kind = r.get("kind") or "private"
        key = (r["point"], kind, _brigade_key(r["owner"]) if kind == "brigade" else _key(r["owner"]))
        if key not in acc:
            title = ("Бригада № " + key[2].split("№")[-1].strip()) if kind == "brigade" and "№" in key[2] else _clean(r["owner"])
            acc[key] = {"name": title, "fh": 0, "fk": 0.0, "ph": 0, "pk": 0.0}
        a = acc[key]
        a["fh"] += int(r.get("free_heads") or 0); a["fk"] += float(r.get("free_kg") or 0)
        a["ph"] += int(r.get("proc_heads") or 0); a["pk"] += float(r.get("proc_kg") or 0)
    out = {"ooo": OrderedDict(), "spk": []}
    srt = lambda rows: sorted(rows, key=lambda x: _key(x["name"]))
    for (point, kind, _), a in acc.items():
        a["fk"], a["pk"] = round(a["fk"], 2), round(a["pk"], 2)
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


def _tot(rows):
    return {"fh": sum(r["fh"] for r in rows), "fk": round(sum(r["fk"] for r in rows), 2),
            "ph": sum(r["ph"] for r in rows), "pk": round(sum(r["pk"] for r in rows), 2)}


def preview_rows(agg):
    """Строки для предпросмотра: (уровень, название, голов своб., кг своб., голов перер., кг перер., голов всего, кг всего)."""
    rows = []
    fmt = lambda lvl, name, t: rows.append((lvl, name, t["fh"], t["fk"], t["ph"], t["pk"], t["fh"] + t["ph"], round(t["fk"] + t["pk"], 2)))
    grand = []
    for point, sec in agg["ooo"].items():
        allr = sec["spok"] + sec["private"]
        fmt("section", POINT_TITLE[point], _tot(allr)); grand += allr
        for r in sec["spok"]:
            fmt("row", "СПОК: " + r["name"], r)
        if sec["private"]:
            fmt("sub", "Частный сектор в том числе:", _tot(sec["private"]))
            for r in sec["private"]:
                fmt("row", r["name"], r)
    fmt("total", "ИТОГО по ООО «Тазовские олени»", _tot(grand))
    rows.append(("gap",) + ("",) * 7)
    if agg["spk"]:
        fmt("section", "СПК «Тазовский»: убойный комплекс п.Тазовский (бригады)", _tot(agg["spk"]))
        for r in agg["spk"]:
            fmt("row", r["name"], r)
        fmt("total", "ИТОГО по СПК «Тазовский»", _tot(agg["spk"]))
    return rows


def preview_html(records):
    agg = aggregate(records)
    f0, f1 = (lambda v: f"{v:,.0f}".replace(",", " ")), (lambda v: f"{v:,.2f}".replace(",", " "))
    st = {"section": "background:#f1e6e2;font-weight:bold", "sub": "font-weight:bold", "total": "background:#e8e8e8;font-weight:bold",
          "row": "", "gap": ""}
    body = ""
    for lvl, name, *v in preview_rows(agg):
        if lvl == "gap":
            body += "<tr><td colspan='7' style='border:0'>&nbsp;</td></tr>"; continue
        pad = "padding-left:24px" if lvl == "row" else ""
        cells = "".join(f"<td style='text-align:right'>{(f0 if i % 2 == 0 else f1)(x)}</td>" for i, x in enumerate(v))
        body += f"<tr style='{st[lvl]}'><td style='{pad}'>{html.escape(name)}</td>{cells}</tr>"
    head = ("<tr><th rowspan=2>Поставщик</th><th colspan=2>Свободная реализация</th><th colspan=2>Переработка</th>"
            "<th colspan=2>Итого</th></tr><tr><th>голов</th><th>кг</th><th>голов</th><th>кг</th><th>голов</th><th>кг</th></tr>")
    return f"<table>{head}{body}</table>"


_thin = Side(style="thin")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)


def _put(ws, r, name, t, lvl, num=None):
    ws.cell(r, 1, num)
    ws.cell(r, 2, name)
    vals = [t["fh"], t["fk"], t["ph"], t["pk"]] if isinstance(t, dict) else t
    for col, v in zip((3, 4, 5, 6), vals):
        ws.cell(r, col, v)
    ws.cell(r, 7, f"=C{r}+E{r}")
    ws.cell(r, 8, f"=D{r}+F{r}")
    bold = lvl in ("section", "sub", "total")
    for c in range(1, 9):
        cell = ws.cell(r, c)
        cell.border = BORDER
        cell.font = Font(name="Times New Roman", size=11, bold=bold)
        cell.number_format = "#,##0" if c in (3, 5, 7) else "#,##0.00" if c > 2 else "General"
        if c == 2:
            cell.alignment = Alignment(horizontal="left", indent=2 if lvl == "row" else 0, wrap_text=True)


def _sum_formula(ws, r, col, rows):
    L = openpyxl.utils.get_column_letter(col)
    ws.cell(r, col, "=" + "+".join(f"{L}{x}" for x in rows) if rows else 0)


def _fill_section_totals(ws, r, children):
    for col in (3, 4, 5, 6):
        _sum_formula(ws, r, col, children)


def _clear(ws, first):
    for r in range(first, ws.max_row + 1):
        for c in range(1, 10):
            ws.cell(r, c).value = None
            ws.cell(r, c).border = Border()
        ws.row_dimensions[r].height = None


def build_workbook(records, report_date, template=TEMPLATE):
    agg = aggregate(records)
    wb = openpyxl.load_workbook(template)
    d = report_date.strftime("%d.%m.%Y")
    ws = wb[SHEET_OOO]
    _clear(ws, 9)
    ws["A4"] = f"по состоянию на ____________{d}______________"
    r, sec_rows, n = 9, [], 0
    for point, sec in agg["ooo"].items():
        sr = r; sec_rows.append(sr); r += 1
        _put(ws, sr, POINT_TITLE[point], [0, 0, 0, 0], "section")
        kids = []
        for x in sec["spok"]:
            n += 1; _put(ws, r, 'СПОК: ' + x["name"], x, "row", n); kids.append(r); r += 1
        if sec["private"]:
            n += 1; pr = r; r += 1
            persons = []
            for x in sec["private"]:
                _put(ws, r, x["name"], x, "row"); persons.append(r); r += 1
            _put(ws, pr, "Частный сектор в том числе:", [0, 0, 0, 0], "sub", n)
            _fill_section_totals(ws, pr, persons)
            kids.append(pr)
        _fill_section_totals(ws, sr, kids)
    tr = r
    _put(ws, tr, "Итого:", [0, 0, 0, 0], "total")
    _fill_section_totals(ws, tr, sec_rows)
    ws.cell(tr + 3, 2, "Главный ветеринарный врач"); ws.cell(tr + 3, 4, SIGN_NAME)
    ws = wb[SHEET_SPK]
    _clear(ws, 9)
    ws["A4"] = f"по состоянию на ____________{d}______________"
    sr = 9
    _put(ws, sr, "Убойный комплекс п.Тазовский", [0, 0, 0, 0], "section")
    ws.cell(sr + 1, 1, 1); ws.cell(sr + 1, 2, "Собственное стадо, в том числе:")
    r = sr + 2
    kids = []
    for x in agg["spk"]:
        _put(ws, r, x["name"], x, "row"); kids.append(r); r += 1
    _fill_section_totals(ws, sr, kids)
    _put(ws, r, "Итого:", [0, 0, 0, 0], "total")
    _fill_section_totals(ws, r, [sr])
    ws.cell(r + 3, 2, "Главный ветеринарный врач"); ws.cell(r + 3, 4, SIGN_NAME)
    return wb


def build_xlsx_bytes(records, report_date):
    buf = io.BytesIO()
    build_workbook(records, report_date).save(buf)
    return buf.getvalue()
