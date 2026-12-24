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


def _clean_day(value):
    try:
        return datetime.date.fromisoformat(value).isoformat() if isinstance(value, str) and len(value) == 10 else None
    except ValueError:
        return None


@router.get("/plan", response_class=HTMLResponse)
def plan_page(point: str = "", day: str = "", company: str = ""):
    items = day_plan.plan()                                  # весь сезон: на тысячу позиций уходит около секунды
    day = _clean_day(day) or ""
    sel = day_plan.resolve_selection(items, point, day, company)
    return day_plan.page_html(items, day_plan.build_tree(items), sel, STYLE)


@router.post("/plan/mark")
def plan_mark(point: str = Form(""), day: str = Form(""), owner: str = Form(""), part: str = Form(""), done: str = Form("1"),
              vp: str = Form(""), vc: str = Form("")):
    day = _clean_day(day) or ""
    if day:
        day_plan.mark_item(point, day, owner, part, done == "1")
    back = day_plan.plan_link(vp if vp in day_plan.POINT_ORDER else "", day, vc if vc in day_plan.COMPANY_CODES else "")
    return RedirectResponse(back, status_code=303)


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
