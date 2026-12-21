"""Автокопии базы mercury.db: при старте, раз в сутки, перед опасными действиями и по кнопке «Копии».

Копии лежат в data/backups/ (попадают в репозиторий, в .gitignore не вносятся). Если указана вторая папка
(например, папка Google Диска для компьютера), каждая копия дублируется и туда; синхронизацию выполняет сам Google Диск.
Подключение в ext_api.py:
    from .backup import router as backup_router, start_scheduler
    app.include_router(backup_router)
    start_scheduler()
"""
import datetime
import json
import os
import re
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import act_store

router = APIRouter()
NAME_RE = re.compile(r"^mercury_(\d{4}-\d{2}-\d{2})_(\d{6})_([a-z-]+)\.db$")
KEEP_DAYS, KEEP_MONTHS, KEEP_SAFETY, THROTTLE_SEC = 14, 3, 10, 600
REASONS = {"start": "при запуске сервиса", "daily": "ежедневная", "manual": "по кнопке",
           "before-delete-act": "перед удалением акта", "before-upload": "перед загрузкой акта",
           "before-mark-range": "перед массовой отметкой дней", "before-restore": "перед восстановлением"}
STATE = {"started": False, "last_error": "", "last_safety": {}}
_lock = threading.RLock()


def _db():
    return Path(act_store.DB)


def _dir():
    return _db().parent / "backups"


def _config_path():
    return _db().parent / "backup_config.json"


def load_config():
    try:
        with open(_config_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    with open(_config_path(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def extra_dir():
    p = (load_config().get("extra_dir") or "").strip()
    return Path(p) if p else None


def _parse(path):
    m = NAME_RE.match(path.name)
    if not m:
        return None
    return datetime.datetime.strptime(m.group(1) + m.group(2), "%Y-%m-%d%H%M%S"), m.group(3)


def list_backups(folder=None):
    folder = Path(folder) if folder else _dir()
    out = []
    if folder.is_dir():
        for p in folder.iterdir():
            parsed = _parse(p)
            if parsed:
                out.append({"name": p.name, "dt": parsed[0], "reason": parsed[1], "size": p.stat().st_size})
    out.sort(key=lambda x: x["dt"], reverse=True)
    return out


def prune(folder, today=None):
    """14 последних дней - по новейшей копии за день; 3 прошлых месяца - по одной; 10 копий «перед ...» - все."""
    folder = Path(folder)
    today = today or datetime.date.today()
    items = list_backups(folder)
    keep, days, months = set(), set(), set()
    safety = [i for i in items if i["reason"].startswith("before")]
    keep.update(i["name"] for i in safety[:KEEP_SAFETY])
    for i in items:
        if i["reason"].startswith("before"):
            continue
        d = i["dt"].date()
        if (today - d).days < KEEP_DAYS:
            if d not in days:
                days.add(d)
                keep.add(i["name"])
        else:
            ym = (d.year, d.month)
            if ym not in months and len(months) < KEEP_MONTHS:
                months.add(ym)
                keep.add(i["name"])
    for i in items:
        if i["name"] not in keep:
            try:
                (folder / i["name"]).unlink()
            except OSError:
                pass


def _copy_extra(path):
    dest = extra_dir()
    if not dest:
        return
    try:
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest / path.name)
        prune(dest)
    except Exception as ex:
        STATE["last_error"] = f"Вторая папка недоступна: {type(ex).__name__}: {ex}"


def make_backup(reason="manual"):
    """Целая копия через резервное копирование SQLite (безопасно, даже если сервис пишет в базу)."""
    with _lock:
        if not _db().exists():
            return None
        folder = _dir()
        folder.mkdir(parents=True, exist_ok=True)
        name = f"mercury_{datetime.datetime.now():%Y-%m-%d_%H%M%S}_{reason}.db"
        path = folder / name
        if path.exists():
            return name
        tmp = folder / (name + ".tmp")
        src = sqlite3.connect(str(_db()))
        dst = sqlite3.connect(str(tmp))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        os.replace(tmp, path)
        _copy_extra(path)
        prune(folder)
        return name


def safety_copy(reason):
    """Копия перед опасным действием, не чаще раза в 10 минут на причину. Ошибки копии действие не блокируют."""
    now = time.time()
    if now - STATE["last_safety"].get(reason, 0) < THROTTLE_SEC:
        return None
    STATE["last_safety"][reason] = now
    try:
        return make_backup(reason)
    except Exception as ex:
        STATE["last_error"] = f"Копия не сделана: {type(ex).__name__}: {ex}"
        return None


def ensure(max_age_hours, reason):
    regular = [i for i in list_backups() if not i["reason"].startswith("before")]
    if not regular or (datetime.datetime.now() - regular[0]["dt"]).total_seconds() > max_age_hours * 3600:
        return make_backup(reason)
    return None


def restore(name):
    if not NAME_RE.match(name or ""):
        raise ValueError("Некорректное имя копии")
    src_path = _dir() / name
    if not src_path.is_file():
        raise ValueError("Копия не найдена")
    with _lock:
        make_backup("before-restore")
        src = sqlite3.connect(str(src_path))
        dst = sqlite3.connect(str(_db()))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()


def _wrap(module, attr, reason):
    orig = getattr(module, attr)
    if getattr(orig, "_backup_wrapped", False):
        return

    def wrapper(*a, **k):
        safety_copy(reason)
        return orig(*a, **k)
    wrapper._backup_wrapped = True
    wrapper.__name__ = getattr(orig, "__name__", attr)
    setattr(module, attr, wrapper)


def start_scheduler():
    if STATE["started"]:
        return
    STATE["started"] = True
    from . import statuses
    _wrap(act_store, "delete_act", "before-delete-act")
    _wrap(act_store, "save_act", "before-upload")
    _wrap(statuses, "mark_range", "before-mark-range")

    def loop():
        first = True
        while True:
            try:
                ensure(6 if first else 24, "start" if first else "daily")
            except Exception as ex:
                STATE["last_error"] = f"Копия не сделана: {type(ex).__name__}: {ex}"
            first = False
            time.sleep(1800)
    threading.Thread(target=loop, daemon=True, name="backup").start()


def status():
    items = list_backups()
    ed = extra_dir()
    return {"items": [{"name": i["name"], "when": i["dt"].strftime("%d.%m.%Y %H:%M"), "size_kb": round(i["size"] / 1024),
                       "reason": REASONS.get(i["reason"], i["reason"])} for i in items],
            "newest": items[0]["dt"].isoformat() if items else None,
            "extra_dir": str(ed) if ed else "", "extra_ok": bool(ed and ed.is_dir()),
            "extra_count": len(list_backups(ed)) if ed and ed.is_dir() else 0, "last_error": STATE["last_error"]}


def _guard(request: Request):
    return request.headers.get("x-helper") == "1"


@router.get("/admin/api/backups")
def api_backups():
    return JSONResponse(status())


@router.post("/admin/api/backups/create")
def api_backup_create(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False}, status_code=403)
    STATE["last_error"] = ""
    try:
        name = make_backup("manual")
    except Exception as ex:
        return JSONResponse({"ok": False, "error": f"{type(ex).__name__}: {ex}"})
    return JSONResponse({"ok": bool(name), "name": name, "error": STATE["last_error"]})


@router.post("/admin/api/backups/restore")
async def api_backup_restore(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False}, status_code=403)
    b = await request.json()
    try:
        restore(b.get("name"))
    except Exception as ex:
        return JSONResponse({"ok": False, "error": f"{type(ex).__name__}: {ex}"})
    return JSONResponse({"ok": True})


@router.post("/admin/api/backups/config")
async def api_backup_config(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False}, status_code=403)
    b = await request.json()
    path = (b.get("extra_dir") or "").strip().strip('"')
    if path:
        try:
            p = Path(path)
            p.mkdir(parents=True, exist_ok=True)
            probe = p / ".probe"
            probe.write_text("ok")
            probe.unlink()
        except Exception as ex:
            return JSONResponse({"ok": False, "error": f"В эту папку записать не удалось: {type(ex).__name__}: {ex}"})
    cfg = load_config()
    cfg["extra_dir"] = path
    save_config(cfg)
    STATE["last_error"] = ""
    return JSONResponse({"ok": True})


BUTTON = '<button onclick="bkOpen()">Копии</button>'
BOX = r"""
<div id="bkBox" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:50">
 <div style="background:#fff;max-width:860px;margin:5vh auto;border-radius:12px;padding:20px;max-height:88vh;overflow:auto">
  <div style="display:flex;align-items:center;gap:12px"><h3 style="margin:0">Копии базы</h3>
   <span style="margin-left:auto"><button class="primary" onclick="bkNow()">Копия сейчас</button>
   <button class="sec" onclick="document.getElementById('bkBox').style.display='none'">Закрыть</button></span></div>
  <div class="card" style="margin-top:12px"><b>Вторая папка (Google Диск)</b><br>
   <small>Укажите папку внутри «Google Диска для компьютера», например G:\Мой диск\mercury_backups. Каждая копия будет дублироваться туда, а на сервер Google их отправит сам Google Диск.</small>
   <div class="row"><input id="bkExtra" style="width:70%" placeholder="Путь к папке"><button class="sec" onclick="bkSaveDir()">Сохранить папку</button></div>
   <div id="bkInfo"></div></div>
  <div id="bkMsg" style="margin:8px 0"></div><div id="bkList"></div></div></div>
<script>
const BKH={'X-Helper':'1','Content-Type':'application/json'};
function bkSay(t,ok){const m=document.getElementById('bkMsg');m.className=ok?'ok':'err';m.textContent=t}
async function bkOpen(){document.getElementById('bkBox').style.display='block';bkSay('',true);await bkLoad()}
async function bkLoad(){
 const d=await (await fetch('/admin/api/backups')).json();
 document.getElementById('bkExtra').value=d.extra_dir||'';
 document.getElementById('bkInfo').innerHTML=d.extra_dir?(d.extra_ok?`<span class="ok">Папка доступна, копий в ней: ${d.extra_count}</span>`:'<span class="err">Папка недоступна</span>'):'<small>Вторая папка не задана: копии лежат только в data/backups.</small>';
 if(d.last_error)bkSay(d.last_error,false);
 document.getElementById('bkList').innerHTML=d.items.length?'<table><thead><tr><th>Когда</th><th>Причина</th><th>Размер</th><th></th></tr></thead><tbody>'+d.items.map(i=>`<tr><td>${i.when}</td><td>${esc(i.reason)}</td><td>${i.size_kb} КБ</td><td><button class="danger" data-n="${esc(i.name)}" onclick="bkRestore(this.dataset.n)">Восстановить</button></td></tr>`).join('')+'</tbody></table>':'<small>Копий пока нет.</small>';
}
async function bkNow(){bkSay('Делаю копию…',true);const r=await (await fetch('/admin/api/backups/create',{method:'POST',headers:BKH})).json();bkSay(r.ok?'Копия сделана: '+r.name:(r.error||'Не удалось'),r.ok&&!r.error);bkLoad()}
async function bkSaveDir(){const p=document.getElementById('bkExtra').value;const r=await (await fetch('/admin/api/backups/config',{method:'POST',headers:BKH,body:JSON.stringify({extra_dir:p})})).json();bkSay(r.ok?'Папка сохранена':r.error,r.ok);bkLoad()}
async function bkRestore(n){
 if(!confirm('Восстановить базу из копии '+n+'? Текущая база будет сохранена отдельной копией «перед восстановлением». После восстановления обновите страницу.'))return;
 const r=await (await fetch('/admin/api/backups/restore',{method:'POST',headers:BKH,body:JSON.stringify({name:n})})).json();
 bkSay(r.ok?'База восстановлена. Обновите страницу (F5).':r.error,r.ok);bkLoad()}
</script>
"""
