"""Общая «обвязка» страниц: шестерёнка настроек в правом верхнем углу и раздел «Настройки» на странице /admin.

Все страницы сервиса отдаются готовыми строками HTML, поэтому обвязка добавляется одним проходом на выходе (process в ext_api.py):
  * на /admin: кнопка-шестерёнка в шапке, вкладка «Правила» переезжает в «Настройки» (подразделы «Правила» и «Оформление»),
    в «Правилах» появляется карточка «База актов» с выгрузкой;
  * на остальных HTML-страницах (/plan, /acts, /apk, ...): шестерёнка в правом верхнем углу со ссылкой на /admin#settings.
Если на странице не нашлись нужные места, она отдаётся как есть (и с шестерёнкой в углу), поэтому правка /admin не сломает вкладки.
"""
from fastapi import Request
from fastapi.responses import Response

GEAR_ID = "mh-gear"
GEAR_STYLE = ("<style>#mh-gear{position:fixed;top:8px;right:12px;z-index:9999;width:34px;height:34px;display:flex;align-items:center;"
              "justify-content:center;border:1px solid #d4d4d8;border-radius:50%;background:#fff;color:#52525b;text-decoration:none;"
              "font:20px/1 Arial,sans-serif;box-shadow:0 1px 3px #0002}#mh-gear:hover{background:#eef2ff;color:#4338ca}</style>")
GEAR_LINK = GEAR_STYLE + '<a id="mh-gear" href="/admin#settings" title="Настройки">⚙</a>'

HEADER_GEAR = '<button id="gearBtn" title="Настройки" onclick="openSettings()">⚙</button>'
ADMIN_STYLE = r"""<style>
 nav button[data-tab="rules"]{display:none}
 #gearBtn{margin-left:10px;width:36px;height:36px;border:1px solid #d4d4d8;border-radius:50%;background:#fff;color:#52525b;font-size:20px;line-height:1;cursor:pointer;padding:0}
 #gearBtn:hover,#gearBtn.on{background:#eef2ff;color:#4338ca;border-color:#c7d2fe}
 .setbar h2{margin:0 0 10px;font-size:20px}
 .setbar .subtabs{margin-bottom:14px}
</style>"""
ADMIN_SCRIPT = r"""<script>
(function(){
 const btn=document.querySelector('nav button[data-tab="rules"]'),sec=document.getElementById('tab-rules');
 if(!btn||!sec)return;
 const pane=document.createElement('div');pane.id='rulesPane';
 while(sec.firstChild)pane.appendChild(sec.firstChild);
 const bar=document.createElement('div');bar.className='setbar';
 bar.innerHTML='<h2>Настройки</h2><div class="subtabs"><button class="on" data-sub="rules">Правила</button><button data-sub="look">Оформление</button></div>';
 const look=document.createElement('div');look.id='lookPane';look.className='hidden';
 look.innerHTML='<div class="card"><b>Оформление</b><br><small>Здесь появятся темы, фоны, стили кнопок и звуки сигналов.</small></div>';
 const data=document.createElement('div');data.className='card';data.id='dataCard';
 data.innerHTML='<b>База актов</b><br><small>Резервная копия базы с загруженными актами (файл data/mercury.db). Файл можно положить обратно в папку data при переносе на другой компьютер. «Акты (JSON)» — те же акты в читаемом виде.</small>'
  +'<p><a href="/admin/api/export/db"><button class="sec">Скачать базу (SQLite)</button></a> <a href="/admin/api/export/acts.json"><button class="sec">Скачать акты (JSON)</button></a></p>';
 pane.insertBefore(data,pane.firstChild);
 sec.append(bar,pane,look);
 const sub=k=>{
  pane.classList.toggle('hidden',k!=='rules');look.classList.toggle('hidden',k!=='look');
  bar.querySelectorAll('.subtabs button').forEach(b=>b.classList.toggle('on',b.dataset.sub===k));
 };
 bar.querySelectorAll('.subtabs button').forEach(b=>b.onclick=()=>sub(b.dataset.sub));
 const gear=document.getElementById('gearBtn');
 window.openSettings=function(){btn.click();sub('rules')};
 document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>{if(gear)gear.classList.toggle('on',b===btn)}));
 if(location.hash==='#settings')openSettings();
})();
</script>"""

A_NAV, A_SECTION, A_HEADER_END = '<button data-tab="rules">Правила</button>', '<section id="tab-rules" class="hidden">', "</header>"


def decorate_admin(page):
    """Страница /admin с шестерёнкой и разделом «Настройки»; None, если в ней нет нужных мест."""
    if A_NAV not in page or A_SECTION not in page or A_HEADER_END not in page or "</body>" not in page:
        return None
    page = page.replace(A_HEADER_END, HEADER_GEAR + A_HEADER_END, 1)
    i = page.rindex("</body>")
    return page[:i] + ADMIN_STYLE + ADMIN_SCRIPT + page[i:]


def decorate(path, page):
    """HTML страницы с обвязкой."""
    if f'id="{GEAR_ID}"' in page or 'id="gearBtn"' in page:
        return page
    if path == "/admin":
        done = decorate_admin(page)
        if done is not None:
            return done
    i = page.lower().rfind("</body>")
    return page + GEAR_LINK if i < 0 else page[:i] + GEAR_LINK + page[i:]


async def process(request: Request, response):
    """Для GET-ответов text/html добавляет обвязку; всё остальное возвращается без изменений."""
    if request.method != "GET" or "text/html" not in (response.headers.get("content-type") or ""):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type")}
    try:
        text = decorate(request.url.path, body.decode("utf-8"))
    except UnicodeDecodeError:
        return Response(content=body, status_code=response.status_code, headers=headers, media_type="text/html")
    return Response(content=text.encode("utf-8"), status_code=response.status_code, headers=headers, media_type="text/html; charset=utf-8")
