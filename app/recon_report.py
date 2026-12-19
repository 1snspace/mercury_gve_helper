"""Отчёт для сверки с бухгалтером: все акты по датам, убойщики по убойникам, мини-таблицы актов.

В отличие от отчёта для АПК (apk_report.py), сюда входят ВСЕ акты и все владельцы, независимо от отметки «забиты».
Отметка показана отдельной колонкой «В отчёте АПК», чтобы сразу было видно, чем отчёты отличаются.
Отчёт для АПК этим модулем не затрагивается.
"""
import datetime
import html
import io
from collections import OrderedDict

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as CL

from . import act_store, statuses, dashboard, apk_report

POINT_ORDER = ("antipauta", "gyda", "tazovsky")          # порядок как в таблице бухгалтера
POINT_NAME = {"antipauta": "Антипаюта", "gyda": "Гыда", "tazovsky": "Тазовский"}
COMPANY_OOO, COMPANY_SPK = "ООО Тазовские олени", "СПК Тазовский"
WEEKDAYS = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")
KIND_LABEL = {"brigade": "Бригада СПК", "spok": "Мохако (СПОК/КФХ)", "private": "Частный сектор", "total": "Без разбивки по владельцам"}


def fdate(iso, weekday=False):
    y, m, d = iso.split("-")
    s = f"{d}.{m}.{y}"
    if weekday:
        s += ", " + WEEKDAYS[datetime.date(int(y), int(m), int(d)).weekday()]
    return s


def _company(point, owner_type):
    return COMPANY_SPK if point == "tazovsky" and owner_type == "spk" else COMPANY_OOO


def _kind(point, owner_type, name, is_total):
    """Та же логика, что в отчёте для АПК (dashboard.apk_records)."""
    if is_total:
        return "total"
    if point == "tazovsky" and owner_type == "spk":
        return "brigade"
    if dashboard.SPOK_RE.search(name):
        return "spok"
    return "private"


# ------------------------------------------------------------------ данные
def collect_acts(year=None, since=None, until=None):
    """Акты с владельцами. Один элемент = один загруженный акт."""
    marks = {(d["point"], d["day"], o["owner"]): o for d in statuses.days() for o in d["owners"]}
    out = []
    for a in act_store.list_acts():
        if year and not a["date"].startswith(f"{year}-"):
            continue
        if since and a["date"] < since:
            continue
        if until and a["date"] > until:
            continue
        scopes = a["scopes"]
        real = [s for s in scopes if not statuses.is_total(s["key"])] or scopes
        owners = []
        for s in real:
            d = act_store.get_act(a["id"], s["key"])
            title = next((x["title"] for x in d["scopes_list"] if x["key"] == s["key"]), s["label"])
            tot = statuses.is_total(s["key"])
            name = "Все владельцы (акт без разбивки)" if tot else apk_report._clean(title).rstrip(" ,;")
            m = marks.get((a["point"], a["date"], s["key"]), {})
            r = d["rows"]
            owners.append({
                "name": name, "owner_type": s.get("owner_type", ""), "is_total": tot,
                "fh": int(round(dashboard.free_val(r, "qty_d"))), "fk": round(dashboard.free_val(r, "w_d"), 2),
                "ph": int(round(dashboard.proc_val(r, "qty_d"))), "pk": round(dashboard.proc_val(r, "w_d"), 2),
                "uh": int(round(dashboard.util_val(r, "qty_d"))), "uk": round(dashboard.util_val(r, "w_d"), 2),
                "slaughtered": bool(m.get("slaughtered")), "frozen": bool(m.get("frozen"))})
        out.append({"id": a["id"], "point": a["point"], "date": a["date"], "filename": a.get("filename") or "",
                    "uploaded_at": a.get("uploaded_at") or "", "owners": owners})
    return out


def build_model(acts):
    """acts -> {dates: [(date, {point: [строки]})], acts_by_point: {point: [акты]}}; чистая функция, без обращений к базе."""
    by_date = {}
    acts_by_point = {p: [] for p in POINT_ORDER}
    for a in sorted(acts, key=lambda x: (x["date"], x["id"])):
        p = a["point"]
        rows = []
        for o in a["owners"]:
            rows.append({**o, "point": p, "date": a["date"], "act_id": a["id"], "filename": a["filename"],
                         "company": _company(p, o["owner_type"]),
                         "kind": _kind(p, o["owner_type"], o["name"], o["is_total"])})
        by_date.setdefault(a["date"], {}).setdefault(p, []).extend(rows)
        acts_by_point.setdefault(p, []).append({**a, "rows": rows})
    dates = [(d, {p: by_date[d][p] for p in POINT_ORDER if p in by_date[d]}) for d in sorted(by_date)]
    return {"dates": dates, "acts_by_point": {p: v for p, v in acts_by_point.items() if v}}


def act_in_apk(act):
    n = sum(1 for r in act["rows"] if r["slaughtered"])
    return "да" if n == len(act["rows"]) and n else ("частично" if n else "нет")


def act_notes(point, act, same_date):
    notes = []
    if same_date > 1:
        notes.append(f"актов на эту дату: {same_date}")
    if any(r["is_total"] for r in act["rows"]):
        notes.append("нет разбивки по владельцам")
    return "; ".join(notes)


# ------------------------------------------------------------------ Excel
_thin = Side(style="thin")
BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
F_DATE = PatternFill("solid", fgColor="7A2A1D")
F_POINT = PatternFill("solid", fgColor="E8D8D3")
F_SUB = PatternFill("solid", fgColor="EDEDED")
F_TOT = PatternFill("solid", fgColor="D8D8D8")
F_NO = PatternFill("solid", fgColor="FFF2CC")
FONT = "Times New Roman"
HEAD = ("Дата", "Убойник", "Хозяйство", "Убойщик (как в акте)", "Как попадёт в отчёт АПК",
        "Свободная реализация, голов", "Свободная реализация, кг", "Переработка, голов", "Переработка, кг",
        "Итого, голов", "Итого, кг", "Утиль, голов", "Утиль, кг", "В отчёте АПК (забиты)", "Файл акта")
NUMCOLS = {6: "#,##0", 7: "#,##0.00", 8: "#,##0", 9: "#,##0.00", 10: "#,##0", 11: "#,##0.00", 12: "#,##0", 13: "#,##0.00"}
LAST_COL = len(HEAD)


def _style(ws, r, fill=None, bold=False, c1=1, c2=LAST_COL):
    for c in range(c1, c2 + 1):
        cell = ws.cell(r, c)
        cell.border = BORDER
        cell.font = Font(name=FONT, size=11, bold=bold)
        if fill:
            cell.fill = fill
        if c in NUMCOLS:
            cell.number_format = NUMCOLS[c]
            cell.alignment = Alignment(horizontal="center")


def _sum_cols(ws, r, rows_expr):
    """rows_expr: функция col_letter -> формула для колонок F,G,H,I,L,M; J и K - сумма свободной и переработки."""
    for c in (6, 7, 8, 9, 12, 13):
        ws.cell(r, c, rows_expr(CL(c)))
    ws.cell(r, 10, f"=F{r}+H{r}")
    ws.cell(r, 11, f"=G{r}+I{r}")


def _sheet_by_dates(wb, model, title_date, period):
    ws = wb.active
    ws.title = "По датам"
    ws["A1"] = "Отчёт для сверки с бухгалтером: убойщики по датам и убойникам"
    ws["A1"].font = Font(name=FONT, size=13, bold=True)
    ws["A2"] = f"по состоянию на {title_date}. {period}"
    ws["A3"] = ("В отчёт включены все акты и все владельцы. Колонка «В отчёте АПК» показывает отметку «забиты»: "
                "владельцы с «нет» в отчёт для АПК не входят.")
    ws["A3"].font = Font(name=FONT, size=10, italic=True)
    hr = 5
    for c, t in enumerate(HEAD, 1):
        ws.cell(hr, c, t)
    _style(ws, hr, F_POINT, True)
    for c in range(1, LAST_COL + 1):
        ws.cell(hr, c).alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
    ws.row_dimensions[hr].height = 45
    r = hr + 1
    first_owner_row = r
    point_sub = {p: [] for p in POINT_ORDER}
    date_totals = []
    for date, points in model["dates"]:
        ws.cell(r, 1, fdate(date, True))
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=LAST_COL)
        _style(ws, r, F_DATE, True)
        ws.cell(r, 1).font = Font(name=FONT, size=12, bold=True, color="FFFFFF")
        r += 1
        day_sub = []
        for p, rows in points.items():
            n_acts = len({x["act_id"] for x in rows})
            ws.cell(r, 1, f"{POINT_NAME[p]}: актов {n_acts}, убойщиков {len(rows)}")
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=LAST_COL)
            _style(ws, r, F_POINT, True)
            r += 1
            a = r
            for x in rows:
                vals = [fdate(date), POINT_NAME[p], x["company"], x["name"], KIND_LABEL[x["kind"]],
                        x["fh"], x["fk"], x["ph"], x["pk"], None, None, x["uh"], x["uk"],
                        "да" if x["slaughtered"] else "нет", x["filename"]]
                for c, v in enumerate(vals, 1):
                    ws.cell(r, c, v)
                ws.cell(r, 10, f"=F{r}+H{r}")
                ws.cell(r, 11, f"=G{r}+I{r}")
                _style(ws, r, None if x["slaughtered"] else F_NO)
                ws.cell(r, 14).alignment = Alignment(horizontal="center")
                r += 1
            b = r - 1
            ws.cell(r, 4, f"Итого {POINT_NAME[p]} за {fdate(date)}")
            _sum_cols(ws, r, lambda L, a=a, b=b: f"=SUM({L}{a}:{L}{b})")
            _style(ws, r, F_SUB, True)
            point_sub[p].append(r)
            day_sub.append(r)
            r += 1
        ws.cell(r, 4, f"ИТОГО за {fdate(date)}")
        _sum_cols(ws, r, lambda L, rs=tuple(day_sub): "=" + "+".join(f"{L}{x}" for x in rs))
        _style(ws, r, F_TOT, True)
        date_totals.append(r)
        r += 2
    last_owner_row = r
    ws.cell(r, 1, "ИТОГО ЗА ПЕРИОД")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=LAST_COL)
    _style(ws, r, F_DATE, True)
    ws.cell(r, 1).font = Font(name=FONT, size=12, bold=True, color="FFFFFF")
    r += 1
    total_rows = []
    for p in POINT_ORDER:
        if not point_sub[p]:
            continue
        ws.cell(r, 4, f"Всего {POINT_NAME[p]}")
        _sum_cols(ws, r, lambda L, rs=tuple(point_sub[p]): "=" + "+".join(f"{L}{x}" for x in rs))
        _style(ws, r, F_TOT, True)
        total_rows.append(r)
        r += 1
    ws.cell(r, 4, "ВСЕГО")
    _sum_cols(ws, r, lambda L, rs=tuple(total_rows): "=" + "+".join(f"{L}{x}" for x in rs))
    _style(ws, r, F_TOT, True)
    for i, w in enumerate((13, 12, 20, 36, 22, 13, 14, 13, 14, 11, 14, 10, 11, 12, 34), 1):
        ws.column_dimensions[CL(i)].width = w
    ws.freeze_panes = f"E{hr + 1}"
    return ws, (first_owner_row, last_owner_row)


def _sheet_totals(wb, model, rng, baseline=None, baseline_spk=None):
    """Итоги: по актам за период (ООО, СПК, всего) и, если период - весь год, итоги с начала года с учётом января."""
    ws = wb.create_sheet("Итоги")
    a, b = rng
    S = "'По датам'!"
    head = ["Убойник / раздел", "Хозяйство", "Актов", "Убойщиков-дней", "Своб. голов", "Своб. кг", "Перераб. голов", "Перераб. кг",
            "Итого голов", "Итого кг", "Утиль голов", "Утиль кг", "Из них в отчёте АПК: итого голов", "Из них в отчёте АПК: итого кг"]
    ws["A1"] = "Итоги (для сверки с таблицей бухгалтера)"
    ws["A1"].font = Font(name=FONT, size=13, bold=True)
    for c, t in enumerate(head, 1):
        cell = ws.cell(3, c, t)
        cell.font = Font(name=FONT, size=11, bold=True)
        cell.fill = F_POINT
        cell.border = BORDER
        cell.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
    ws.row_dimensions[3].height = 45

    def fmt(r, bold=False, fill=None):
        for c in range(1, 15):
            cell = ws.cell(r, c)
            cell.border = BORDER
            cell.font = Font(name=FONT, size=11, bold=bold)
            if fill:
                cell.fill = fill
            if c >= 5:
                cell.number_format = "#,##0.00" if c in (6, 8, 10, 12, 14) else "#,##0"
            if c >= 3:
                cell.alignment = Alignment(horizontal="center")

    def section(r, text):
        ws.cell(r, 1, text)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14)
        ws.cell(r, 1).font = Font(name=FONT, size=12, bold=True, color="FFFFFF")
        ws.cell(r, 1).fill = F_DATE

    def totals(r, rows):
        for c in range(4, 15):
            ws.cell(r, c, "=" + "+".join(f"{CL(c)}{x}" for x in rows) if rows else 0)
        ws.cell(r, 9, f"=E{r}+G{r}")
        ws.cell(r, 10, f"=F{r}+H{r}")

    def values(r, v):
        fh, fk, ph, pk, uh, uk = (list(v or []) + [0] * 6)[:6]
        for col, x in zip((5, 6, 7, 8, 11, 12), (fh, fk, ph, pk, uh, uk)):
            ws.cell(r, col, x)
        ws.cell(r, 9, f"=E{r}+G{r}")
        ws.cell(r, 10, f"=F{r}+H{r}")
        ws.cell(r, 13, f"=I{r}")
        ws.cell(r, 14, f"=J{r}")

    cnt, acts_by_comp = {}, {COMPANY_OOO: set(), COMPANY_SPK: set()}
    for p, acts in model["acts_by_point"].items():
        for act in acts:
            for comp in {x["company"] for x in act["rows"]}:
                cnt[(p, comp)] = cnt.get((p, comp), 0) + 1
                acts_by_comp[comp].add(act["id"])
    section(4, "По актам за выбранный период")
    r = 5
    comp_rows = {COMPANY_OOO: [], COMPANY_SPK: []}
    for comp in (COMPANY_OOO, COMPANY_SPK):
        for p in POINT_ORDER:
            if (p, comp) not in cnt:
                continue
            crit = f'{S}$B${a}:$B${b},"{POINT_NAME[p]}",{S}$C${a}:$C${b},"{comp}"'
            ws.cell(r, 1, POINT_NAME[p])
            ws.cell(r, 2, comp)
            ws.cell(r, 3, cnt[(p, comp)])
            ws.cell(r, 4, f"=COUNTIFS({crit})")
            for col, src in ((5, "F"), (6, "G"), (7, "H"), (8, "I"), (11, "L"), (12, "M")):
                ws.cell(r, col, f"=SUMIFS({S}${src}${a}:${src}${b},{crit})")
            ws.cell(r, 9, f"=E{r}+G{r}")
            ws.cell(r, 10, f"=F{r}+H{r}")
            for col, src in ((13, "J"), (14, "K")):
                ws.cell(r, col, f'=SUMIFS({S}${src}${a}:${src}${b},{crit},{S}$N${a}:$N${b},"да")')
            fmt(r)
            comp_rows[comp].append(r)
            r += 1
    tot_row = {}
    for comp, title in ((COMPANY_OOO, "ИТОГО ООО"), (COMPANY_SPK, "ИТОГО СПК")):
        ws.cell(r, 1, title)
        ws.cell(r, 2, comp)
        ws.cell(r, 3, len(acts_by_comp[comp]))
        totals(r, comp_rows[comp])
        fmt(r, True, F_SUB)
        tot_row[comp] = r
        r += 1
    ws.cell(r, 1, "ВСЕГО ООО + СПК")
    ws.cell(r, 3, len(acts_by_comp[COMPANY_OOO] | acts_by_comp[COMPANY_SPK]))
    totals(r, [tot_row[COMPANY_OOO], tot_row[COMPANY_SPK]])
    fmt(r, True, F_TOT)
    r += 1
    ws.cell(r, 1, "Акт Тазовского с бригадами и частниками попадает в обе строки (ООО и СПК); в строках «ВСЕГО» каждый акт посчитан один раз.")
    ws.cell(r, 1).font = Font(name=FONT, size=10, italic=True)
    r += 2

    if baseline is not None or baseline_spk:
        section(r, "С начала года: январь-ноябрь (data/apk_baseline.json) + акты за период")
        r += 1
        base_rows = []
        for p in POINT_ORDER:
            sec = (baseline or {}).get(p)
            if not sec:
                continue
            ws.cell(r, 1, POINT_NAME[p])
            ws.cell(r, 2, "ООО, январь-ноябрь")
            values(r, [sum(x) for x in zip(*[(list(sec[k]) + [0] * 6)[:6] for k in ("private", "spok") if k in sec])])
            fmt(r)
            base_rows.append(r)
            r += 1
        ws.cell(r, 1, "Акты за период")
        ws.cell(r, 2, "ООО")
        for c in (5, 6, 7, 8, 11, 12, 13, 14):
            ws.cell(r, c, f"={CL(c)}{tot_row[COMPANY_OOO]}")
        ws.cell(r, 9, f"=E{r}+G{r}")
        ws.cell(r, 10, f"=F{r}+H{r}")
        fmt(r)
        act_ooo = r
        r += 1
        ws.cell(r, 1, "ООО ЗА ГОД")
        ws.cell(r, 2, "для сверки с листом «олени год»")
        totals(r, base_rows + [act_ooo])
        ws.cell(r, 4).value = None
        fmt(r, True, F_SUB)
        year_rows = [r]
        r += 1
        jan_spk = (baseline_spk or {}).get("private")
        spk_parts = []
        if jan_spk:
            ws.cell(r, 1, "Тазовский")
            ws.cell(r, 2, "СПК, январь-ноябрь (частный сектор)")
            values(r, jan_spk)
            fmt(r)
            spk_parts.append(r)
            r += 1
        ws.cell(r, 1, "Акты за период")
        ws.cell(r, 2, "СПК")
        for c in (5, 6, 7, 8, 11, 12, 13, 14):
            ws.cell(r, c, f"={CL(c)}{tot_row[COMPANY_SPK]}")
        ws.cell(r, 9, f"=E{r}+G{r}")
        ws.cell(r, 10, f"=F{r}+H{r}")
        fmt(r)
        spk_parts.append(r)
        r += 1
        ws.cell(r, 1, "СПК ЗА ГОД")
        ws.cell(r, 2, "для сверки с листом «спк год»")
        totals(r, spk_parts)
        ws.cell(r, 4).value = None
        fmt(r, True, F_SUB)
        year_rows.append(r)
        r += 1
        ws.cell(r, 1, "ВСЕГО ЗА ГОД ООО + СПК")
        totals(r, year_rows)
        ws.cell(r, 4).value = None
        fmt(r, True, F_TOT)
        r += 1
        ws.cell(r, 1, "Колонки «в отчёте АПК» для января равны итогу: данные января берутся в отчёт АПК целиком.")
        ws.cell(r, 1).font = Font(name=FONT, size=10, italic=True)
    else:
        ws.cell(r, 1, "Итоги с начала года не показаны: выбран период, а не весь год, или нет данных января (data/apk_baseline.json).")
        ws.cell(r, 1).font = Font(name=FONT, size=10, italic=True)
    for i, w in enumerate((24, 34, 8, 12, 11, 13, 11, 13, 11, 13, 10, 11, 16, 16), 1):
        ws.column_dimensions[CL(i)].width = w


def _sheet_acts(wb, model):
    ws = wb.create_sheet("Акты по убойникам")
    ws["A1"] = "Сколько актов по каждому убойнику и кто в них забивался"
    ws["A1"].font = Font(name=FONT, size=13, bold=True)
    r = 3
    head = ("№", "Дата акта", "Убойщики в акте", "Убойщиков", "Голов (своб. + перераб.)", "Кг (своб. + перераб.)", "В отчёте АПК", "Файл акта", "Примечание")
    for p in POINT_ORDER:
        acts = model["acts_by_point"].get(p)
        if not acts:
            continue
        dates = {}
        for a in acts:
            dates[a["date"]] = dates.get(a["date"], 0) + 1
        ws.cell(r, 1, f"{POINT_NAME[p]}: актов {len(acts)}, дней с убоем {len(dates)}")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(head))
        ws.cell(r, 1).font = Font(name=FONT, size=12, bold=True, color="FFFFFF")
        ws.cell(r, 1).fill = F_DATE
        r += 1
        for c, t in enumerate(head, 1):
            cell = ws.cell(r, c, t)
            cell.font = Font(name=FONT, size=11, bold=True)
            cell.fill = F_POINT
            cell.border = BORDER
            cell.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
        r += 1
        for i, a in enumerate(acts, 1):
            names = ", ".join(x["name"] for x in a["rows"])
            vals = (i, fdate(a["date"], True), names, len(a["rows"]),
                    sum(x["fh"] + x["ph"] for x in a["rows"]), round(sum(x["fk"] + x["pk"] for x in a["rows"]), 2),
                    act_in_apk(a), a["filename"], act_notes(p, a, dates[a["date"]]))
            for c, v in enumerate(vals, 1):
                cell = ws.cell(r, c, v)
                cell.border = BORDER
                cell.font = Font(name=FONT, size=11)
                cell.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left" if c in (3, 8, 9) else "center")
            ws.cell(r, 5).number_format = "#,##0"
            ws.cell(r, 6).number_format = "#,##0.00"
            if vals[6] != "да" or vals[8]:
                for c in range(1, len(head) + 1):
                    ws.cell(r, c).fill = F_NO
            r += 1
        r += 1
    for i, w in enumerate((5, 16, 70, 10, 14, 14, 12, 34, 30), 1):
        ws.column_dimensions[CL(i)].width = w


def build_workbook(model, report_date, period="", baseline=None, baseline_spk=None):
    wb = openpyxl.Workbook()
    _, rng = _sheet_by_dates(wb, model, report_date.strftime("%d.%m.%Y"), period)
    _sheet_totals(wb, model, rng, baseline, baseline_spk)
    _sheet_acts(wb, model)
    return wb


def build_xlsx_bytes(model, report_date, period="", baseline=None, baseline_spk=None):
    buf = io.BytesIO()
    build_workbook(model, report_date, period, baseline, baseline_spk).save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ предпросмотр
def preview_html(model):
    e = html.escape
    f0 = lambda v: f"{v:,.0f}".replace(",", " ")
    f2 = lambda v: f"{v:,.2f}".replace(",", " ")
    out = []
    out.append("<h2>Сколько актов по убойникам</h2>")
    for p in POINT_ORDER:
        acts = model["acts_by_point"].get(p)
        if not acts:
            continue
        dates = {}
        for a in acts:
            dates[a["date"]] = dates.get(a["date"], 0) + 1
        rows = ""
        for i, a in enumerate(acts, 1):
            flag = " class='n'" if (act_in_apk(a) != "да" or act_notes(p, a, dates[a["date"]])) else ""
            rows += (f"<tr{flag}><td>{i}</td><td>{fdate(a['date'], True)}</td><td>{e(', '.join(x['name'] for x in a['rows']))}</td>"
                     f"<td>{len(a['rows'])}</td><td>{f0(sum(x['fh'] + x['ph'] for x in a['rows']))}</td>"
                     f"<td>{f2(sum(x['fk'] + x['pk'] for x in a['rows']))}</td><td>{act_in_apk(a)}</td>"
                     f"<td>{e(act_notes(p, a, dates[a['date']]))}</td></tr>")
        out.append(f"<h3>{POINT_NAME[p]}: актов {len(acts)}, дней с убоем {len(dates)}</h3>"
                   "<table><tr><th>№</th><th>Дата акта</th><th>Убойщики в акте</th><th>Убойщиков</th><th>Голов</th><th>Кг</th>"
                   f"<th>В отчёте АПК</th><th>Примечание</th></tr>{rows}</table>")
    out.append("<h2>Убойщики по датам</h2>")
    for date, points in model["dates"]:
        out.append(f"<h3>{fdate(date, True)}</h3>")
        for p, rows in points.items():
            body = ""
            for x in rows:
                cls = "" if x["slaughtered"] else " class='n'"
                mark = "да" if x["slaughtered"] else "нет"
                body += (f"<tr{cls}><td>{e(x['name'])}</td><td>{e(x['company'])}</td><td>{KIND_LABEL[x['kind']]}</td>"
                         f"<td>{x['fh']}</td><td>{f2(x['fk'])}</td><td>{x['ph']}</td><td>{f2(x['pk'])}</td>"
                         f"<td>{x['uh']}</td><td>{f2(x['uk'])}</td><td>{mark}</td></tr>")
            tot = [sum(x[k] for x in rows) for k in ("fh", "fk", "ph", "pk", "uh", "uk")]
            body += (f"<tr style='font-weight:bold;background:#ededed'><td colspan=3>Итого {POINT_NAME[p]}</td><td>{f0(tot[0])}</td><td>{f2(tot[1])}</td>"
                     f"<td>{f0(tot[2])}</td><td>{f2(tot[3])}</td><td>{f0(tot[4])}</td><td>{f2(tot[5])}</td><td></td></tr>")
            out.append(f"<h4>{POINT_NAME[p]}: актов {len({x['act_id'] for x in rows})}, убойщиков {len(rows)}</h4>"
                       "<table><tr><th>Убойщик</th><th>Хозяйство</th><th>В отчёте АПК как</th><th>Своб. голов</th><th>Своб. кг</th>"
                       f"<th>Перераб. голов</th><th>Перераб. кг</th><th>Утиль голов</th><th>Утиль кг</th><th>Забиты</th></tr>{body}</table>")
    return "".join(out)
