"""Хранилище описей проб (SQLite, та же база, что и у актов): разобранные данные и исходный .xlsx для просмотра как в Excel."""
import datetime
import io
import json
import re
import sqlite3
from collections import Counter

from . import act_store, inventory_parser

POINTS = act_store.POINT_NAMES


def _db():
    return act_store.DB


def _conn():
    c = sqlite3.connect(_db())
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS inventories(
        id INTEGER PRIMARY KEY AUTOINCREMENT, point TEXT, inv_date TEXT, filename TEXT, uploaded_at TEXT,
        data TEXT, source BLOB, UNIQUE(point, inv_date))""")
    return c


def iso_date(text):
    """«25.12.2026» или текст с такой датой -> «2026-12-25»; иначе пустая строка."""
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", text or "")
    if not m:
        return ""
    d, mo, y = m.groups()
    try:
        datetime.date(int(y), int(mo), int(d))
    except ValueError:
        return ""
    return f"{y}-{mo}-{d}"


def parse_bytes(content, filename):
    """-> (дата ISO, группы). Дата описи — самая частая среди листов, иначе дата из имени файла."""
    groups = inventory_parser.parse_inventory(io.BytesIO(content))
    if not groups:
        raise ValueError("В файле не найдено ни одной описи (нужна таблица с колонками «идентификационный номер», «пол», «возраст»)")
    dates = Counter(iso_date(g["inventory_date"]) for g in groups if iso_date(g["inventory_date"]))
    date = dates.most_common(1)[0][0] if dates else iso_date(filename)
    if not date:
        raise ValueError("Не удалось определить дату описи: в файле и в его имени нет даты вида 25.12.2026")
    return date, groups


def save_inventory(point, content, filename):
    """Сохраняет опись; опись того же убойника на ту же дату заменяется. -> id."""
    if point not in POINTS:
        raise ValueError("Неизвестный убойник")
    date, groups = parse_bytes(content, filename)
    data = json.dumps({"groups": groups}, ensure_ascii=False)
    with _conn() as c:
        c.execute("DELETE FROM inventories WHERE point=? AND inv_date=?", (point, date))
        cur = c.execute("INSERT INTO inventories(point,inv_date,filename,uploaded_at,data,source) VALUES(?,?,?,?,?,?)",
                        (point, date, filename, datetime.datetime.now().strftime("%d.%m.%Y %H:%M"), data, content))
        return cur.lastrowid


def _summary(r):
    groups = json.loads(r["data"])["groups"]
    return {"id": r["id"], "point": r["point"], "point_name": POINTS.get(r["point"], r["point"]), "date": r["inv_date"],
            "filename": r["filename"], "uploaded_at": r["uploaded_at"],
            "owners": len({g["owner"] for g in groups}), "animals": sum(len(g["animals"]) for g in groups)}


def list_inventories():
    with _conn() as c:
        rs = c.execute("SELECT id,point,inv_date,filename,uploaded_at,data FROM inventories ORDER BY inv_date DESC, id DESC").fetchall()
    return [_summary(r) for r in rs]


def get_inventory(inv_id):
    with _conn() as c:
        r = c.execute("SELECT id,point,inv_date,filename,uploaded_at,data FROM inventories WHERE id=?", (inv_id,)).fetchone()
    if not r:
        return None
    out = _summary(r)
    out["groups"] = json.loads(r["data"])["groups"]
    return out


def update_groups(inv_id, groups):
    """Записывает изменённые группы (рассчитанные веса, отметки «заполнено»); исходный .xlsx не меняется."""
    data = json.dumps({"groups": groups}, ensure_ascii=False)
    with _conn() as c:
        c.execute("UPDATE inventories SET data=? WHERE id=?", (data, inv_id))


def get_source(inv_id):
    """Исходный файл: (имя, байты) или None."""
    with _conn() as c:
        r = c.execute("SELECT filename, source FROM inventories WHERE id=?", (inv_id,)).fetchone()
    return (r["filename"], bytes(r["source"])) if r else None


def delete_inventory(inv_id):
    with _conn() as c:
        c.execute("DELETE FROM inventories WHERE id=?", (inv_id,))
