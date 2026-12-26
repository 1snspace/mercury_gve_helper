"""Режим работы сервиса: «ХС» (прежняя работа) или «ГВЭ» (оформление ВСЭ).

Режим хранится в data/mode.json. Переключатель — плашка в правом нижнем углу каждой HTML-страницы.
Подключение в ext_api.py:
    from .gve import router as gve_router, mode_middleware
    app.middleware("http")(mode_middleware)
    app.include_router(gve_router)
"""
import json
import threading

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from . import act_store

router = APIRouter()
MODES = ("hs", "gve")
HOME = {"hs": "/admin", "gve": "/gve"}
_lock = threading.Lock()


def _path():
    return act_store.DB.parent / "mode.json"


def get_mode():
    """Текущий режим; при отсутствии или порче файла — «hs»."""
    try:
        with open(_path(), encoding="utf-8") as f:
            mode = json.load(f).get("mode")
    except (OSError, ValueError, AttributeError):
        return "hs"
    return mode if mode in MODES else "hs"


def set_mode(mode):
    if mode not in MODES:
        raise ValueError("Режим должен быть hs или gve")
    with _lock:
        tmp = _path().with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"mode": mode}, f)
        tmp.replace(_path())
    return mode


def apply_mode(body):
    """Разбор запроса переключения: (код ответа, данные)."""
    mode = body.get("mode") if isinstance(body, dict) else None
    if mode not in MODES:
        return 400, {"ok": False, "error": "Ожидается mode: hs или gve"}
    return 200, {"ok": True, "mode": set_mode(mode), "home": HOME[mode]}


@router.get("/api/mode")
def api_mode():
    return JSONResponse({"mode": get_mode()})


@router.post("/api/mode")
async def api_set_mode(request: Request):
    if request.headers.get("x-helper") != "1":
        return JSONResponse({"ok": False}, status_code=403)
    try:
        body = await request.json()
    except ValueError:
        body = None
    code, data = apply_mode(body)
    return JSONResponse(data, status_code=code)


GVE_PAGE = ("<!doctype html><meta charset='utf-8'><title>Режим ГВЭ</title>"
            "<style>body{font:15px Arial;margin:24px;max-width:900px}"
            ".card{border:1px solid #e4e4e7;border-radius:12px;padding:14px 18px;margin:12px 0}</style>"
            "<h1>Режим ГВЭ</h1>"
            "<div class='card'><b>Раздел в разработке.</b>"
            "<p>Здесь будут дни убоя и продукция, на которую оформляется ВСЭ.</p>"
            "<p>Принцип работы: расширение заполняет форму, человек всё проверяет и нажимает "
            "«Подтвердить и продолжить». Автоматических переходов между страницами нет.</p></div>"
            "<p><a href='/admin'>← к режиму ХС</a></p>")


@router.get("/gve", response_class=HTMLResponse)
def gve_page():
    return GVE_PAGE


SWITCH = """<style>#mh-mode{position:fixed;bottom:12px;right:12px;z-index:9999;display:flex;border:1px solid #d4d4d8;
border-radius:999px;background:#fff;box-shadow:0 1px 3px #0002;overflow:hidden;font:13px Arial,sans-serif}
#mh-mode button{border:0;background:none;padding:6px 14px;cursor:pointer;color:#52525b;font:inherit}
#mh-mode button.on{background:#4338ca;color:#fff;cursor:default}</style>
<div id="mh-mode" title="Режим работы"><button data-m="hs">ХС</button><button data-m="gve">ГВЭ</button></div>
<script>(function(){const box=document.getElementById('mh-mode');if(!box)return;
const paint=m=>box.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.m===m));
fetch('/api/mode').then(r=>r.json()).then(d=>paint(d.mode)).catch(()=>{});
box.querySelectorAll('button').forEach(b=>b.onclick=async()=>{
 if(b.classList.contains('on'))return;
 try{const r=await fetch('/api/mode',{method:'POST',headers:{'X-Helper':'1','Content-Type':'application/json'},body:JSON.stringify({mode:b.dataset.m})});
  const d=await r.json();if(!r.ok||!d.ok)throw new Error(d.error||r.status);location.href=d.home;}
 catch(e){alert('Не удалось переключить режим: '+e.message)}});})();</script>"""


def inject(page):
    """Добавляет плашку переключения режима перед </body> (один раз)."""
    if 'id="mh-mode"' in page:
        return page
    i = page.lower().rfind("</body>")
    return page + SWITCH if i < 0 else page[:i] + SWITCH + page[i:]


async def mode_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.method != "GET" or "text/html" not in (response.headers.get("content-type") or ""):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type")}
    try:
        body = inject(body.decode("utf-8")).encode("utf-8")
    except UnicodeDecodeError:
        pass
    return Response(content=body, status_code=response.status_code, headers=headers, media_type="text/html; charset=utf-8")
