"""Очередь ВСЭ для расширения (сервисная часть): список актов и очередь позиций по акту убойщика.

По акту берутся только строки с парным весом из перечня ВСЭ (gve_rules.vse_queue) в фиксированном порядке:
овал, финноз, проварка, утиль, язык, сердце, печень, почки, шкуры, камус. К каждой позиции добавлено правило ВСЭ
из «Правил» (показатель, факт, результат, заключение). Пустой факт значит: взять текст из «нормативных значений» формы.
Подключение: gve.py (router.include_router).
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from . import act_store, gve_rules

router = APIRouter()


def acts():
    """Загруженные акты для выбора: id, пункт, дата, название и варианты владельцев."""
    return [{"id": a["id"], "point": a["point"], "date": a["date"], "label": a["label"], "scopes": a["scopes"],
             "default_scope": a["default_scope"]} for a in act_store.list_acts()]


def queue_for_act(act_id, scope=None):
    """Очередь ВСЭ по акту (и владельцу акта). KeyError, если акта нет."""
    act = act_store.get_act(int(act_id), scope or None)
    if not act:
        raise KeyError("Акт не найден")
    items = []
    for item in gve_rules.vse_queue(act["rows"]):
        rule = gve_rules.vse_for(item["key"])
        items.append({**item, "indicator": rule["indicator"], "fact": rule["fact"], "fact_from_norm": not rule["fact"],
                      "result": rule["result"], "conclusion": rule["conclusion"]})
    return {"ok": True, "act": {"id": act["id"], "label": act["label"], "point": act["point"], "date": act["date"],
                              "scope": act["scope"]}, "items": items}


@router.get("/api/gve/vse/acts")
def api_acts():
    return JSONResponse({"ok": True, "acts": acts()})


@router.get("/api/gve/vse/queue/{act_id}")
def api_queue(act_id: int, scope: str = ""):
    try:
        return JSONResponse(queue_for_act(act_id, scope))
    except KeyError as ex:
        return JSONResponse({"ok": False, "error": str(ex.args[0])}, status_code=404)
