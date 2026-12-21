"""Напоминания на странице сервиса (/admin): незакрытые дни, копии базы, версия расширения.

Подключение в ext_api.py (рядом с остальными роутерами):
    from .reminders import router as reminders_router
    app.include_router(reminders_router)
"""
import datetime
import json
import os
import time

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from . import backup, statuses

router = APIRouter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = {"version": "", "seen": 0.0}          # версия расширения, о которой оно само сообщило сервису
MAX_DAYS = 8                                # сколько незакрытых дней показывать списком
BACKUP_MAX_HOURS = 26
LEVEL_ORDER = {"bad": 0, "warn": 1, "info": 2}


def disk_extension_version():
    try:
        with open(os.path.join(ROOT, "extension", "manifest.json"), encoding="utf-8") as f:
            return json.load(f).get("version", "")
    except (OSError, ValueError):
        return ""


def _fmt(iso):
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def _names(owners, field):
    miss = [o["label"] or "Все владельцы" for o in owners if not o[field]]
    return ", ".join(miss[:3]) + (f" и ещё {len(miss) - 3}" if len(miss) > 3 else "")


def _day_line(d):
    parts = []
    s, f = _names(d["owners"], "slaughtered"), _names(d["owners"], "frozen")
    if s:
        parts.append(f"нет «забиты»: {s}")
    if f:
        parts.append(f"нет «заморожены»: {f}")
    return f"{d['point_name']} {_fmt(d['day'])}: " + "; ".join(parts)


def collect(today=None, now=None):
    today = today or datetime.date.today()
    now = now or datetime.datetime.now()
    items = []

    open_days = [d for d in statuses.days() if d["state"] != "closed"]
    past = sorted((d for d in open_days if d["day"] < today.isoformat()), key=lambda d: (d["day"], d["point"]))
    if past:
        age = (today - datetime.date.fromisoformat(past[0]["day"])).days
        items.append({"id": "days", "level": "bad" if age >= 7 else "warn",
                      "title": f"Незакрытых дней: {len(past)} (самый старый — {_fmt(past[0]['day'])})",
                      "lines": [_day_line(d) for d in past[:MAX_DAYS]], "more": max(0, len(past) - MAX_DAYS),
                      "action": "open_days"})
    cur = [d for d in open_days if d["day"] == today.isoformat()]
    if cur:
        items.append({"id": "today", "level": "info", "title": "Сегодняшний день ещё не закрыт",
                      "lines": [_day_line(d) for d in cur], "more": 0})

    st = backup.status()
    if not st["items"]:
        items.append({"id": "backup", "level": "warn", "title": "Копий базы ещё нет",
                      "lines": ["Нажмите «Копии» → «Копия сейчас». Дальше копии создаются сами."], "more": 0})
    else:
        age_h = (now - datetime.datetime.fromisoformat(st["newest"])).total_seconds() / 3600
        if age_h > BACKUP_MAX_HOURS:
            items.append({"id": "backup", "level": "warn",
                          "title": f"Последняя копия базы старше суток ({st['items'][0]['when']})",
                          "lines": ["Копии создаются, пока сервис запущен. Запустите его или нажмите «Копии» → «Копия сейчас»."],
                          "more": 0})
    if st["extra_dir"] and not st["extra_ok"]:
        items.append({"id": "extra", "level": "bad", "title": "Папка Google Диска для копий недоступна",
                      "lines": [st["extra_dir"], "Проверьте, что папка существует и Google Диск запущен."], "more": 0})
    elif st["last_error"]:
        items.append({"id": "bkerr", "level": "warn", "title": "Копия не сделана", "lines": [st["last_error"]], "more": 0})

    disk = disk_extension_version()
    if EXT["version"] and disk and EXT["version"] != disk:
        items.append({"id": "ext", "level": "warn", "title": f"Расширение в браузере устарело: {EXT['version']}, на диске {disk}",
                      "lines": ["Откройте страницу расширений браузера, нажмите «Обновить» и перезагрузите страницу Меркурия."],
                      "more": 0})
    items.sort(key=lambda i: LEVEL_ORDER[i["level"]])
    return items


@router.get("/admin/api/reminders")
def api_reminders():
    items = collect()
    return JSONResponse({"items": items, "count": sum(1 for i in items if i["level"] != "info")})


@router.post("/api/ext_hello")
def api_ext_hello(data: dict):
    EXT["version"] = str(data.get("version") or "")
    EXT["seen"] = time.time()
    return {"ok": True}


BOX = r"""
<script>
(function(){
 const HID='mh_rem_hidden', today=()=>new Date().toISOString().slice(0,10);
 const hidden=()=>{try{const h=JSON.parse(localStorage.getItem(HID)||'{}');return h.d===today()?h.ids:[]}catch(e){return[]}};
 const hide=id=>{localStorage.setItem(HID,JSON.stringify({d:today(),ids:hidden().concat(id)}));loadRem()};
 const COL={bad:['#fee2e2','#b91c1c','✖'],warn:['#fef3c7','#92400e','⚠'],info:['#e0e7ff','#3730a3','ℹ']};
 const baseTitle=document.title;
 async function loadRem(){
  const box=document.getElementById('remBox'); if(!box)return;
  let d; try{d=await (await fetch('/admin/api/reminders')).json()}catch(e){return}
  const h=hidden(), items=d.items.filter(i=>!h.includes(i.id));
  const n=items.filter(i=>i.level!=='info').length;
  document.title=(n?'('+n+') ':'')+baseTitle;
  box.innerHTML=items.length?'<div class="card" style="padding:10px"><b>Напоминания</b>'+items.map(i=>{const c=COL[i.level];
   return `<div style="background:${c[0]};color:${c[1]};border-radius:8px;padding:8px 12px;margin-top:8px"><b>${c[2]} ${esc(i.title)}</b>
    <button class="sec" style="float:right;padding:2px 8px" data-id="${i.id}" onclick="remHide(this.dataset.id)">Скрыть до завтра</button>
    ${i.lines.map(l=>'<div style="font-size:13px">'+esc(l)+'</div>').join('')}${i.more?'<div style="font-size:13px">…и ещё '+i.more+'</div>':''}
    ${i.action==='open_days'?'<button class="sec" style="margin-top:6px" onclick="remOpenDays()">Показать незакрытые дни</button>':''}</div>`}).join('')+'</div>':'';
 }
 window.remHide=hide; window.remOpenDays=function(){
  document.querySelector('nav button[data-tab="days"]').click();
  const c=document.getElementById('onlyOpen'); c.checked=true; loadDays(); document.getElementById('days').scrollIntoView();
 };
 loadRem(); setInterval(loadRem,60000);
})();
</script>
"""
