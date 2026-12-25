"""Страница /plan (план дня) и связь с расширением: /api/plan_done, /api/plan.

Подключение в ext_api.py (рядом с остальными роутерами):
    from .plan import router as plan_router
    app.include_router(plan_router)
Кнопка на главной странице и маршрут расширения добавляются скриптом add_plan_patch.py.
"""
import datetime

from fastapi import APIRouter, Form, Request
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
def plan_page(point: str = "", day: str = "", company: str = "", saved: str = ""):
    items = day_plan.plan()                                  # весь сезон: на тысячу позиций уходит около секунды
    day = _clean_day(day) or ""
    sel = day_plan.resolve_selection(items, point, day, company)
    return day_plan.page_html(items, day_plan.build_tree(items), sel, STYLE, day_plan.template_names(), saved == "1",
                              day_plan.queue_payload(items)["run"], saved == "w")


@router.post("/plan/mark")
def plan_mark(point: str = Form(""), day: str = Form(""), owner: str = Form(""), part: str = Form(""), done: str = Form("1"),
              vp: str = Form(""), vc: str = Form("")):
    day = _clean_day(day) or ""
    if day:
        day_plan.mark_item(point, day, owner, part, done == "1")
    back = day_plan.plan_link(vp if vp in day_plan.POINT_ORDER else "", day, vc if vc in day_plan.COMPANY_CODES else "")
    return RedirectResponse(back, status_code=303)


@router.post("/plan/weights")
async def plan_weights_save(request: Request):
    """Сохраняет живой вес животных по владельцам (поля wk = 'убойник|день|владелец' и wv = вес) и возвращает на ту же ветку дерева."""
    form = await request.form()
    day_plan.set_live_weights(day_plan.parse_weight_form(form.getlist("wk"), form.getlist("wv")))
    day = _clean_day(str(form.get("day", ""))) or ""
    back = _back(str(form.get("vp", "")), day, str(form.get("vc", "")))
    return RedirectResponse(back + ("&" if "?" in back else "?") + "saved=w#weights", status_code=303)


@router.post("/plan/run")
def plan_run(point: str = Form(""), day: str = Form(""), mode: str = Form(""), vp: str = Form(""), vc: str = Form("")):
    """Запрос на запуск очереди в Меркурии: убойник, день, режим (зарезка или заморозка) и хозяйство, выбранное в дереве (vc):
    выбрано хозяйство - очередь только из его транзакций, не выбрано - все хозяйства убойника за день."""
    day = _clean_day(day) or ""
    if day:
        day_plan.set_run(point, day, mode, vc if vc in day_plan.COMPANY_CODES else "")
    return RedirectResponse(_back(vp, day, vc), status_code=303)


@router.post("/plan/run/clear")
def plan_run_clear(day: str = Form(""), vp: str = Form(""), vc: str = Form("")):
    day_plan.clear_run()
    return RedirectResponse(_back(vp, _clean_day(day) or "", vc), status_code=303)


def _back(vp, day, vc):
    return day_plan.plan_link(vp if vp in day_plan.POINT_ORDER else "", day, vc if vc in day_plan.COMPANY_CODES else "")


@router.get("/api/plan_queue")
def api_plan_queue():
    """Очередь для расширения (этап 2): запрос на запуск и транзакции, которые ещё не оформлены."""
    return JSONResponse(day_plan.queue_payload())


@router.post("/plan/templates")
async def plan_templates_save(request: Request):
    """Сохраняет названия шаблонов Меркурия (поля t_<убойник>_<хозяйство>_<часть>) и возвращает на ту же ветку дерева."""
    form = await request.form()
    day_plan.set_template_names(day_plan.parse_template_form(form))
    day = _clean_day(str(form.get("day", ""))) or ""
    vp, vc = str(form.get("vp", "")), str(form.get("vc", ""))
    back = day_plan.plan_link(vp if vp in day_plan.POINT_ORDER else "", day, vc if vc in day_plan.COMPANY_CODES else "")
    return RedirectResponse(back + ("&" if "?" in back else "?") + "saved=1#templates", status_code=303)


@router.get("/api/plan_templates")
def api_plan_templates():
    """Названия шаблонов для расширения (этап 2: автопереход к следующей транзакции)."""
    names = day_plan.template_names()
    rows = [{"point": p, "company": c, "part": part, "name": names[(p, c, part)]}
            for p, c in day_plan.TEMPLATE_GROUPS for part in day_plan.PART_KEYS]
    return JSONResponse({"rows_per_page": day_plan.TEMPLATE_ROWS_PER_PAGE, "templates": rows})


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
