"""Настройки сервиса (data/settings.json). Пока одна: звук сигналов расширения.

Подключение в ext_api.py:
    from .settings import router as settings_router
    app.include_router(settings_router)
Расширение перед сигналом спрашивает /api/settings; кнопка «Звук» в шапке /admin переключает значение.
"""
import json
import threading
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import act_store

router = APIRouter()
DEFAULTS = {"sound": True}
_lock = threading.Lock()
SEEN = {"t": 0.0, "sound": None}          # когда расширение в последний раз спрашивало настройку


def _path():
    return act_store.DB.parent / "settings.json"


def load():
    out = dict(DEFAULTS)
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("sound"), bool):
            out["sound"] = data["sound"]
    except (OSError, ValueError):
        pass
    return out


def save(**changes):
    with _lock:
        cfg = load()
        cfg.update({k: v for k, v in changes.items() if k in DEFAULTS})
        tmp = _path().with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        tmp.replace(_path())
        return cfg


@router.get("/api/settings")
def api_settings(request: Request):
    cfg = load()
    if request.headers.get("x-ext") == "1":        # запрос от расширения (не от страницы /admin)
        SEEN["t"], SEEN["sound"] = time.time(), cfg["sound"]
    return JSONResponse(cfg)


@router.post("/admin/api/settings")
async def api_save_settings(request: Request):
    if request.headers.get("x-helper") != "1":
        return JSONResponse({"ok": False}, status_code=403)
    b = await request.json()
    if not isinstance(b.get("sound"), bool):
        return JSONResponse({"ok": False, "error": "Ожидается sound: true или false"}, status_code=400)
    return JSONResponse({"ok": True, **save(sound=b["sound"])})


BUTTON = '<button id="sndBtn" onclick="toggleSound()" title="Звуковые сигналы расширения: готово и ошибка">Звук</button>'
BOX = r"""
<script>
(function(){
 let ON=true;
 const paint=()=>{const b=document.getElementById('sndBtn');if(b){b.textContent=ON?'🔊 Звук включён':'🔇 Звук выключен';b.style.color=ON?'#166534':'#71717a'}};
 function preview(){
  try{const c=new (window.AudioContext||window.webkitAudioContext)();let t=c.currentTime;
   [523.25,659.25,783.99].forEach(f=>{const o=c.createOscillator(),g=c.createGain();o.frequency.value=f;o.connect(g);g.connect(c.destination);
    g.gain.setValueAtTime(0.2,t);g.gain.exponentialRampToValueAtTime(0.001,t+0.14);o.start(t);o.stop(t+0.15);t+=0.14});}catch(e){}
 }
 window.toggleSound=async function(){
  const b=document.getElementById('sndBtn'),want=!ON;
  try{
   const resp=await fetch('/admin/api/settings',{method:'POST',headers:{'X-Helper':'1','Content-Type':'application/json'},body:JSON.stringify({sound:want})});
   const r=await resp.json();
   if(!resp.ok||!r.ok)throw new Error(r.error||('код '+resp.status));
   ON=r.sound;paint();if(ON)preview();
  }catch(e){b.textContent='⚠ Не удалось: '+e.message;b.style.color='#c62828'}
 };
 (async()=>{try{ON=(await (await fetch('/api/settings')).json()).sound!==false}catch(e){}paint()})();
})();
</script>
"""
