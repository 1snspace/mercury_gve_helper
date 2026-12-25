"""Общая «обвязка» страниц: шестерёнка настроек в правом верхнем углу и раздел «Настройки» на странице /admin.

Все страницы сервиса отдаются готовыми строками HTML, поэтому обвязка добавляется одним проходом на выходе (process в ext_api.py):
  * на /admin: кнопка-шестерёнка в шапке, вкладка «Правила» переезжает в «Настройки» (подразделы «Правила» и «Оформление»),
    в «Правилах» появляется карточка «База актов» с выгрузкой;
  * на остальных HTML-страницах (/plan, /acts, /apk, ...): шестерёнка в правом верхнем углу со ссылкой на /admin#settings.
Если на странице не нашлись нужные места, она отдаётся как есть (и с шестерёнкой в углу), поэтому правка /admin не сломает вкладки.
Ко всем страницам добавляется ссылка на /theme.css (appearance.py): тема, акцентный цвет, стиль кнопок и фон.
"""
from fastapi import Request
from fastapi.responses import Response

from .appearance import LOOK_SCRIPT, THEME_LINK
from .rules_ui import RULES_SCRIPT

GEAR_ID = "mh-gear"
GEAR_STYLE = ("<style>#mh-gear{position:fixed;top:8px;right:12px;z-index:9999;width:34px;height:34px;display:flex;align-items:center;"
              "justify-content:center;border:1px solid #d4d4d8;border-radius:50%;background:#fff;color:#52525b;text-decoration:none;"
              "font:20px/1 Arial,sans-serif;box-shadow:0 1px 3px #0002}#mh-gear:hover{background:#eef2ff;color:#4338ca}</style>")
GEAR_LINK = GEAR_STYLE + '<a id="mh-gear" href="/admin#settings" title="Настройки">⚙</a>'

HEADER_GEAR = '<button id="gearBtn" title="Настройки" onclick="openSettings()">⚙</button>'
ADMIN_STYLE = r"""<style>
 nav button[data-tab="rules"]{display:none}
 /* Верхняя область закреплена; размеры шрифта, кнопок и промежутков заданы в em от ширины окна: при сужении окна или смене масштаба
    все кнопки уменьшаются вместе и остаются в одной строке, ничего не переносится (в том числе при смене подписи кнопки «Звук») */
 header{position:sticky;top:0;z-index:100;flex-wrap:nowrap!important;white-space:nowrap;font-size:clamp(9px,1vw,14px);
  gap:1.4em!important;padding:.9em 1.6em!important}
 header h1{font-size:1.3em!important;flex:none}
 header nav{display:flex;flex:0 1 auto;gap:.2em;min-width:0}
 header button{font-size:1em!important;padding:.55em .9em!important;white-space:nowrap;flex:none;border-radius:.6em}
 header .svc{display:flex;flex:none;gap:.4em;margin-left:auto!important}header .svc button{margin-left:0!important}
 #sndBtn{min-width:11.8em;text-align:center}
 #gearBtn{margin-left:0!important;width:2em;height:2em;padding:0!important;border-radius:50%!important;font-size:1.35em!important;display:flex;align-items:center;justify-content:center}
 #gearBtn{border:1px solid #d4d4d8;background:#fff;color:#52525b;line-height:1;cursor:pointer}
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
 look.innerHTML='<div class="card"><small>Загружаю…</small></div>';
 if(window.mhLookInit)mhLookInit(look);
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
    page = page.replace("Код клейма Гыда (пока не задан)", "Код клейма Гыда")              # код уже задан в rules.json
    i = page.rindex("</body>")
    return page[:i] + ADMIN_STYLE + LOOK_SCRIPT + ADMIN_SCRIPT + RULES_SCRIPT + page[i:]


def with_theme(page, kind="page"):
    """Метка вида страницы и ссылка на /theme.css (оформление из «Настройки → Оформление»): в начало страницы, после <head> или doctype.
    Метка html[data-mh] нужна, чтобы кнопки страниц без своих классов (/apk, /plan ...) оформлялись как главные, а вкладки /admin не трогались."""
    if 'id="mh-theme"' in page:
        return page
    low = page.lower()
    i = low.find("<head>")
    if i >= 0:
        i += len("<head>")
    elif low.lstrip().startswith("<!doctype"):
        i = low.find(">") + 1
    else:
        i = 0
    return page[:i] + f"<script>document.documentElement.setAttribute('data-mh','{kind}')</script>" + THEME_LINK + page[i:]


def decorate(path, page):
    """HTML страницы с обвязкой и оформлением."""
    if f'id="{GEAR_ID}"' in page or 'id="gearBtn"' in page:
        return with_theme(page)
    if path == "/admin":
        done = decorate_admin(page)
        if done is not None:
            return with_theme(done, "admin")
    i = page.lower().rfind("</body>")
    return with_theme(page + GEAR_LINK if i < 0 else page[:i] + GEAR_LINK + page[i:])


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
