"""Сводка для главной страницы и данные для отчёта АПК.
Головы и вес берутся из актов, отметки «забиты/заморожены» и состояние дня - из statuses."""
import re
from . import act_store, statuses
from .statuses import is_total

FREE = "Оленина, овал"
PROC = ("Оленина, ФИННОЗ", "Оленина, ПРОВАРКА")
SUB = ("Оленина, 1 категория (взр)", "Оленина, 1 категория (телята)")
NOT_PRODUCT = {"Северный олень (всего)", *SUB}
POINTS = ("tazovsky", "antipauta", "gyda")
UTIL = "Оленина, УТИЛЬ"
SPOK_RE = re.compile(r"м[ао]хако|(?<![а-яёa-z])(?:спок|к\.?\s?ф\.?\s?х\.?)(?![а-яёa-z])", re.I)


def util_val(rows, key):
    return _v(rows, UTIL, key) or 0


def _v(rows, name, key):
    x = (rows.get(name) or {}).get(key)
    return x if isinstance(x, (int, float)) else None


def free_val(rows, key):
    """«Оленина, овал»; если строка пуста - сумма по категориям (взр + телята)."""
    x = _v(rows, FREE, key)
    if x:
        return x
    return sum(_v(rows, n, key) or 0 for n in SUB)


def proc_val(rows, key):
    return sum(_v(rows, n, key) or 0 for n in PROC)


def _person(name):
    """Убирает «КФХ», «ИП» перед ФИО, чтобы один человек не разделялся на две строки."""
    return re.sub(r"^\s*(?:(?:к\.?\s?ф\.?\s?х\.?|ип)\s+)+", "", name, flags=re.I).strip()


def collect(day_list=None):
    """Все владельцы всех актов (без блока «Все владельцы», если есть разбивка) с их отметками."""
    day_list = day_list if day_list is not None else statuses.days()
    marks = {(d["point"], d["day"], o["owner"]): o for d in day_list for o in d["owners"]}
    out = []
    for a in act_store.list_acts():
        scopes = a["scopes"]
        owners = [s for s in scopes if not is_total(s["key"])] or scopes
        for s in owners:
            d = act_store.get_act(a["id"], s["key"])
            title = next((x["title"] for x in d["scopes_list"] if x["key"] == s["key"]), s["label"])
            m = marks.get((a["point"], a["date"], s["key"]), {})
            out.append({"point": a["point"], "date": a["date"], "scope": s["key"], "label": a["label"],
                        "owner": title, "owner_type": s.get("owner_type", ""), "rows": d["rows"],
                        "slaughtered": bool(m.get("slaughtered")), "frozen": bool(m.get("frozen"))})
    return out


def point_stats(items, day_list, point):
    states = [d["state"] for d in day_list if d["point"] == point]
    days = {"open": states.count("open"), "half": states.count("half"), "full": states.count("closed")}
    fresh_kg = sum(
        free_val(i["rows"], "w_d") + proc_val(i["rows"], "w_d")
        for i in items if i["slaughtered"]
    )
    frozen_kg = sum(
        free_val(i["rows"], "w_f") + proc_val(i["rows"], "w_f")
        for i in items if i["frozen"]
    )
    wd = wf = 0.0
    for i in items:
        if not i["frozen"]:
            continue
        rows = i["rows"]
        d, f = free_val(rows, "w_d"), free_val(rows, "w_f")
        if d and f:
            wd += d; wf += f
        for name, r in rows.items():
            if name in NOT_PRODUCT or name == FREE:
                continue
            d, f = r.get("w_d"), r.get("w_f")
            if d and f is not None:
                wd += d; wf += f
    return {"first_date": min((i["date"] for i in items), default=None), "days": days,
            "fresh_t": round(fresh_kg / 1000, 2),
            "frozen_t": round(frozen_kg / 1000, 2),
            "freeze_pct": round((wd - wf) / wd * 100, 2) if wd else None,
            "acts": len({i["date"] for i in items})}


def home_stats():
    day_list = statuses.days()
    items = collect(day_list)
    return {p: point_stats([i for i in items if i["point"] == p], day_list, p) for p in POINTS}


def apk_records(year=None):
    """Только владельцы с отметкой «забиты». year - календарный год актов. -> (records, skipped)"""
    recs, skipped = [], []
    for i in collect():
        if year and not str(i["date"]).startswith(f"{year}-"):
            continue
        if not i["slaughtered"]:
            skipped.append(f"{i['label']} · {i['owner']}")
            continue
        if is_total(i["scope"]):
            skipped.append(f"{i['label']} · нет разбивки по владельцам")
            continue
        name = i["owner"]
        if i["point"] == "tazovsky" and i["owner_type"] == "spk":
            kind = "brigade"
        elif SPOK_RE.search(name):
            kind, name = "spok", "Мохако"      # КФХ, СПОК и Мохако - одной строкой
        else:
            kind, name = "private", _person(name)
        r = i["rows"]
        recs.append({"point": i["point"], "owner": name, "kind": kind, "date": i["date"],
                     "free_heads": int(round(free_val(r, "qty_d"))), "free_kg": free_val(r, "w_d"),
                     "proc_heads": int(round(proc_val(r, "qty_d"))), "proc_kg": proc_val(r, "w_d"),
                     "util_heads": int(round(util_val(r, "qty_d"))), "util_kg": util_val(r, "w_d")})
    return recs, skipped


def apk_years():
    return sorted({int(a["date"][:4]) for a in act_store.list_acts()})
