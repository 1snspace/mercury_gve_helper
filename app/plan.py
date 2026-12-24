"""Страница /plan (план дня) и связь с расширением: /api/plan_done, /api/plan.

Подключение в ext_api.py (рядом с остальными роутерами):
    from .plan import router as plan_router
    app.include_router(plan_router)
Кнопка на главной странице и маршрут расширения добавляются скриптом add_plan_patch.py.
"""
import datetime

from fastapi import APIRouter, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from . import day_plan
from .home import STYLE

router = APIRouter()
RECENT_DAYS = 30


def _today():
    return datetime.date.today()


def _clean_day(value):
    try:
        return datetime.date.fromisoformat(value).isoformat() if isinstance(value, str) and len(value) == 10 else None
    except ValueError:
        return None


def _recent():
    since = (_today() - datetime.timedelta(days=RECENT_DAYS)).isoformat()
    items = day_plan.plan(None, since)
    return items, day_plan.days_summary(items)


@router.get("/plan", response_class=HTMLResponse)
def plan_page(day: str = ""):
    items, summary = _recent()
    day = _clean_day(day) or day_plan.default_day(summary)
    if day and day not in {d["day"] for d in summary}:       # день старше окна «последние дни» или без актов
        items = items + day_plan.plan(day)
        summary = day_plan.days_summary(items)
    return day_plan.page_html(items, summary, day, STYLE)


@router.post("/plan/mark")
def plan_mark(point: str = Form(""), day: str = Form(""), owner: str = Form(""), part: str = Form(""), done: str = Form("1")):
    day = _clean_day(day) or ""
    if day:
        day_plan.mark_item(point, day, owner, part, done == "1")
    return RedirectResponse(f"/plan?day={day}", status_code=303)


@router.post("/api/plan_done")
def api_plan_done(data: dict):
    try:
        return day_plan.record_done(data)
    except Exception as ex:
        return {"error": f"Ошибка отметки в плане дня: {type(ex).__name__}: {ex}"}


@router.get("/api/plan")
def api_plan(day: str = ""):
    day = _clean_day(day)
    if not day:
        return JSONResponse({"error": "Нужна дата ГГГГ-ММ-ДД"}, status_code=400)
    return JSONResponse({"day": day, "items": day_plan.plan(day)})
