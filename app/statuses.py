"""Отметки закрытия дней: «забиты» и «заморожены» по владельцам актов.

Владельцы берутся из актов (act_store.list_acts → scopes). Запись «Все владельцы»
(ключ начинается с __total__) считается итогом и в расчёте дня не участвует, если у акта
есть настоящие владельцы. Отметка на «Все владельцы» ставится всем настоящим владельцам дня.
"""
import datetime

from . import act_store

SCHEMA = """CREATE TABLE IF NOT EXISTS day_marks(
    point TEXT NOT NULL, day TEXT NOT NULL, owner TEXT NOT NULL,
    slaughtered INTEGER NOT NULL DEFAULT 0, frozen INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT, PRIMARY KEY (point, day, owner))"""


def _conn():
    c = act_store._conn()
    c.execute(SCHEMA)
    c.commit()
    return c


def is_total(key):
    return str(key or "").startswith("__total__")


def _write(point, day, owner, slaughtered, frozen):
    now = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    with _conn() as c:
        c.execute("INSERT OR IGNORE INTO day_marks(point, day, owner) VALUES(?,?,?)", (point, day, owner))
        if slaughtered is not None:
            c.execute("UPDATE day_marks SET slaughtered=?, updated_at=? WHERE point=? AND day=? AND owner=?",
                      (int(bool(slaughtered)), now, point, day, owner))
        if frozen is not None:
            c.execute("UPDATE day_marks SET frozen=?, updated_at=? WHERE point=? AND day=? AND owner=?",
                      (int(bool(frozen)), now, point, day, owner))


def _all_marks():
    with _conn() as c:
        rows = c.execute("SELECT point, day, owner, slaughtered, frozen FROM day_marks").fetchall()
    return {(r["point"], r["day"], r["owner"]): (r["slaughtered"], r["frozen"]) for r in rows}


def _state(owners):
    if not owners:
        return "open"
    if all(o["slaughtered"] and o["frozen"] for o in owners):
        return "closed"
    return "half" if any(o["slaughtered"] or o["frozen"] for o in owners) else "open"


def days():
    """Дни с актами: [{point, point_name, day, state, owners}], новые сверху."""
    marks = _all_marks()
    grouped = {}
    for a in act_store.list_acts():
        for s in a["scopes"]:
            g = grouped.setdefault((a["point"], a["date"]), {})
            g[s["key"]] = {"owner": s["key"], "label": s["label"], "owner_type": s["owner_type"], "act_id": a["id"]}
    out = []
    for (point, day), owners in grouped.items():
        real = {k: v for k, v in owners.items() if not is_total(k)}
        use = real or owners
        lst = []
        for o in use.values():
            sl, fr = marks.get((point, day, o["owner"]), (0, 0))
            lst.append({**o, "slaughtered": bool(sl), "frozen": bool(fr)})
        lst.sort(key=lambda o: (o["owner_type"], o["label"]))
        out.append({"point": point, "point_name": act_store.POINT_NAMES.get(point, point), "day": day,
                    "state": _state(lst), "owners": lst})
    out.sort(key=lambda d: (d["day"], d["point"]), reverse=True)
    return out


def _find_day(point, day):
    return next((d for d in days() if d["point"] == point and d["day"] == day), None)


def mark(point, day, owner, slaughtered=None, frozen=None):
    """Поставить/снять отметку. Для «Все владельцев» — всем настоящим владельцам дня."""
    d = _find_day(point, day)
    real = [o["owner"] for o in (d or {}).get("owners", []) if not is_total(o["owner"])]
    targets = real if (is_total(owner) and real) else [owner]
    for t in targets:
        _write(point, day, t, slaughtered, frozen)


def owner_state(point, day, owner):
    """(забиты, заморожены, статус дня) для выбранного владельца; для «Все владельцы» — по всем."""
    d = _find_day(point, day)
    if not d:
        return False, False, "open"
    owners = d["owners"]
    if is_total(owner) and any(not is_total(o["owner"]) for o in owners):
        sel = owners
    else:
        sel = [o for o in owners if o["owner"] == owner]
    if not sel:
        return False, False, d["state"]
    return all(o["slaughtered"] for o in sel), all(o["frozen"] for o in sel), d["state"]


def unclosed(until=None):
    until = until or datetime.date.today().isoformat()
    return [d for d in days() if d["state"] != "closed" and d["day"] <= until]


def mark_range(until, since=None, point=None):
    n = 0
    for d in days():
        if d["day"] > until or (since and d["day"] < since) or (point and d["point"] != point):
            continue
        for o in d["owners"]:
            _write(d["point"], d["day"], o["owner"], True, True)
            n += 1
    return n
