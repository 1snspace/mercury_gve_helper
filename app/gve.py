"""Режим работы сервиса: «ХС» (прежняя работа) или «ГВЭ» (оформление ВСЭ).

Режим хранится в data/mode.json. Переключатель — плашка в правом нижнем углу каждой HTML-страницы.
В режиме ГВЭ главная — тот же /admin, но без отчётов АПК / сверки / научной работы и с урезанными правилами:
всё это делается на выходе (mode_middleware), сами страницы ХС не меняются.
Подключение в ext_api.py:
    from .gve import router as gve_router, mode_middleware
    app.middleware("http")(mode_middleware)
    app.include_router(gve_router)
"""
import json
import re
import threading

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from . import act_store, editor_api, gve_days, gve_rules
from .inventories_page import router as inventories_router
from .inventory_fill import router as inventory_fill_router
from .inventory_upload import INVENTORY_PATCH, router as inventory_upload_router

router = APIRouter()
router.include_router(inventories_router)       # страница «Все загруженные описи»: /inventories
router.include_router(inventory_upload_router)  # загрузка описей на вкладках убойников
router.include_router(inventory_fill_router)    # автозаполнение бирок и весов: /api/gve/...
MODES = ("hs", "gve")
HOME = {"hs": "/admin", "gve": "/admin"}
REPORT_PREFIXES = ("/apk", "/sverka", "/nauka")
HIDE_SECTIONS = ("tol", "shelf", "pack", "labels", "notice", "acted")
ACTS_LINK = "<a class='b' href='/acts'>Все загруженные акты</a>"
INVENTORIES_LINK = "<a class='b' href='/inventories'>Все загруженные описи</a>"
SEC_OLD = "function sec(id,title,tg,body){return "
REPORT_LINK = re.compile(r"<a class='b' href='/(?:apk|sverka|nauka)'>.*?</a>", re.S)
_lock = threading.Lock()

# Проверка правил (/admin/api/rules/check) в ГВЭ не показывает замечания по убранным разделам: выморозка, допуски, сроки годности,
# упаковка, этикетки и клейма, примечание для туш, расчёт весов редактора актов. Сами правила в rules.json не трогаются.
RULES_CHECK_FILTER = r"""(function(){const f=window.fetch,h=/^(tolerance_kg|freeze|shelf_life|no_shelf_life|packaging|sack_kg|labels|stamp_codes|notice|act_editor)/;
window.fetch=function(u){const p=f.apply(this,arguments);
 if(String(u).indexOf('/admin/api/rules/check')<0)return p;
 return p.then(r=>r.clone().json().then(j=>{j.problems=(j.problems||[]).filter(x=>!h.test(x.path||''));
  return new Response(JSON.stringify(j),{status:r.status,statusText:r.statusText,headers:{'Content-Type':'application/json'}})}))}})();
"""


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


@router.get("/gve", response_class=HTMLResponse)
def gve_page():
    return gve_days.page()


def is_report_path(path):
    """Страницы отчётов ХС (АПК, сверка, научная работа), которых нет в режиме ГВЭ."""
    return path.startswith(REPORT_PREFIXES)


def strip_home(text):
    """Ответ /api/home без кнопок трёх отчётов и с кнопкой «Все загруженные описи» после «Все загруженные акты»."""
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if isinstance(data, dict) and isinstance(data.get("html"), str):
        page = REPORT_LINK.sub("", data["html"])
        if INVENTORIES_LINK not in page:
            page = page.replace(ACTS_LINK, ACTS_LINK + INVENTORIES_LINK, 1)
        data["html"] = page
    return json.dumps(data, ensure_ascii=False)


def gve_admin(page):
    """Страница /admin для режима ГВЭ: другое название, без вкладки «Редактор актов», без лишних разделов правил
    (включая выморозку), с разделами «ВСЭ» и «Автозаполнение» после «Предназначений» и с загрузкой описей на вкладках убойников."""
    for part in (editor_api.NAV_BTN, editor_api.SECTION, editor_api.SCRIPT):   # вкладка «Редактор актов» целиком
        page = page.replace(part, "", 1)
    hide = json.dumps(list(HIDE_SECTIONS))
    new = (RULES_CHECK_FILTER + gve_rules.extra_js()
           + "function sec(id,title,tg,body){if(" + hide + ".includes(id))return '';"
           + "var h=gveSec0(id,title,tg,body);return id==='purp'?h+gveExtra():h}"
           + "function gveSec0(id,title,tg,body){return ")
    page = page.replace(SEC_OLD, new, 1).replace("Меркурий-помощник", "ГВЭ-помощник")
    i = page.lower().rfind("</body>")
    if i >= 0 and INVENTORY_PATCH not in page:         # карточка «Загрузить опись» на вкладках убойников
        page = page[:i] + INVENTORY_PATCH + page[i:]
    return page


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
    gve_on = request.method == "GET" and get_mode() == "gve"
    if gve_on and is_report_path(request.url.path):
        return RedirectResponse("/admin", status_code=303)
    response = await call_next(request)
    if request.method != "GET":
        return response
    ctype = response.headers.get("content-type") or ""
    is_html = "text/html" in ctype
    is_home = gve_on and request.url.path == "/api/home" and "json" in ctype
    if not (is_html or is_home):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type")}
    media = "application/json" if is_home else "text/html; charset=utf-8"
    try:
        text = body.decode("utf-8")
        if is_home:
            text = strip_home(text)
        else:
            if gve_on and request.url.path == "/admin":
                text = gve_admin(text)
            text = inject(text)
        body = text.encode("utf-8")
    except UnicodeDecodeError:
        pass
    return Response(content=body, status_code=response.status_code, headers=headers, media_type=media)
