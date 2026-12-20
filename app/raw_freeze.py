"""Сырьё для заморозки: что нужно добавить по акту и какие записи журнала подходят."""
import itertools
from .card_rules import detect_kind, detect_category, norm, VOLUME_TOL
from .template_rules import EXPECTED, FOOD_KINDS, TITLES, _parse
from . import act_store


def _fmt_date(act):
    y, m, d = act["date"].split("-")
    return f"{d}.{m}.{y}"


def _is_frozen(parsed):
    counted = [p for p in parsed if not p["neutral"]]
    return bool(counted) and sum(1 for p in counted if p["frozen"]) > len(counted) / 2


def _have(need, raw_parsed):
    """Есть ли уже в сырье транзакции строка под эту потребность."""
    k0, k1 = need["kind"], need["cat"]
    same = [p for p in raw_parsed if p["kind"] == k0 and (p["cat"] == "util") == (k1 == "util")]
    if k0 == "carcass" and k1 != "util":
        return any(p["volume"] is not None and abs(p["volume"] - need["volume"]) <= VOLUME_TOL for p in same)
    total = round(sum(p["volume"] or 0 for p in same), 3)
    return bool(same) and abs(total - need["volume"]) <= VOLUME_TOL


def raw_freeze_plan(data):
    if not data.get("actId"):
        return {"error": "Выберите акт: нажмите значок расширения вверху браузера"}
    act = act_store.get_act(int(data["actId"]), data.get("actScope"))
    if not act:
        return {"error": "Акт не найден"}
    parsed = _parse(data.get("lines") or [])
    if not parsed:
        return {"error": "В шаблоне нет вырабатываемой продукции"}
    if not _is_frozen(parsed):
        return {"frozen": False, "label": act["label"], "needs": []}
    kinds = {p["kind"] for p in parsed if p["kind"]}
    has_food, has_nonfood = bool(kinds & FOOD_KINDS), bool(kinds - FOOD_KINDS)
    raw_parsed = _parse(data.get("rawLines") or [])
    needs = []
    for k in EXPECTED:
        if not (has_food if k[0] in FOOD_KINDS else has_nonfood):
            continue
        item = act_store.act_item(act, k[0], k[1], False)
        vol = (item or {}).get("volume")
        if not vol:
            continue
        need = {"key": f"{k[0]}:{k[1] or ''}", "kind": k[0], "cat": k[1] or "", "title": TITLES[k], "volume": vol,
                "unit": "шт" if k[0] == "kamus" else "кг",
                "perishable": "withoutAnimal" if k[0] == "waste" else "true"}
        need["have"] = _have(need, raw_parsed)
        needs.append(need)
    return {"frozen": True, "label": act["label"], "date": _fmt_date(act), "needs": needs}


NONFOOD_SUB_RAW = "субпродукты оленьи непищевые свежие"


def _row_ok(need, row):
    name = " ".join(norm(row.get("name") or "").split())
    if "морож" in name:  # сырьё для заморозки — только свежая продукция
        return False
    if need["kind"] == "nonfood_sub":
        # «Субпродукты оленьи непищевые» без «свежие» — это замороженная продукция, её не берём
        return name == NONFOOD_SUB_RAW
    rk, rc = detect_kind(row.get("name") or ""), detect_category(row.get("name") or "", "")
    if rk != need["kind"]:
        return False
    if need["kind"] in ("carcass", "hide"):
        if (rc == "util") != (need["cat"] == "util"):
            return False
    if need["kind"] == "carcass" and need["cat"] in ("free", "finnoz", "provarka"):
        oval = "овал" in norm(row.get("stamp") or "")
        if need["cat"] == "free" and row.get("stamp") and not oval:
            return False
        if need["cat"] != "free" and oval:
            return False
    return True


def raw_freeze_match(data):
    act = act_store.get_act(int(data["actId"]), data.get("actScope"))
    need = data["need"]
    date = _fmt_date(act)
    rows = [r for r in (data.get("rows") or []) if r.get("left") is not None and (not r.get("date") or r["date"] == date)]
    cands = [r for r in rows if _row_ok(need, r)]
    vol = need["volume"]
    exact = [r for r in cands if abs(r["left"] - vol) <= VOLUME_TOL]
    if len(exact) == 1:
        return {"picks": [{"id": exact[0]["id"], "left": exact[0]["left"], "take": vol}], "why": "вес совпал с актом"}
    if len(exact) > 1:
        return {"picks": [], "candidates": exact, "why": "несколько записей с таким весом"}
    if need["kind"] == "nonfood_sub":
        for n in (2, 3):
            for combo in itertools.combinations(cands, n):
                if abs(sum(r["left"] for r in combo) - vol) <= VOLUME_TOL:
                    return {"picks": [{"id": r["id"], "left": r["left"], "take": r["left"]} for r in combo],
                            "why": f"{n} записи в сумме дают вес акта"}
    return {"picks": [], "candidates": cands, "why": "записи с нужным весом не найдено" if cands else "подходящих записей за эту дату нет"}
