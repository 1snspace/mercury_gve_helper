"""Страница «Все загруженные описи» (режим ГВЭ): слева дерево убойник → дата, справа выбранная опись как в Excel.

Подключается в ext_api.py: app.include_router(inventories_router).
"""
import html
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from . import inventory_store, inventory_view

router = APIRouter()
e = html.escape
ORDER = ("antipauta", "tazovsky", "gyda")
fdate = lambda iso: "—" if not iso else "{2}.{1}.{0}".format(*iso.split("-"))


def tree():
    """[{point, point_name, items: [{id, date, owners, animals, filename}]}]; убойники по порядку вкладок, даты новые сверху."""
    by = {}
    for i in inventory_store.list_inventories():
        by.setdefault(i["point"], []).append(i)
    points = [p for p in ORDER if p in by] + sorted(p for p in by if p not in ORDER)
    return [{"point": p, "point_name": inventory_store.POINTS.get(p, p),
             "items": sorted(by[p], key=lambda x: (x["date"], x["id"]), reverse=True)} for p in points]


def tree_html(selected):
    out = []
    for p in tree():
        items = "".join(
            f'<div class="ai{" sel" if i["id"] == selected else ""}"><a href="/inventories?inv={i["id"]}">{fdate(i["date"])}</a> '
            f'<small>{i["owners"]} влад. · {i["animals"]} гол.</small></div>' for i in p["items"])
        out.append(f'<details open><summary><b>{e(p["point_name"])}</b> <small>({len(p["items"])})</small></summary>{items}</details>')
    return "".join(out) or '<p class="muted">Описей пока нет. Загрузите их на главной, во вкладке убойника.</p>'


def sheet_html(sh):
    total = sum(sh["cols"])
    rows = []
    for r in sh["rows"]:
        tds = "".join(f'<td colspan="{c["cs"]}" rowspan="{c["rs"]}" style="{e(c["css"])}">{e(c["t"])}</td>' for c in r["cells"])
        rows.append(f'<tr style="height:{r["h"]}px">{tds}</tr>')
    cols = "".join(f'<col style="width:{w}px">' for w in sh["cols"])
    note = '<p class="muted">Показаны первые строки листа: остальное не помещается.</p>' if sh.get("truncated") else ""
    return f'<div class="xlw"><table class="xl" style="width:{total}px"><colgroup>{cols}</colgroup><tbody>{"".join(rows)}</tbody></table></div>{note}'


def viewer_html(inv, sheets, sheet):
    if inv is None:
        return '<div class="card muted">Выберите опись слева.</div>'
    sheet = sheet if 0 <= sheet < len(sheets) else 0
    tabs = "".join(
        f'<b class="tab on">{e(s["name"])}</b>' if n == sheet else f'<a class="tab" href="/inventories?inv={inv["id"]}&sheet={n}">{e(s["name"])}</a>'
        for n, s in enumerate(sheets))
    body = sheet_html(sheets[sheet]) if sheets else '<p class="muted">В файле нет видимых листов.</p>'
    return (f'<div class="card"><div class="acthead"><b>{e(inv["point_name"])} · {fdate(inv["date"])}</b>'
            f'<small>{e(inv["filename"] or "")} · загружена {e(inv["uploaded_at"] or "")} · {inv["owners"]} влад., {inv["animals"]} гол.</small></div>'
            f'<div class="row"><a href="/inventories/{inv["id"]}/download"><button class="sec">Скачать исходный файл</button></a>'
            '<label>Масштаб <select id="zoom">' + "".join(f'<option value="{z}">{int(z * 100)}%</option>' for z in (0.5, 0.6, 0.7, 0.8, 0.9, 1)) + '</select></label>'
            '<input id="find" placeholder="Найти бирку или владельца" size="28"><span id="found" class="muted"></span>'
            f'<form method="post" action="/inventories/{inv["id"]}/delete" onsubmit="return confirm(\'Удалить опись?\')" style="margin-left:auto">'
            '<button class="danger">Удалить опись</button></form></div>'
            f'<div class="tabs">{tabs}</div></div><div class="card zw">{body}</div>')


CSS = """<style>
 body{font:14px Arial,sans-serif;margin:0;background:#f6f7f9;color:#18181b}
 header{background:#fff;border-bottom:1px solid #e4e4e7;padding:12px 24px;display:flex;gap:20px;align-items:baseline}
 header h1{font-size:18px;margin:0} a{color:#4338ca}
 .wrap{display:flex;gap:16px;padding:16px 24px;align-items:flex-start}
 aside{width:250px;flex:none;background:#fff;border:1px solid #e4e4e7;border-radius:12px;padding:10px 12px;max-height:88vh;overflow:auto;position:sticky;top:8px}
 aside details{margin:2px 0} aside summary{cursor:pointer;padding:3px 0}
 .ai{padding:2px 4px 2px 16px;border-radius:6px}.ai.sel{background:#eef2ff;font-weight:600}.ai a{text-decoration:none}
 section{flex:1;min-width:0}
 .card{background:#fff;border:1px solid #e4e4e7;border-radius:12px;padding:14px 16px;margin-bottom:14px}
 .acthead{display:flex;gap:12px;align-items:baseline;margin-bottom:8px}.row{display:flex;gap:12px;flex-wrap:wrap;margin:8px 0;align-items:center}
 .muted,small{color:#71717a}
 button{font:14px Arial;cursor:pointer;padding:6px 12px;border-radius:8px;border:1px solid #d4d4d8;background:#fff}
 button.danger{border-color:#fca5a5;color:#b91c1c}
 .tabs{margin-top:6px}.tab{display:inline-block;padding:5px 12px;margin-right:4px;border:1px solid #d4d4d8;border-radius:8px 8px 0 0;text-decoration:none;color:#18181b;background:#f4f4f5}
 .tab.on{background:#4338ca;color:#fff;border-color:#4338ca}
 .xlw{overflow:auto;max-height:78vh;background:#fff;border:1px solid #d4d4d8;border-radius:8px;padding:6px}
 table.xl{border-collapse:collapse;table-layout:fixed}table.xl td{padding:0 3px;overflow:hidden;white-space:nowrap;text-overflow:clip}
 table.xl td.hit{outline:2px solid #f59e0b;outline-offset:-2px;background:#fde68a !important}
</style>"""

SCRIPT = """<script>
const zoomVal=()=>+(localStorage.getItem('invZoom')||0.8);
function applyZoom(){const z=document.getElementById('zoom');if(!z)return;z.value=String(zoomVal());document.querySelectorAll('.zw').forEach(w=>w.style.zoom=zoomVal());}
document.addEventListener('change',ev=>{if(ev.target.id==='zoom'){localStorage.setItem('invZoom',ev.target.value);applyZoom()}});
document.addEventListener('input',ev=>{if(ev.target.id!=='find')return;
 const q=ev.target.value.trim().toLowerCase();const cells=[...document.querySelectorAll('table.xl td')];
 cells.forEach(td=>td.classList.remove('hit'));const out=document.getElementById('found');
 if(!q){out.textContent='';return}
 const hits=cells.filter(td=>td.textContent.toLowerCase().includes(q));hits.forEach(td=>td.classList.add('hit'));
 out.textContent=hits.length?('Найдено: '+hits.length):'Не найдено';if(hits.length)hits[0].scrollIntoView({block:'center',inline:'center'});});
applyZoom();
</script>"""


def page(inv_id=None, sheet=0):
    inv, sheets, err = None, [], ""
    if inv_id:
        inv = inventory_store.get_inventory(inv_id)
        src = inventory_store.get_source(inv_id) if inv else None
        if inv and src:
            try:
                sheets = inventory_view.sheet_views(src[1])
            except Exception as ex:
                err = f'<div class="card" style="color:#b91c1c">Не удалось открыть опись: {e(str(ex))}</div>'
        elif inv_id:
            err = '<div class="card" style="color:#b91c1c">Опись не найдена.</div>'
            inv = None
    body = err or viewer_html(inv, sheets, sheet)
    return (f"<!doctype html><meta charset='utf-8'><title>Загруженные описи</title>{CSS}"
            "<header><a href='/admin'>← на главную</a><h1>Загруженные описи</h1></header>"
            f'<div class="wrap"><aside>{tree_html(inv["id"] if inv else None)}</aside><section id="viewer">{body}</section></div>{SCRIPT}')


@router.get("/inventories", response_class=HTMLResponse)
def inventories_page(inv: int = 0, sheet: int = 0):
    return page(inv or None, sheet)


@router.get("/inventories/{inv_id}/download")
def download(inv_id: int):
    src = inventory_store.get_source(inv_id)
    if not src:
        return JSONResponse({"error": "Опись не найдена"}, status_code=404)
    name, content = src
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8\'\'" + quote(name or "opis.xlsx")})


@router.post("/inventories/{inv_id}/delete")
def delete(inv_id: int):
    inventory_store.delete_inventory(inv_id)
    return RedirectResponse("/inventories", status_code=303)
