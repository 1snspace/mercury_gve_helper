"""Проверка шаблона транзакции (страница «Просмотр шаблона») по выбранному акту и владельцу."""
from .card_rules import (detect_kind, detect_category, detect_point, norm, VOLUME_TOL,
                         FREEZE_MIN, FREEZE_MAX, FREEZE_EXEMPT_KINDS)
from . import act_store

CARCASS_POOL = ["free", "finnoz", "provarka"]
EXPECTED = [("carcass", "free"), ("carcass", "finnoz"), ("carcass", "provarka"), ("carcass", "util"),
            ("trim", None), ("tongue", None), ("heart", None), ("liver", None), ("kidney", None),
            ("valve", None), ("kaltyk", None), ("nonfood_sub", None), ("head", None),
            ("hide", None), ("hide", "util"), ("kamus", None), ("hoof", None), ("waste", None)]
FOOD_KINDS = {"carcass", "trim", "tongue", "heart", "liver", "kidney", "valve", "kaltyk"}
TITLES = {("carcass", "free"): "Туши, свободная реализация", ("carcass", "finnoz"): "Туши, финноз",
          ("carcass", "provarka"): "Туши, проварка", ("carcass", "util"): "Туши, утиль",
          ("trim", None): "Мясная обрезь", ("tongue", None): "Языки", ("heart", None): "Сердце",
          ("liver", None): "Печень", ("kidney", None): "Почки", ("valve", None): "Сердечный клапан",
          ("kaltyk", None): "Калтык", ("nonfood_sub", None): "Субпродукты непищевые", ("head", None): "Головы",
          ("hide", None): "Шкуры", ("hide", "util"): "Шкуры, утиль", ("kamus", None): "Камус",
          ("hoof", None): "Копыта", ("waste", None): "Боенские отходы"}
SHORT = {"free": "овал", "finnoz": "финноз", "provarka": "проварка"}
ORDER = {"error": 0, "warn": 1, "info": 2, "ok": 3}


def _f(v):
    return f"{v:g}"


def _parse(lines):
    res = []
    for ln in lines:
        name = ln.get("name") or ""
        low = norm(name)
        kind = detect_kind(name)
        has_f, has_s = "морож" in low, "свеж" in low
        neutral = kind == "nonfood_sub" and not (has_f or has_s)
        res.append({"name": name, "volume": ln.get("volume"), "unit": (ln.get("unit") or "").lower(),
                    "kind": kind, "cat": detect_category(name, ""), "frozen": has_f, "neutral": neutral})
    return res


def _compare(parsed, frozen, act, has_food, has_nonfood, prefix, aggregate_ok):
    """Сравнивает строки (продукцию или сырьё) с актом. Возвращает (groups, issues, matched)."""
    out = []
    add = lambda lvl, m: out.append({"level": lvl, "message": prefix + m})
    in_scope = lambda kind: has_food if kind in FOOD_KINDS else has_nonfood
    groups, pool, matched = {}, [], set()
    for p in parsed:
        if p["kind"] is None:
            add("warn", f"Не распознана позиция «{p['name']}»")
            continue
        if p["kind"] == "carcass" and p["cat"] != "util":
            pool.append(p)
            continue
        key = (p["kind"], "util" if p["cat"] == "util" and p["kind"] in ("carcass", "hide") else None)
        groups.setdefault(key, []).append(p)

    items = {k: act_store.act_item(act, k[0], k[1], frozen) for k in EXPECTED}
    vol = lambda k: (items[k] or {}).get("volume")

    cands = [("carcass", c) for c in CARCASS_POOL if vol(("carcass", c))] if has_food else []
    for p in sorted(pool, key=lambda x: x["volume"] or 0, reverse=True):
        hit = next((k for k in cands if p["volume"] is not None and abs(p["volume"] - vol(k)) <= VOLUME_TOL), None)
        if hit:
            cands.remove(hit)
            groups.setdefault(hit, []).append(p)
            matched.add(hit)
        else:
            known = ", ".join(SHORT[c] + " " + _f(vol(("carcass", c))) for c in CARCASS_POOL if vol(("carcass", c)))
            add("error", f"«{p['name']}» {_f(p['volume'])} кг: нет такого веса среди туш акта ({known or 'в акте туш нет'})")
    for k in cands:
        add("error", f"В акте есть «{TITLES[k]}» {_f(vol(k))} кг, " + ("в сырье" if prefix else "в шаблоне") + " такой строки нет")

    oks = 0
    for k in EXPECTED:
        if (k[0] == "carcass" and k[1] != "util") or not in_scope(k[0]):
            continue
        ls, ev = groups.get(k, []), vol(k)
        if not ls:
            if ev:
                add("error", f"В акте есть «{TITLES[k]}» {_f(ev)}, " + ("в сырье" if prefix else "в шаблоне") + " такой строки нет")
            continue
        unit = "шт" if k[0] == "kamus" else "кг"
        for p in ls:
            if p["unit"] and not p["unit"].startswith(unit):
                add("error", f"«{p['name']}»: единица «{p['unit']}», ожидается «{unit}»")
        got = round(sum(p["volume"] or 0 for p in ls), 3)
        if ev is None or ev == 0:
            add("info" if k[1] == "util" else "error", f"«{TITLES[k]}»: {_f(got)}, в акте значения нет"
                + (" (утиль могли не взвешивать)" if k[1] == "util" else ""))
        elif abs(got - ev) <= VOLUME_TOL:
            oks += 1
            matched.add(k)
            if not aggregate_ok:
                add("ok", f"{TITLES[k]}: {_f(got)} совпадает с актом")
        else:
            add("error", f"{TITLES[k]}: {_f(got)}, по акту {_f(ev)} (разница {got - ev:+.1f})")
    carcass_ok = sum(1 for c in CARCASS_POOL if vol(("carcass", c)) and ("carcass", c) not in cands) if has_food else 0
    oks += carcass_ok
    if aggregate_ok:
        if oks:
            add("ok", f"совпало с актом (парной вес): позиций {oks}")
    elif carcass_ok:
        add("ok", f"Туши (свободная/финноз/проварка): совпало строк {carcass_ok}")
    return groups, out, matched


def check_template(data):
    out = []
    add = lambda lvl, m: out.append({"level": lvl, "message": m})
    act = act_store.get_act(int(data["actId"]), data.get("actScope")) if data.get("actId") else None
    if not act:
        return {"point": None, "frozen": None, "issues": [{"level": "warn", "message": "Выберите акт для сверки шаблона"}]}
    lines = data.get("lines") or []
    if not lines:
        return {"point": act["point"], "frozen": None, "issues": [{"level": "warn", "message": "В шаблоне нет вырабатываемой продукции"}]}
    point = detect_point(data.get("enterprise"))
    if point and point != act["point"]:
        add("error", f"Выбран акт другого пункта: {act['label']}")

    parsed = _parse(lines)
    counted = [p for p in parsed if not p["neutral"]]
    nfrozen = sum(1 for p in counted if p["frozen"])
    frozen = bool(counted) and nfrozen > len(counted) / 2
    if 0 < nfrozen < len(counted):
        add("warn", "В шаблоне смешаны свежие и замороженные позиции")

    kinds = {p["kind"] for p in parsed if p["kind"]}
    has_food, has_nonfood = bool(kinds & FOOD_KINDS), bool(kinds - FOOD_KINDS)
    if has_food and not has_nonfood:
        add("info", "В шаблоне пищевая часть: непищевая часть акта не сверялась (она в отдельном шаблоне)")
    elif has_nonfood and not has_food:
        add("info", "В шаблоне непищевая часть: пищевая часть акта не сверялась (она в отдельном шаблоне)")

    groups, issues, matched_p = _compare(parsed, frozen, act, has_food, has_nonfood, "", False)
    out += issues

    raw = data.get("raw") or {}
    raw_lines = raw.get("lines") or []
    if frozen and raw_lines:
        rgroups, rissues, matched_r = _compare(_parse(raw_lines), False, act, has_food, has_nonfood, "Сырьё: ", True)
        out += rissues
        for k in EXPECTED:
            if k[0] in FREEZE_EXEMPT_KINDS or k[1] == "util":
                continue
            if k not in matched_p or k not in matched_r:
                continue  # выморозку считаем только там, где и сырьё, и продукция совпали с актом
            r, p = rgroups.get(k), groups.get(k)
            if not r or not p:
                continue
            rs = round(sum(x["volume"] or 0 for x in r), 3)
            ps = round(sum(x["volume"] or 0 for x in p), 3)
            if not rs:
                continue
            pct = (rs - ps) / rs * 100
            if ps > rs + VOLUME_TOL:
                add("error", f"{TITLES[k]}: продукции {_f(ps)} больше, чем сырья {_f(rs)}")
            elif not (FREEZE_MIN <= pct <= FREEZE_MAX):
                add("warn", f"{TITLES[k]}: выморозка {pct:.2f}% (сырьё {_f(rs)} → продукция {_f(ps)}) вне {FREEZE_MIN}–{FREEZE_MAX}%")
            else:
                add("ok", f"{TITLES[k]}: выморозка {pct:.2f}% в норме")
    elif frozen:
        add("info", "Сырьё (свежая продукция) на странице не найдено — выморозка по шаблону не считается")
    else:
        heads, live = raw.get("heads"), raw.get("weight")
        row = act["rows"].get("Северный олень (всего)") or {}
        act_heads = row.get("qty_d") or (act["rows"].get("Головы") or {}).get("qty_d")
        if heads is not None and act_heads:
            if int(heads) == int(act_heads):
                add("ok", f"Сырьё: {int(heads)} голов — как в акте")
            else:
                add("error", f"Сырьё: в шаблоне {int(heads)} голов, по акту {int(act_heads)}")
        elif heads is None:
            add("warn", "Сырьё (число голов) не найдено на странице")
        if heads and live:
            carc = sum(p["volume"] or 0 for p in parsed if p["kind"] == "carcass")
            add("info", f"Живой вес {_f(live)} кг, в среднем {live / heads:.1f} кг на голову; "
                        f"туши {_f(round(carc, 1))} кг = {carc / live * 100:.1f}% живого веса (нормы выхода пока не заданы)")
    out.sort(key=lambda i: ORDER[i["level"]])
    return {"point": act["point"], "frozen": frozen, "issues": out}
