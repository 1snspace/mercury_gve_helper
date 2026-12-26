"""Очередь ВСЭ для расширения (сервисная часть): список актов и очередь позиций по акту убойщика.

По акту берутся только строки с парным весом из перечня ВСЭ (gve_rules.vse_queue) в фиксированном порядке:
овал, финноз, проварка, утиль, язык, сердце, печень, почки, шкуры, камус. К каждой позиции добавлено правило ВСЭ
из «Правил» (показатель, факт, результат, заключение). Пустой факт значит: взять текст из «нормативных значений» формы.

К каждой позиции добавлен блок search: по чему искать запись в списке «Вырабатываемая продукция». Числа голов в этом
списке нет, поэтому ищем по объёму (кг, а для камуса штуки), словам в наименовании и маркировке; qty остаётся справочно.
Подключение: gve.py (router.include_router).
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from . import act_store, gve_rules

router = APIRouter()

_NAME = {"carcass_free": "в тушах", "carcass_finnoz": "в тушах", "carcass_provarka": "в тушах", "carcass_util": "в тушах",
         "tongue": "язык", "heart": "сердц", "liver": "печен", "kidney": "почк", "hide": "шкур", "kamus": "камус"}
# Слова в колонке «Маркировка/клеймо» (для туш; у финноза и проварки они одинаковые, различаются они только объёмом).
_MARKING = {"carcass_free": "овальное клеймо", "carcass_finnoz": "обезвреживание",
            "carcass_provarka": "обезвреживание", "carcass_util": "утилизация"}


def search_params(item, act_date):
    """Параметры поиска записи в «Вырабатываемой продукции» для позиции очереди (item из gve_rules.vse_queue).

    volume: вес в кг (для камуса число штук), как в колонке «Объём»; name_has / name_not: слова наименования
    (нижний регистр, без ё); marking: слово маркировки или пусто; made: дата выработки ГГГГ-ММ-ДД (дата акта).
    """
    key = item["key"]
    util = key == "carcass_util"
    kamus = key == "kamus"
    return {"volume": item["qty"] if kamus else item["weight"], "unit": "шт" if kamus else "кг",
            "name_has": [_NAME[key]] + (["утиль"] if util else []),
            "name_not": ["морож"] + ([] if util else ["утиль"]),
            "marking": _MARKING.get(key, ""), "made": act_date}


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
                      "result": rule["result"], "conclusion": rule["conclusion"],
                      "search": search_params(item, act["date"])})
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
