"""Блок главной страницы (/admin), список актов, отчёт для АПК и отчёт для сверки с бухгалтером."""
import datetime, html
from urllib.parse import quote
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from . import act_store, statuses, dashboard, apk_report, recon_report

router = APIRouter()
e = html.escape
NAMES = {"tazovsky": "Тазовский", "antipauta": "Антипаюта", "gyda": "Гыда"}
STYLE = ("<style>body{font:15px Arial;margin:24px;max-width:1100px}table{border-collapse:collapse}"
         "td,th{border:1px solid #bbb;padding:4px 8px}th{background:#f1e6e2}.n{color:#b26a00}.err{color:#c62828}"
         "tr.n td{background:#fff7e0}button{cursor:pointer;font:15px Arial;padding:6px 12px}</style>")
fdate = lambda iso: "—" if not iso else "{2}.{1}.{0}".format(*iso.split("-"))
fnum = lambda v, nd=2: "—" if v is None else f"{v:,.{nd}f}".replace(",", " ")

HOME_CSS = ("<style>.hm{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:16px}"
            ".hm-c{background:#fff;border:1px solid #e4e4e7;border-top:4px solid #7a2a1d;border-radius:12px;padding:14px 18px;min-width:260px;flex:1}"
            ".hm-c h2{margin:0 0 8px;font-size:17px;color:#7a2a1d}.hm-big{font-size:22px;font-weight:bold}"
            ".hm-m{color:#71717a}.hm-bar{background:#fff;border:1px solid #e4e4e7;border-radius:12px;padding:12px 16px;margin-bottom:16px}"
            ".hm-bar a.b{display:inline-block;background:#4338ca;color:#fff;text-decoration:none;padding:9px 16px;border-radius:8px;margin-right:12px}</style>")


def _card(p, s):
    if not s["acts"]:
        return f"<div class='hm-c'><h2>{NAMES[p]}</h2><p class='hm-m'>Актов пока нет</p></div>"
    d = s["days"]
    return (f"<div class='hm-c'><h2>{NAMES[p]}</h2><p>Убой с <b>{fdate(s['first_date'])}</b> · дней по актам: {s['acts']}</p>"
            f"<p>Не закрыто: <b>{d['open']}</b><br>Закрыто наполовину: <b>{d['half']}</b><br>"
            f"Закрыто полностью: <b>{d['full']}</b></p>"
            f"<p>Парное (свежее) мясо:<br><span class='hm-big'>{fnum(s['fresh_t'])} т</span></p>"
            f"<p>Заморожено туш и полутуш:<br><span class='hm-big'>{fnum(s['frozen_t'])} т</span></p>"
            f"<p>Выморозка по всем актам:<br><span class='hm-big'>{fnum(s['freeze_pct'])} %</span></p></div>")


def home_block():
    """Верх страницы /admin: карточки убойников и кнопки."""
    cards = "".join(_card(p, s) for p, s in dashboard.home_stats().items())
    return (HOME_CSS + "<p id='homeMsg' class='warn'></p>" + f"<div class='hm'>{cards}</div>"
            "<div class='hm-bar'><a class='b' href='/apk'>Отчёт для АПК</a>"
            "<a class='b' href='/sverka'>Отчёт для сверки с бухгалтером</a>"
            "<a class='b' href='/nauka'>Отчёт для научной работы</a>"
            "<a class='b' href='/plan'>План дня</a>"
            "<a class='b' href='/acts'>Все загруженные акты</a></div>")


@router.get("/api/home")
def api_home():
    return JSONResponse({"html": home_block()})


@router.get("/")
def index(msg: str = ""):
    return RedirectResponse("/admin" + ("?msg=" + quote(msg) if msg else ""), status_code=303)


@router.get("/acts", response_class=HTMLResponse)
def acts_list():
    rows = ""
    for a in act_store.list_acts():
        owners = ", ".join(s["label"] for s in a["scopes"] if not statuses.is_total(s["key"])) or "Все владельцы"
        rows += (f"<tr><td><a href='/act/{a['id']}'>{e(a['label'])}</a></td><td>{e(owners)}</td>"
                 f"<td><form method='post' action='/acts/{a['id']}/delete' onsubmit=\"return confirm('Удалить акт?')\">"
                 "<button>Удалить</button></form></td></tr>")
    return (f"<!doctype html><meta charset='utf-8'><title>Акты</title>{STYLE}<p><a href='/admin'>← на главную</a></p>"
            f"<h1>Загруженные акты</h1><table><tr><th>Акт</th><th>Владельцы</th><th></th></tr>{rows}</table>")


def _year_ctx(year):
    today = datetime.date.today()
    year = year or today.year
    rep_date = today if year == today.year else datetime.date(year, 12, 31)
    return year, rep_date, apk_report.load_baseline(year)


@router.get("/apk", response_class=HTMLResponse)
def apk_preview(year: int = 0):
    year, _, baseline = _year_ctx(year)
    recs, skipped = dashboard.apk_records(year)
    years = sorted(set(dashboard.apk_years()) | {year})
    opts = "".join(f"<option {'selected' if y == year else ''}>{y}</option>" for y in years)
    pick = f"<form method='get'>Отчётный год: <select name='year' onchange='this.form.submit()'>{opts}</select></form>"
    warn = ("<h3 class='n'>Не вошло в отчёт (нет отметки «забиты»)</h3><ul>"
            + "".join(f"<li>{e(s)}</li>" for s in skipped) + "</ul>") if skipped else ""
    body = (apk_report.preview_html(recs, baseline) if (recs or baseline)
            else "<p class='err'>За этот год нет ни одного владельца с отметкой.</p>")
    return (f"<!doctype html><meta charset='utf-8'><title>Отчёт для АПК</title>{STYLE}"
            "<p><a href='/admin'>← на главную</a></p><h1>Предпросмотр отчёта для АПК</h1>" + pick +
            "<p>Нарастающий итог за год: данные января (data/apk_baseline.json) и убойная кампания с ноября. "
            "Только парное мясо, только владельцы с отметкой убоя. Утиль выведен отдельно.</p>"
            f"{body}<p><a href='/apk.xlsx?year={year}'><button>Скачать Excel</button></a></p>{warn}")


@router.get("/apk.xlsx")
def apk_download(year: int = 0):
    year, rep_date, baseline = _year_ctx(year)
    recs, _ = dashboard.apk_records(year)
    data = apk_report.build_xlsx_bytes(recs, rep_date, baseline)
    name = quote(f"otchet-po-uboiu-dlia-APK-{rep_date:%d.%m.%Y}.xlsx")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


# ---------------------------------------------------------------- отчёт для сверки с бухгалтером
def _sverka_period(year, since, until):
    if since or until:
        return "Период: " + (f"с {fdate(since)} " if since else "") + (f"по {fdate(until)}" if until else "")
    return f"Период: {year} год"


@router.get("/sverka", response_class=HTMLResponse)
def sverka_preview(year: int = 0, since: str = "", until: str = ""):
    year, _, _ = _year_ctx(year)
    model = recon_report.build_model(recon_report.collect_acts(year, since or None, until or None))
    years = sorted(set(dashboard.apk_years()) | {year})
    opts = "".join(f"<option {'selected' if y == year else ''}>{y}</option>" for y in years)
    form = (f"<form method='get'>Год: <select name='year'>{opts}</select> "
            f"с <input type='date' name='since' value='{e(since)}'> по <input type='date' name='until' value='{e(until)}'> "
            "<button>Показать</button></form>")
    body = recon_report.preview_html(model) if model["dates"] else "<p class='err'>За выбранный период актов нет.</p>"
    link = f"/sverka.xlsx?year={year}&since={quote(since)}&until={quote(until)}"
    return (f"<!doctype html><meta charset='utf-8'><title>Отчёт для сверки</title>{STYLE}"
            "<p><a href='/admin'>← на главную</a></p><h1>Отчёт для сверки с бухгалтером</h1>" + form +
            "<p>Все акты и все владельцы, независимо от отметки «забиты»: убойщики по датам и убойникам и мини-таблицы актов. "
            "Строки без отметки «забиты» подсвечены, в отчёт для АПК они не входят.</p>"
            f"<p><a href='{link}'><button>Скачать Excel</button></a></p>{body}")


@router.get("/sverka.xlsx")
def sverka_download(year: int = 0, since: str = "", until: str = ""):
    year, rep_date, _ = _year_ctx(year)
    model = recon_report.build_model(recon_report.collect_acts(year, since or None, until or None))
    whole_year = not (since or until)
    base = apk_report.load_baseline(year) if whole_year else None
    base_spk = apk_report.load_baseline_spk(year) if whole_year else None
    data = recon_report.build_xlsx_bytes(model, rep_date, _sverka_period(year, since, until), base, base_spk)
    name = quote(f"otchet-dlia-sverki-s-buhgalterom-{rep_date:%d.%m.%Y}.xlsx")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})
