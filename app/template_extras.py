"""Автоматизация шаблона, этап 1: какие строки вырабатываемой продукции в шаблоне лишние.

Лишняя строка - позиция, для которой в выбранном акте нет значения (например, утильные шкуры или туши-утиль,
когда утиль не взвешивали). Модуль ничего не удаляет: он только готовит список для окна расширения,
а удаляет расширение после подтверждения пользователя.
"""
from . import act_store
from .card_rules import detect_point, VOLUME_TOL
from .template_rules import _parse, EXPECTED, TITLES, CARCASS_POOL, SHORT, FOOD_KINDS


def _f(v):
    return "" if v is None else f"{v:g}"


def find_extras(data):
    """data: {actId, actScope, enterprise, lines:[{name, volume, unit, pk}]} -> {ok, extras, missing, ...} или {error}."""
    act = act_store.get_act(int(data["actId"]), data.get("actScope")) if data.get("actId") else None
    if not act:
        return {"ok": False, "error": "Выберите акт: нажмите значок расширения вверху браузера"}
    lines = data.get("lines") or []
    if not lines:
        return {"ok": False, "error": "В шаблоне нет вырабатываемой продукции"}
    point = detect_point(data.get("enterprise"))
    if point and point != act["point"]:
        return {"ok": False, "error": f"Выбран акт другого пункта: {act['label']}. Строки шаблона не анализировались"}

    parsed = _parse(lines)
    counted = [p for p in parsed if not p["neutral"]]
    nfrozen = sum(1 for p in counted if p["frozen"])
    if 0 < nfrozen < len(counted):
        return {"ok": False, "error": "В шаблоне смешаны свежие и замороженные позиции: автоматически убирать лишнее нельзя"}
    frozen = bool(counted) and nfrozen > len(counted) / 2

    items = {k: act_store.act_item(act, k[0], k[1], frozen) for k in EXPECTED}
    vol = lambda k: (items[k] or {}).get("volume")
    if not any(vol(k) for k in EXPECTED):
        return {"ok": False, "error": "В выбранном акте нет данных по этой продукции: проверьте акт и владельца. Ничего не предлагается к удалению"}

    kinds = {p["kind"] for p in parsed if p["kind"]}
    has_food, has_nonfood = bool(kinds & FOOD_KINDS), bool(kinds - FOOD_KINDS)
    in_scope = lambda kind: has_food if kind in FOOD_KINDS else has_nonfood

    extras, warnings, pool, present = [], [], [], {}
    for i, p in enumerate(parsed):
        if p["kind"] is None:
            warnings.append(f"Не распознана позиция «{p['name']}»: её не трогаю")
            continue
        if p["kind"] == "carcass" and p["cat"] != "util":
            pool.append(i)
            continue
        key = (p["kind"], "util" if p["cat"] == "util" and p["kind"] in ("carcass", "hide") else None)
        present.setdefault(key, []).append(i)
        if not vol(key):
            extras.append({"i": i, "name": p["name"], "volume": p["volume"], "unit": p["unit"], "sure": True,
                           "reason": f"в акте нет значения: «{TITLES[key]}»"})

    for key, idx in present.items():
        if len(idx) > 1 and vol(key):
            warnings.append(f"«{TITLES[key]}» встречается в шаблоне {len(idx)} раза: проверьте, нет ли дубля")

    cands = [c for c in CARCASS_POOL if vol(("carcass", c))]
    avail, unmatched = list(cands), []
    for i in sorted(pool, key=lambda j: parsed[j]["volume"] or 0, reverse=True):
        p = parsed[i]
        hit = next((c for c in avail if p["volume"] is not None and abs(p["volume"] - vol(("carcass", c))) <= VOLUME_TOL), None)
        if hit:
            avail.remove(hit)
        else:
            unmatched.append(i)
    surplus = len(unmatched) - len(avail)
    if surplus > 0:
        known = ", ".join(SHORT[c] + " " + _f(vol(("carcass", c))) for c in cands) or "туш в акте нет"
        for i in sorted(unmatched):
            p = parsed[i]
            extras.append({"i": i, "name": p["name"], "volume": p["volume"], "unit": p["unit"], "sure": False,
                           "reason": f"туш в шаблоне на {surplus} больше, чем в акте ({known}): оставьте нужные, отметьте лишние"})

    missing = []
    for k in EXPECTED:
        if k[0] == "carcass" and k[1] != "util":
            continue
        if vol(k) and k not in present and in_scope(k[0]):
            missing.append(TITLES[k])
    if has_food and len(cands) > len(pool):
        missing.append(f"Туши: в акте категорий {len(cands)}, в шаблоне строк {len(pool)}")

    extras.sort(key=lambda e: e["i"])
    return {"ok": True, "point": act["point"], "frozen": frozen, "label": act["label"], "extras": extras,
            "kept": len(parsed) - len(extras), "missing": missing, "warnings": warnings}
