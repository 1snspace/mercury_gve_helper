"""Страница /nauka и выгрузка /nauka.xlsx: отчёт для научной работы (финноз, бруцеллёз (проварка), утиль).

Подключение в ext_api.py (рядом с остальными роутерами):
    from .science import router as science_router
    app.include_router(science_router)
Кнопка на главной странице добавляется в home.py (см. add_science_patch.py).
"""
import datetime
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, Response

from . import science_report
from .home import STYLE

router = APIRouter()
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _model(since, until):
    s, u = science_report.clean_date(since), science_report.clean_date(until)
    return s, u, science_report.build_model(science_report.collect_acts(s, u))


@router.get("/nauka", response_class=HTMLResponse)
def nauka_preview(since: str = "", until: str = "", view: str = "all"):
    s, u, model = _model(since, until)
    return science_report.page_html(model, s or "", u or "", view, STYLE)


@router.get("/nauka.xlsx")
def nauka_download(since: str = "", until: str = ""):
    s, u, model = _model(since, until)
    today = datetime.date.today()
    data = science_report.build_xlsx_bytes(model, today, science_report.period_text(s, u))
    name = quote(f"otchet-dlia-nauchnoi-raboty-{today:%d.%m.%Y}.xlsx")
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})
