"""Отчёт для научной работы: финнозные туши, бруцеллёзные (проварка) и утиль за весь убойный период.

Два варианта обзора: общий по всем убойникам и по каждому убойнику отдельно. В Excel есть оба сразу, на странице /nauka их можно переключать.
Берутся ВСЕ загруженные акты и все владельцы, независимо от отметки «забиты» (как в отчёте для сверки с бухгалтером).
Источник цифр - строки актов «Оленина, ФИННОЗ», «Оленина, ПРОВАРКА», «Оленина, УТИЛЬ», «Оленина, овал» (если пусто - 1 категория, взрослые + телята),
колонки «кол-во» и «вес парной». Данные января-ноября из data/apk_baseline.json сюда не входят: там нет деления на финноз и проварку.
Доля считается от суммы четырёх категорий (овал + финноз + проварка + утиль).
Отчёты для АПК и для бухгалтера этим модулем не затрагиваются.
"""
import datetime
import html
import io
from collections import OrderedDict

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as CL

from . import act_store, statuses, dashboard

POINT_ORDER = ("antipauta", "gyda", "tazovsky")
POINT_NAME = {"antipauta": "Антипаюта", "gyda": "Гыда", "tazovsky": "Тазовский"}
FINNOZ, PROVARKA = dashboard.PROC
UTIL = dashboard.UTIL
CATS = (("free", "Свободная реализация (овал)"), ("finnoz", "Финнозные туши"),
        ("provarka", "Бруцеллёзные туши (проварка)"), ("util", "Утиль"))
KEYS = tuple(k for k, _ in CATS)
CAT_TITLE = dict(CATS)
SHORT = {"free": "Овал", "finnoz": "Финноз", "provarka": "Проварка", "util": "Утиль"}
SHEET_ALL, SHEET_POINTS, SHEET_DATA = "Общий итог", "По убойникам", "Данные по актам"

FONT = "Calibri"
_thin = Side(style="thin", color="999999")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
F_HEAD = PatternFill("solid", fgColor="F1E6E2")
F_TOT = PatternFill("solid", fgColor="E1E1E1")
F_TITLE = PatternFill("solid", fgColor="7A2A1D")


def fdate(iso):
    if not iso:
        return "—"
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def clean_date(value):
    """Дата из адресной строки: только настоящая ГГГГ-ММ-ДД, всё остальное игнорируется."""
    try:
        return datetime.date.fromisoformat(value).isoformat() if isinstance(value, str) and len(value) == 10 else None
    except ValueError:
        return None


def share(part, total):
    return None if not total else part / total


def point_name(p):
    return POINT_NAME.get(p, p)


def _point_order(points):
    known = [p for p in POINT_ORDER if p in points]
    return known + sorted(p for p in points if p not in POINT_ORDER)


# ------------------------------------------------------------------ данные
def _val(rows, name, key):
    x = (rows.get(name) or {}).get(key)
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else 0


def _empty():
    return {k: {"h": 0, "kg": 0.0} for k in KEYS}


def act_numbers(rows):
    """Головы и килограммы по четырём категориям из строк одного владельца."""
    out = {
        "free": (dashboard.free_val(rows, "qty_d"), dashboard.free_val(rows, "w_d")),
        "finnoz": (_val(rows, FINNOZ, "qty_d"), _val(rows, FINNOZ, "w_d")),
        "provarka": (_val(rows, PROVARKA, "qty_d"), _val(rows, PROVARKA, "w_d")),
        "util": (_val(rows, UTIL, "qty_d"), _val(rows, UTIL, "w_d")),
    }
    return {k: {"h": int(round(h)), "kg": round(kg, 2)} for k, (h, kg) in out.items()}


def collect_acts(since=None, until=None):
    """Один элемент = один загруженный акт; цифры - сумма по владельцам акта (блок «Все владельцы» не дублируется)."""
    out = []
    for a in act_store.list_acts():
        if since and a["date"] < since:
            continue
        if until and a["date"] > until:
            continue
        scopes = a["scopes"]
        real = [s for s in scopes if not statuses.is_total(s["key"])] or scopes
        n = _empty()
        for s in real:
            one = act_numbers(act_store.get_act(a["id"], s["key"])["rows"])
            for k in KEYS:
                n[k]["h"] += one[k]["h"]
                n[k]["kg"] = round(n[k]["kg"] + one[k]["kg"], 2)
        out.append({"id": a["id"], "point": a["point"], "date": a["date"], "filename": a.get("filename") or "", "n": n})
    return out


# ------------------------------------------------------------------ модель
def _add(n, other):
    for k in KEYS:
        n[k]["h"] += other[k]["h"]
        n[k]["kg"] = round(n[k]["kg"] + other[k]["kg"], 2)


def _stats(acts):
    n = _empty()
    for a in acts:
        _add(n, a["n"])
    dates = sorted({a["date"] for a in acts})
    return {"acts": len(acts), "days": len(dates), "first": dates[0] if dates else None, "last": dates[-1] if dates else None,
            "n": n, "total_h": sum(n[k]["h"] for k in KEYS), "total_kg": round(sum(n[k]["kg"] for k in KEYS), 2)}


def build_model(acts):
    """{overall: итоги по всем убойникам, points: {убойник: итоги}, by_date: {убойник: [строки по датам]}, acts: [акты по порядку]}; без обращений к базе."""
    acts = sorted(acts, key=lambda a: (a["date"], a["id"]))
    by_point = {}
    for a in acts:
        by_point.setdefault(a["point"], []).append(a)
    points, by_date = OrderedDict(), OrderedDict()
    for p in _point_order(by_point):
        points[p] = _stats(by_point[p])
        days = OrderedDict()
        for a in by_point[p]:
            d = days.setdefault(a["date"], {"date": a["date"], "acts": 0, "n": _empty()})
            d["acts"] += 1
            _add(d["n"], a["n"])
        by_date[p] = list(days.values())
    order = _point_order(by_point)
    rows = sorted(acts, key=lambda a: (order.index(a["point"]), a["date"], a["id"]))
    return {"overall": _stats(acts), "points": points, "by_date": by_date, "acts": rows}


# ------------------------------------------------------------------ Excel
def _style(ws, r, c1, c2, fill=None, bold=False):
    for c in range(c1, c2 + 1):
        cell = ws.cell(r, c)
        cell.border = BORDER
        cell.font = Font(name=FONT, size=11, bold=bold)
        if fill:
            cell.fill = fill


def _header(ws, r, titles, height=45):
    for c, t in enumerate(titles, 1):
        cell = ws.cell(r, c, t)
        cell.font = Font(name=FONT, size=11, bold=True)
        cell.fill = F_HEAD
        cell.border = BORDER
        cell.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
    ws.row_dimensions[r].height = height


def _title(ws, text, period):
    ws["A1"] = text
    ws["A1"].font = Font(name=FONT, size=14, bold=True)
    ws["A2"] = period
    ws["A2"].font = Font(name=FONT, size=11, italic=True)


def _fmt(ws, r, heads, kgs=(), pct=()):
    for c in heads:
        ws.cell(r, c).number_format = "#,##0"
    for c in kgs:
        ws.cell(r, c).number_format = "#,##0.00"
    for c in pct:
        ws.cell(r, c).number_format = "0.00%"
    for c in (*heads, *kgs, *pct):
        ws.cell(r, c).alignment = Alignment(horizontal="center")


def _sheet_data(wb, model):
    """Одна строка = один акт. Из этого листа считаются итоги, его удобно брать в статистическую программу."""
    ws = wb.create_sheet(SHEET_DATA)
    head = ["Убойник", "Дата", "Файл акта", "Овал, голов", "Овал, кг", "Финноз, голов", "Финноз, кг", "Проварка, голов", "Проварка, кг",
            "Утиль, голов", "Утиль, кг", "Всего, голов", "Всего, кг"]
    _header(ws, 1, head, 32)
    for i, a in enumerate(model["acts"], 2):
        n = a["n"]
        vals = [point_name(a["point"]), datetime.date.fromisoformat(a["date"]), a["filename"]]
        for k in KEYS:
            vals += [n[k]["h"], n[k]["kg"]]
        for c, v in enumerate(vals, 1):
            ws.cell(i, c, v)
        ws.cell(i, 12, f"=D{i}+F{i}+H{i}+J{i}")
        ws.cell(i, 13, f"=E{i}+G{i}+I{i}+K{i}")
        _style(ws, i, 1, 13)
        ws.cell(i, 2).number_format = "DD.MM.YYYY"
        _fmt(ws, i, (4, 6, 8, 10, 12), (5, 7, 9, 11, 13))
    for i, w in enumerate((14, 12, 34, 11, 12, 11, 12, 12, 12, 11, 12, 11, 12), 1):
        ws.column_dimensions[CL(i)].width = w
    ws.freeze_panes = "A2"
    return max(2, len(model["acts"]) + 1)


def _sheet_points(wb, model, period, last):
    ws = wb.create_sheet(SHEET_POINTS, 0)
    _title(ws, "Финноз, бруцеллёз (проварка) и утиль: по каждому убойнику", period)
    head = ["Убойник", "Актов", "Дней убоя", "Первый акт", "Последний акт",
            "Овал, голов", "Финноз, голов", "Проварка, голов", "Утиль, голов", "Всего, голов",
            "Финноз, % голов", "Проварка, % голов", "Утиль, % голов",
            "Овал, кг", "Финноз, кг", "Проварка, кг", "Утиль, кг", "Всего, кг",
            "Финноз, % веса", "Проварка, % веса", "Утиль, % веса"]
    _header(ws, 4, head)
    D = f"'{SHEET_DATA}'!"
    rng = lambda col: f"{D}${col}$2:${col}${last}"
    r = 5
    first = r
    for p, st in model["points"].items():
        ws.cell(r, 1, point_name(p))
        ws.cell(r, 2, f'=COUNTIFS({rng("A")},"{point_name(p)}")')
        ws.cell(r, 3, st["days"])
        ws.cell(r, 4, fdate(st["first"]))
        ws.cell(r, 5, fdate(st["last"]))
        for col, src in zip((6, 7, 8, 9), "DFHJ"):
            ws.cell(r, col, f'=SUMIFS({rng(src)},{rng("A")},"{point_name(p)}")')
        for col, src in zip((14, 15, 16, 17), "EGIK"):
            ws.cell(r, col, f'=SUMIFS({rng(src)},{rng("A")},"{point_name(p)}")')
        _point_formulas(ws, r, st)
        _style(ws, r, 1, 21)
        _fmt(ws, r, (2, 3, 6, 7, 8, 9, 10), (14, 15, 16, 17, 18), (11, 12, 13, 19, 20, 21))
        r += 1
    ov = model["overall"]
    ws.cell(r, 1, "Все убойники")
    ws.cell(r, 2, f"=SUM(B{first}:B{r - 1})" if r > first else 0)
    ws.cell(r, 3, ov["days"])
    ws.cell(r, 4, fdate(ov["first"]))
    ws.cell(r, 5, fdate(ov["last"]))
    for col in (6, 7, 8, 9, 14, 15, 16, 17):
        L = CL(col)
        ws.cell(r, col, f"=SUM({L}{first}:{L}{r - 1})" if r > first else 0)
    _point_formulas(ws, r, ov)
    _style(ws, r, 1, 21, F_TOT, True)
    _fmt(ws, r, (2, 3, 6, 7, 8, 9, 10), (14, 15, 16, 17, 18), (11, 12, 13, 19, 20, 21))
    note = r + 2
    ws.cell(note, 1, "«Дней убоя» в строке «Все убойники» - число дат, на которые есть акт хотя бы одного убойника (не сумма по убойникам). "
                     "Доли считаются от суммы четырёх категорий. Цифры берутся с листа «Данные по актам».")
    ws.cell(note, 1).font = Font(name=FONT, size=10, italic=True)
    for i, w in enumerate((16, 8, 9, 13, 13, 11, 11, 11, 11, 11, 11, 11, 11, 12, 12, 12, 12, 12, 12, 12, 12), 1):
        ws.column_dimensions[CL(i)].width = w
    ws.freeze_panes = "B5"
    return r


def _point_formulas(ws, r, st):
    ws.cell(r, 10, f"=F{r}+G{r}+H{r}+I{r}")
    ws.cell(r, 18, f"=N{r}+O{r}+P{r}+Q{r}")
    if st["total_h"]:
        for col, src in ((11, "G"), (12, "H"), (13, "I")):
            ws.cell(r, col, f"={src}{r}/J{r}")
    if st["total_kg"]:
        for col, src in ((19, "O"), (20, "P"), (21, "Q")):
            ws.cell(r, col, f"={src}{r}/R{r}")


def _sheet_all(wb, model, period, tot_row):
    ws = wb.create_sheet(SHEET_ALL, 0)
    _title(ws, "Финноз, бруцеллёз (проварка) и утиль: общий итог по всем убойникам", period)
    ov = model["overall"]
    ws["A3"] = f"Актов: {ov['acts']} · дней убоя: {ov['days']} · первый акт: {fdate(ov['first'])} · последний акт: {fdate(ov['last'])}"
    ws["A3"].font = Font(name=FONT, size=11)
    _header(ws, 5, ["Категория", "Голов", "Доля от всех голов", "Кг (вес парной)", "Доля от всего веса"], 32)
    P = f"'{SHEET_POINTS}'!"
    cols = {"free": ("F", "N"), "finnoz": ("G", "O"), "provarka": ("H", "P"), "util": ("I", "Q")}
    r = 6
    for k in KEYS:
        ws.cell(r, 1, CAT_TITLE[k])
        ws.cell(r, 2, f"={P}{cols[k][0]}{tot_row}")
        ws.cell(r, 4, f"={P}{cols[k][1]}{tot_row}")
        if ov["total_h"]:
            ws.cell(r, 3, f"=B{r}/B$10")
        if ov["total_kg"]:
            ws.cell(r, 5, f"=D{r}/D$10")
        _style(ws, r, 1, 5)
        _fmt(ws, r, (2,), (4,), (3, 5))
        r += 1
    ws.cell(10, 1, "Всего")
    ws.cell(10, 2, "=SUM(B6:B9)")
    ws.cell(10, 4, "=SUM(D6:D9)")
    _style(ws, 10, 1, 5, F_TOT, True)
    _fmt(ws, 10, (2,), (4,))
    notes = ("Финнозные туши - строка актов «Оленина, ФИННОЗ»; бруцеллёзные - «Оленина, ПРОВАРКА»; утиль - «Оленина, УТИЛЬ»; "
             "свободная реализация - «Оленина, овал» (если пусто - 1 категория, взрослые и телята).",
             "Доля считается от суммы четырёх категорий. В отчёт входят все загруженные акты за выбранный период, независимо от отметки «забиты».",
             "Данные до загрузки актов в программу (январь-ноябрь из отчёта для АПК) сюда не входят: там нет деления на финноз и проварку.")
    for i, t in enumerate(notes):
        ws.cell(12 + i, 1, t).font = Font(name=FONT, size=10, italic=True)
    for i, w in enumerate((36, 13, 18, 18, 18), 1):
        ws.column_dimensions[CL(i)].width = w


def _sheet_point(wb, p, rows):
    ws = wb.create_sheet(point_name(p))
    _title(ws, f"{point_name(p)}: финноз, бруцеллёз (проварка) и утиль по датам", "")
    head = ["Дата", "Актов", "Овал, голов", "Финноз, голов", "Проварка, голов", "Утиль, голов", "Всего, голов",
            "Овал, кг", "Финноз, кг", "Проварка, кг", "Утиль, кг", "Всего, кг"]
    _header(ws, 4, head)
    r = 5
    for d in rows:
        n = d["n"]
        ws.cell(r, 1, datetime.date.fromisoformat(d["date"]))
        ws.cell(r, 1).number_format = "DD.MM.YYYY"
        ws.cell(r, 2, d["acts"])
        for col, k in zip((3, 4, 5, 6), KEYS):
            ws.cell(r, col, n[k]["h"])
        for col, k in zip((8, 9, 10, 11), KEYS):
            ws.cell(r, col, n[k]["kg"])
        ws.cell(r, 7, f"=C{r}+D{r}+E{r}+F{r}")
        ws.cell(r, 12, f"=H{r}+I{r}+J{r}+K{r}")
        _style(ws, r, 1, 12)
        _fmt(ws, r, (2, 3, 4, 5, 6, 7), (8, 9, 10, 11, 12))
        r += 1
    first, tot = 5, r
    ws.cell(tot, 1, "Итого")
    for col in range(2, 13):
        L = CL(col)
        ws.cell(tot, col, f"=SUM({L}{first}:{L}{tot - 1})")
    _style(ws, tot, 1, 12, F_TOT, True)
    _fmt(ws, tot, (2, 3, 4, 5, 6, 7), (8, 9, 10, 11, 12))
    total_h = sum(d["n"][k]["h"] for d in rows for k in KEYS)
    total_kg = sum(d["n"][k]["kg"] for d in rows for k in KEYS)
    ws.cell(tot + 1, 1, "Доля от всех, %")
    if total_h:
        for col in (3, 4, 5, 6):
            ws.cell(tot + 1, col, f"={CL(col)}{tot}/G{tot}")
    if total_kg:
        for col in (8, 9, 10, 11):
            ws.cell(tot + 1, col, f"={CL(col)}{tot}/L{tot}")
    _style(ws, tot + 1, 1, 12, None, True)
    _fmt(ws, tot + 1, (), (), (3, 4, 5, 6, 8, 9, 10, 11))
    for i, w in enumerate((14, 8, 11, 12, 13, 11, 11, 12, 12, 13, 12, 12), 1):
        ws.column_dimensions[CL(i)].width = w
    ws.freeze_panes = "B5"


def build_workbook(model, report_date, period=""):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    last = _sheet_data(wb, model)
    tot_row = _sheet_points(wb, model, period, last)
    _sheet_all(wb, model, period, tot_row)
    for p, rows in model["by_date"].items():
        _sheet_point(wb, p, rows)
    wb.move_sheet(SHEET_DATA, offset=len(wb.sheetnames))
    wb.properties.creator = "Меркурий-помощник"
    wb.properties.title = f"Отчёт для научной работы на {report_date:%d.%m.%Y}"
    return wb


def build_xlsx_bytes(model, report_date, period=""):
    buf = io.BytesIO()
    build_workbook(model, report_date, period).save(buf)
    return buf.getvalue()


def period_text(since, until):
    if since or until:
        return "Период: " + " ".join(p for p in (f"с {fdate(since)}" if since else "", f"по {fdate(until)}" if until else "") if p)
    return "Период: весь убойный период (все загруженные акты)"


# ------------------------------------------------------------------ предпросмотр
VIEWS = (("all", "Общий по всем убойникам"), ("points", "По каждому убойнику отдельно"))


def _f0(v):
    return f"{v:,.0f}".replace(",", " ")


def _f2(v):
    return f"{v:,.2f}".replace(",", " ")


def _pct(part, total):
    s = share(part, total)
    return "—" if s is None else f"{s * 100:.2f} %"


def _table(stats, title):
    n, th, tk = stats["n"], stats["total_h"], stats["total_kg"]
    body = "".join(
        f"<tr><td>{html.escape(CAT_TITLE[k])}</td><td>{_f0(n[k]['h'])}</td><td>{_pct(n[k]['h'], th)}</td>"
        f"<td>{_f2(n[k]['kg'])}</td><td>{_pct(n[k]['kg'], tk)}</td></tr>" for k in KEYS)
    body += (f"<tr style='font-weight:bold;background:#ededed'><td>Всего</td><td>{_f0(th)}</td><td></td><td>{_f2(tk)}</td><td></td></tr>")
    return (f"<h3>{html.escape(title)}</h3><p>Актов: {stats['acts']} · дней убоя: {stats['days']} · "
            f"с {fdate(stats['first'])} по {fdate(stats['last'])}</p>"
            "<table><tr><th>Категория</th><th>Голов</th><th>Доля голов</th><th>Кг</th><th>Доля веса</th></tr>" + body + "</table>")


def preview_html(model, view="all"):
    if not model["acts"]:
        return ""
    if view == "points":
        parts = ["<h2>По каждому убойнику отдельно</h2>"] + [_table(st, point_name(p)) for p, st in model["points"].items()]
    else:
        parts = ["<h2>Общий итог по всем убойникам</h2>", _table(model["overall"], "Все убойники")]
    return "".join(parts)


def page_html(model, since="", until="", view="all", style=""):
    view = view if view in dict(VIEWS) else "all"
    e = html.escape
    q = f"since={e(since)}&until={e(until)}"
    tabs = " · ".join(f"<b>{t}</b>" if v == view else f"<a href='/nauka?{q}&view={v}'>{t}</a>" for v, t in VIEWS)
    form = (f"<form method='get'>с <input type='date' name='since' value='{e(since)}'> по <input type='date' name='until' value='{e(until)}'> "
            f"<input type='hidden' name='view' value='{view}'> <button>Показать</button></form>")
    body = preview_html(model, view) or "<p class='err'>За выбранный период актов нет.</p>"
    return (f"<!doctype html><meta charset='utf-8'><title>Отчёт для научной работы</title>{style}"
            "<p><a href='/admin'>← на главную</a></p><h1>Отчёт для научной работы</h1>" + form +
            "<p>Финнозные и бруцеллёзные (проварка) туши и утиль за убойный период, по всем загруженным актам, независимо от отметки «забиты». "
            "В Excel оба варианта обзора и данные по каждому акту.</p>"
            f"<p>{tabs}</p><p><a href='/nauka.xlsx?{q}'><button>Скачать Excel</button></a></p>{body}")
