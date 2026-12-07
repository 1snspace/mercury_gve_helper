"""Блок главной страницы (/admin), список актов, отчёт для АПК."""
import datetime, html
from urllib.parse import quote
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from . import act_store, statuses, dashboard, apk_report

router = APIRouter()
e = html.escape
NAMES = {"tazovsky": "Тазовский", "antipauta": "Антипаюта", "gyda": "Гыда"}
STYLE = ("<style>body{font:15px Arial;margin:24px;max-width:1100px}table{border-collapse:collapse}"
         "td,th{border:1px solid #bbb;padding:4px 8px}th{background:#f1e6e2}.n{color:#b26a00}.err{color:#c62828}"
         "button{cursor:pointer;font:15px Arial;padding:6px 12px}</style>")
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


@router.get("/apk", response_class=HTMLResponse)
def apk_preview():
    recs, skipped = dashboard.apk_records()
    warn = ("<h3 class='n'>Не вошло в отчёт (нет отметки «забиты» или «заморожены»)</h3><ul>"
            + "".join(f"<li>{e(s)}</li>" for s in skipped) + "</ul>") if skipped else ""
    body = apk_report.preview_html(recs) if recs else "<p class='err'>Нет ни одного владельца с отметкой. Отметьте убой в окне помощника.</p>"
    return (f"<!doctype html><meta charset='utf-8'><title>Отчёт для АПК</title>{STYLE}"
            "<p><a href='/admin'>← на главную</a></p><h1>Предпросмотр отчёта для АПК</h1>"
            "<p>Только парное мясо, только владельцы с отметкой убоя. К файлу добавится лист «С января по ноябрь» без изменений.</p>"
            f"{body}<p><a href='/apk.xlsx'><button>Скачать Excel</button></a></p>{warn}")


@router.get("/apk.xlsx")
def apk_download():
    recs, _ = dashboard.apk_records()
    today = datetime.date.today()
    data = apk_report.build_xlsx_bytes(recs, today)
    name = quote(f"otchet-po-uboiu-dlia-APK-{today:%d.%m.%Y}.xlsx")
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})
