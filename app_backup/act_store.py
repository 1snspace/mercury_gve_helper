from pathlib import Path
"""Хранилище актов (SQLite) и сопоставление карточки со строками акта."""
import json, sqlite3, datetime
from .card_rules import detect_kind, detect_category, is_frozen

DB = Path(__file__).resolve().parent.parent / "data" / "mercury.db"
POINT_NAMES = {"antipauta": "Антипаюта", "tazovsky": "Тазовский", "gyda": "Гыда"}
TOTAL = "__total__"


def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS acts_v3(
        id INTEGER PRIMARY KEY AUTOINCREMENT, point TEXT, act_date TEXT, fingerprint TEXT DEFAULT '',
        number TEXT, filename TEXT, uploaded_at TEXT, data TEXT, UNIQUE(point, act_date, fingerprint))""")
    for old in ("acts_v2", "acts"):   # перенос актов из прежних версий (id сохраняются)
        if c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (old,)).fetchone():
            c.execute(f"""INSERT OR IGNORE INTO acts_v3(id, point, act_date, fingerprint, number, filename, uploaded_at, data)
                         SELECT id, point, act_date, 'old' || id, number, filename, uploaded_at, data FROM {old}""")
            c.execute(f"ALTER TABLE {old} RENAME TO {old}_migrated")
    c.commit()
    return c


def save_act(parsed, filename):
    fp = parsed.get("fingerprint") or ""
    with _conn() as c:
        c.execute("DELETE FROM acts_v3 WHERE point=? AND act_date=? AND fingerprint=?",
                  (parsed["point"], parsed["date"], fp))
        cur = c.execute("INSERT INTO acts_v3(point,act_date,fingerprint,number,filename,uploaded_at,data) VALUES(?,?,?,?,?,?,?)",
                        (parsed["point"], parsed["date"], fp, parsed["number"], filename,
                         datetime.datetime.now().strftime("%d.%m.%Y %H:%M"), json.dumps(parsed, ensure_ascii=False)))
        return cur.lastrowid


def _scopes(data):
    """Варианты данных акта. Старые акты без владельцев — один вариант «все»."""
    if data.get("scopes"):
        return data["scopes"]
    return {TOTAL: {"label": "", "owner_type": data.get("owner_type", ""), "rows": data.get("rows", {}),
                    "title": "Все владельцы"}}


def _base_label(r):
    y, m, d = r["act_date"].split("-")
    return f"{POINT_NAMES.get(r['point'], r['point'])} {d}.{m}.{y}"


def _pick(data, scope):
    sc = _scopes(data)
    if scope in sc:
        return scope, sc[scope]
    key = data.get("default_scope")
    if key not in sc:
        key = next(iter(sc))
    return key, sc[key]


def list_acts():
    with _conn() as c:
        rs = c.execute("SELECT * FROM acts_v3 ORDER BY act_date DESC, id DESC").fetchall()
    out = []
    for r in rs:
        data = json.loads(r["data"])
        sc = _scopes(data)
        out.append({"id": r["id"], "point": r["point"], "date": r["act_date"], "label": _base_label(r),
                    "filename": r["filename"], "uploaded_at": r["uploaded_at"],
                    "scopes": [{"key": k, "label": v.get("label") or v.get("title") or "Все владельцы",
                                "owner_type": v.get("owner_type", "")} for k, v in sc.items()],
                    "default_scope": _pick(data, None)[0]})
    return out


def get_act(act_id, scope=None):
    with _conn() as c:
        r = c.execute("SELECT * FROM acts_v3 WHERE id=?", (act_id,)).fetchone()
    if not r:
        return None
    d = json.loads(r["data"])
    key, sc = _pick(d, scope)
    d["rows"] = sc["rows"]
    d["scope"] = key
    d["owner_type"] = sc.get("owner_type", "")
    d["id"] = r["id"]
    d["filename"] = r["filename"]
    d["label"] = _base_label(r) + (f" · {sc['label']}" if sc.get("label") else "")
    d["scopes_list"] = [{"key": k, "title": v.get("title") or k} for k, v in _scopes(d).items()]
    return d


def delete_act(act_id):
    with _conn() as c:
        c.execute("DELETE FROM acts_v3 WHERE id=?", (act_id,))


def act_rows_for(kind, cat):
    if kind == "carcass":
        return {"free": ["Оленина, овал"], "finnoz": ["Оленина, ФИННОЗ"],
                "provarka": ["Оленина, ПРОВАРКА"], "util": ["Оленина, УТИЛЬ"]}.get(cat)
    if kind == "nonfood_sub":
        return ["Язык финноз", "Сердце финноз", "Печень финноз"]
    if kind == "hide":
        return ["Шкуры подкожный овод"] if cat == "util" else ["Шкуры, овал «»"]
    return {"trim": ["Мясо обрезь"], "tongue": ["Язык"], "heart": ["Сердце"], "liver": ["Печень"],
            "kidney": ["Почки"], "valve": ["Сердечный клапан"], "kaltyk": ["Калтык"],
            "head": ["Головы"], "kamus": ["Камус"], "hoof": ["Копыта"],
            "waste": ["Биоотходы, кишки"]}.get(kind)


def act_item(act, kind, cat, frozen):
    rows = act_rows_for(kind, cat)
    if not rows:
        return None
    vals = [act["rows"].get(r) for r in rows]

    def tot(key):
        xs = [v.get(key) for v in vals if v and v.get(key) is not None]
        return round(sum(xs), 3) if xs else None

    w_d, w_f = tot("w_d"), tot("w_f")
    qty = tot("qty_f") if frozen else tot("qty_d")
    if qty is None:
        qty = tot("qty_d")
    weight = w_f if frozen else w_d
    return {"rows": rows, "qty": qty, "weight": weight, "w_d": w_d, "w_f": w_f,
            "volume": qty if kind == "kamus" else weight}


def attach_act(card):
    """Добавляет к карточке данные выбранного акта и владельца (card['act'])."""
    act_id = card.get("actId")
    if not act_id:
        return card
    act = get_act(int(act_id), card.get("actScope"))
    if not act:
        return card
    name = card.get("productName") or ""
    kind = detect_kind(name)
    cat = detect_category(name, card.get("notice"))
    frozen = is_frozen(name, card.get("subProduct"), card.get("perishable"))
    y, m, d = (int(x) for x in act["date"].split("-"))
    card["act"] = {"date": {"year": y, "month": m, "day": d}, "point": act["point"], "label": act["label"],
                   "owner_type": act["owner_type"],
                   "item": act_item(act, kind, cat, frozen) if kind else None}
    return card
