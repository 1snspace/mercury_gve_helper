"""Выгрузка базы с актами: файл SQLite целиком и все акты в JSON (кнопки в «Настройки → Правила → База актов»)."""
import datetime
import json
import os
import sqlite3
import tempfile
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response

from . import act_store

router = APIRouter()


def _stamp():
    return datetime.date.today().strftime("%Y-%m-%d")


def db_bytes():
    """Согласованная копия базы (работает и при открытом сервисе); None, если базы ещё нет."""
    if not os.path.exists(act_store.DB):
        return None
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    src = dst = None
    try:
        src, dst = sqlite3.connect(act_store.DB), sqlite3.connect(tmp)
        src.backup(dst)
        dst.close(); dst = None
        with open(tmp, "rb") as f:
            return f.read()
    finally:
        for c in (dst, src):
            if c is not None:
                c.close()
        os.unlink(tmp)


def acts_payload():
    """Все акты как они лежат в базе: {version, exported_at, acts: [{id, point, date, fingerprint, number, filename, uploaded_at, data}]}."""
    with act_store._conn() as c:
        rows = c.execute("SELECT id, point, act_date, fingerprint, number, filename, uploaded_at, data FROM acts_v3 ORDER BY act_date, id").fetchall()
    acts = [{"id": r["id"], "point": r["point"], "date": r["act_date"], "fingerprint": r["fingerprint"], "number": r["number"],
             "filename": r["filename"], "uploaded_at": r["uploaded_at"], "data": json.loads(r["data"])} for r in rows]
    return {"version": 1, "exported_at": datetime.datetime.now().strftime("%d.%m.%Y %H:%M"), "count": len(acts), "acts": acts}


def _attachment(name):
    return {"Content-Disposition": "attachment; filename*=UTF-8''" + quote(name)}


@router.get("/admin/api/export/db")
def export_db():
    data = db_bytes()
    if data is None:
        return JSONResponse({"error": "База ещё не создана: загрузите хотя бы один акт"}, status_code=404)
    return Response(data, media_type="application/x-sqlite3", headers=_attachment(f"mercury-baza-{_stamp()}.db"))


@router.get("/admin/api/export/acts.json")
def export_acts():
    body = json.dumps(acts_payload(), ensure_ascii=False, indent=1)
    return Response(body.encode("utf-8"), media_type="application/json; charset=utf-8", headers=_attachment(f"mercury-akty-{_stamp()}.json"))
