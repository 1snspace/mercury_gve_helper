"""Автозаполнение бирок и весов оленей из описи для страницы Меркурия (сервисная часть).

Перенесено из gve_helper (service/app.py): расчёт весов по акту, список групп описи, животные группы, отметки «заполнено».
Отличия: данные берутся из загруженных описей (inventory_store), а параметры расчёта читаются из «Правил» (gve_rules.autofill_params):
базовый вес телёнка, самки и самца, случайный разброс, возраст телёнка, порог предупреждения.
Расчёт скопирован как есть: у каждого животного базовый вес по категории и случайный разброс, затем всё масштабируется под вес по акту,
округляется до целых, а остаток раздаётся по килограмму, начиная с самых тяжёлых категорий. Диапазоны весов только справочные.
Если у животного не указан возраст, расчёт останавливается с ошибкой (иначе оно считалось бы телёнком).
Подключение: gve.py (router.include_router).
"""
import random
import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import gve_rules, inventory_store

router = APIRouter()
MAX_STEPS = 100000      # защита от бесконечного цикла при раздаче остатка


def parse_age_months(age):
    """«1 год 3 мес» -> 15; пусто или не распознано -> 0."""
    if not age:
        return 0
    text = str(age).lower().replace(",", ".")
    years = re.search(r"(\d+(?:\.\d+)?)\s*(?:год|года|лет|г\.)", text)
    months = re.search(r"(\d+(?:\.\d+)?)\s*(?:мес|месяц|месяцев|м\.)", text)
    total = 0
    if years:
        total += float(years.group(1)) * 12
    if months:
        total += float(months.group(1))
    return total


def category(sex, age_months, calf_max_months):
    """calf / male / female: телёнок по возрасту, остальные по полу."""
    if age_months <= calf_max_months:
        return "calf"
    return "male" if (sex or "").strip().lower() == "м" else "female"


def calculate_weights(animals, total_weight, params=None, rng=random):
    """Веса животных (список целых кг в порядке animals) так, чтобы их сумма равнялась весу по акту."""
    params = params or gve_rules.autofill_params()
    if not animals:
        raise ValueError("В группе нет животных")
    if total_weight <= 0:
        raise ValueError("Вес по акту должен быть больше нуля")
    missing = [str(a.get("row_number", i + 1)) for i, a in enumerate(animals) if not str(a.get("age") or "").strip()]
    if missing:
        raise ValueError("Не указан возраст у животных (строки описи: " + ", ".join(missing) + "). Исправьте опись и загрузите её заново")
    total = int(round(total_weight))
    base_weights = params["weights"]
    spread = float(params["spread_percent"]) / 100
    calf_max = float(params["calf_max_months"])
    count = len(animals)
    base_sum = sum(base_weights.values())

    items = []
    for index, animal in enumerate(animals):
        cat = category(animal.get("sex"), parse_age_months(animal.get("age")), calf_max)
        base = base_weights[cat]
        desired = total * base / count / (base_sum / count)
        weight = desired * (1 + rng.uniform(-spread, spread))
        items.append({"index": index, "category": cat, "base": base, "weight": weight})

    current_total = sum(item["weight"] for item in items)
    if current_total <= 0:
        raise ValueError("Не удалось рассчитать веса животных")
    coefficient = total / current_total
    weights = {item["index"]: int(round(item["weight"] * coefficient)) for item in items}

    difference = total - sum(weights.values())
    ordered = sorted(items, key=lambda item: item["base"], reverse=True)
    step = 1 if difference > 0 else -1
    index = steps = 0
    while difference != 0 and ordered and steps < MAX_STEPS:
        item = ordered[index % len(ordered)]
        new_weight = weights[item["index"]] + step
        if new_weight >= 1:
            weights[item["index"]] = new_weight
            difference -= step
        index += 1
        steps += 1
    return [weights[i] for i in range(count)]


def weight_report(weights, total_weight, params=None):
    params = params or gve_rules.autofill_params()
    calculated = sum(weights)
    deviation = round((calculated - total_weight) / total_weight * 100, 2) if total_weight else 0
    return {"total_weight_by_act": total_weight, "calculated_total_weight": calculated, "deviation_percent": deviation,
            "warning": abs(deviation) > float(params["deviation_warn_percent"])}


def group_info(inv, index):
    group = inv["groups"][index]
    animals = group["animals"]
    return {"id": f"{inv['id']}:{index}", "inventory_id": inv["id"], "group_index": index, "point": inv["point"],
            "point_name": inv["point_name"], "date": inv["date"], "sheet_name": group["sheet_name"], "owner": group["owner"],
            "inventory_date": group["inventory_date"], "page_count": group["page_count"], "animal_count": len(animals),
            "male_count": sum(a["sex"] == "м" for a in animals), "female_count": sum(a["sex"] == "ж" for a in animals),
            "total_weight": round(sum(a.get("weight") or 0 for a in animals), 2),
            "filled_count": sum(1 for a in animals if a.get("filled"))}


def list_groups(point=""):
    out = []
    for summary in inventory_store.list_inventories():
        if point and summary["point"] != point:
            continue
        inv = inventory_store.get_inventory(summary["id"])
        out += [group_info(inv, i) for i in range(len(inv["groups"]))]
    return out


def _group(inv_id, group_index):
    inv = inventory_store.get_inventory(int(inv_id))
    if not inv:
        raise KeyError("Опись не найдена")
    if not 0 <= int(group_index) < len(inv["groups"]):
        raise KeyError("Группа не найдена")
    return inv, int(group_index)


def group_animals(inv_id, group_index):
    inv, index = _group(inv_id, group_index)
    return {"group": group_info(inv, index), "animals": inv["groups"][index]["animals"]}


def calculate_for_group(inv_id, group_index, total_weight, rng=random):
    """Рассчитывает веса группы по весу по акту и записывает их в опись."""
    inv, index = _group(inv_id, group_index)
    total = float(str(total_weight).replace(",", "."))
    animals = inv["groups"][index]["animals"]
    weights = calculate_weights(animals, total, rng=rng)
    for animal, weight in zip(animals, weights):
        animal["weight"] = weight
    inventory_store.update_groups(inv["id"], inv["groups"])
    return {"ok": True, "inventory_id": inv["id"], "group_index": index, "animal_count": len(animals),
            "weights": weights, **weight_report(weights, total)}


def set_filled(inv_id, group_index, row_numbers, filled=True):
    """Отметка «заполнено в Меркурии» у животных группы по номерам строк."""
    inv, index = _group(inv_id, group_index)
    wanted = {int(n) for n in row_numbers}
    updated = 0
    for animal in inv["groups"][index]["animals"]:
        if animal["row_number"] in wanted:
            animal["filled"] = bool(filled)
            updated += 1
    inventory_store.update_groups(inv["id"], inv["groups"])
    return {"ok": True, "updated": updated}


def _guard(request):
    return request.headers.get("x-helper") == "1"


def _error(message, code=400):
    return JSONResponse({"ok": False, "error": message}, status_code=code)


@router.get("/api/gve/groups")
def api_groups(point: str = ""):
    return JSONResponse({"ok": True, "groups": list_groups(point)})


@router.get("/api/gve/animals/{inv_id}/{group_index}")
def api_animals(inv_id: int, group_index: int):
    try:
        return JSONResponse({"ok": True, **group_animals(inv_id, group_index)})
    except KeyError as ex:
        return _error(ex.args[0], 404)


@router.post("/api/gve/calculate-weights")
async def api_calculate(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False}, status_code=403)
    try:
        body = await request.json()
        return JSONResponse(calculate_for_group(body["inventory_id"], body["group_index"], body["total_weight"]))
    except KeyError as ex:
        return _error(str(ex.args[0]), 404)
    except (ValueError, TypeError) as ex:
        return _error(str(ex))


@router.post("/api/gve/status")
async def api_status(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False}, status_code=403)
    try:
        body = await request.json()
        return JSONResponse(set_filled(body["inventory_id"], body["group_index"], body.get("row_numbers") or [],
                                       body.get("filled", True)))
    except KeyError as ex:
        return _error(str(ex.args[0]), 404)
    except (ValueError, TypeError) as ex:
        return _error(str(ex))
