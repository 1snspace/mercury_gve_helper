"""Очередь ВСЭ для расширения (сервисная часть): список актов, очередь позиций по акту убойщика и поиск записи в списке продукции.

По акту берутся только строки с парным весом из перечня ВСЭ (gve_rules.vse_queue) в фиксированном порядке:
овал, финноз, проварка, утиль, язык, сердце, печень, почки, шкуры, камус. К каждой позиции добавлено правило ВСЭ
из «Правил» (показатель, факт, результат, заключение). Пустой факт значит: взять текст из «нормативных значений» формы.

К каждой позиции добавлен блок search: по чему искать запись в списке «Вырабатываемая продукция». Числа голов в этом
списке нет, поэтому ищем по объёму (кг, а для камуса штуки), словам в наименовании и маркировке; qty остаётся справочно.
Сам поиск по строкам списка, которые присылает расширение, делает gve_match (POST /api/gve/vse/match).
search.page_any: слова, одно из которых должно быть в наименовании продукции на формах ВСЭ. На формах
туши называются «мясо северного оленя на кости свежее», субпродукты — «пищевые мясные
субпродукты северных оленей свежие» (общее имя, поэтому «почки» там не найти).

Кроме того, у позиции есть блок expertise (gve_expertise): решение и предназначение для окна «Заключение по результатам ВСЭ».
Подключение: gve.py (router.include_router).
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import act_store, gve_expertise, gve_match, gve_rules

router = APIRouter()

_NAME = {"carcass_free": "в тушах", "carcass_finnoz": "в тушах", "carcass_provarka": "в тушах", "carcass_util": "в тушах",
         "tongue": "язык", "heart": "сердц", "liver": "печен", "kidney": "почк", "hide": "шкур", "kamus": "камус"}
# Слова наименования продукции на формах ВСЭ (нужно любое из них): туши — «на кости» («мясо северного
# оленя на кости свежее») или «в тушах», субпродукты — «субпродукт», шкуры — «шкур», камус — «шкур» или «камус».
_CARCASS_PAGE = ["на кости", "в тушах"]
_PAGE = {"carcass_free": _CARCASS_PAGE, "carcass_finnoz": _CARCASS_PAGE, "carcass_provarka": _CARCASS_PAGE, "carcass_util": _CARCASS_PAGE,
         "tongue": ["субпродукт"], "heart": ["субпродукт"], "liver": ["субпродукт"], "kidney": ["субпродукт"],
         "hide": ["шкур"], "kamus": ["шкур", "камус"]}
# Слова в колонке «Маркировка/клеймо» (для туш; у финноза и проварки они одинаковые, различаются они только объёмом).
# Для свободной реализации слово не требуется, но обезвреживание и утилизация исключаются.
_MARKING = {"carcass_finnoz": "обезвреживание", "carcass_provarka": "обезвреживание", "carcass_util": "утилизация"}
_MARKING_NOT = {"carcass_free": ["обезвреж", "утилиз"]}


def search_params(item, act_date):
    """Параметры поиска записи в «Вырабатываемой продукции» для позиции очереди (item из gve_rules.vse_queue).

    volume: вес в кг (для камуса число штук), как в колонке «Объём»; name_has / name_not: слова наименования
    (нижний регистр, без ё); marking / marking_not: слова маркировки, которые нужны и которых быть не должно;
    made: дата выработки ГГГГ-ММ-ДД (дата акта); page_any: слова для сверки продукции на формах ВСЭ.
    """
    key = item["key"]
    util = key == "carcass_util"
    kamus = key == "kamus"
    return {"volume": item["qty"] if kamus else item["weight"], "unit": "шт" if kamus else "кг",
            "name_has": [_NAME[key]] + (["утиль"] if util else []),
            "name_not": ["морож"] + ([] if util else ["утиль"]),
            "marking": _MARKING.get(key, ""), "marking_not": _MARKING_NOT.get(key, []), "made": act_date,
            "page_any": list(_PAGE[key])}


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
                      "expertise": gve_expertise.expertise_for(item["key"]),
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


@router.post("/api/gve/vse/match")
async def api_match(request: Request):
    if request.headers.get("x-helper") != "1":
        return JSONResponse({"ok": False}, status_code=403)
    try:
        body = await request.json()
    except ValueError:
        body = None
    code, data = gve_match.apply(body)
    return JSONResponse(data, status_code=code)
