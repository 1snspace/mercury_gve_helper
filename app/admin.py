"""Стартовая страница: дни, убойники с актами, правила, управление сервисом.

Подключается в ext_api.py:
    from .admin import router as admin_router
    app.include_router(admin_router)
"""
import json
import os
import shutil
import sys
import tempfile
import threading

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse

from . import statuses, act_store
from .act_parser import parse_act

router = APIRouter()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES_PATH = os.path.join(ROOT, "rules.json")
BACKUP_PATH = RULES_PATH + ".bak"


@router.get("/admin", response_class=HTMLResponse)
def admin_page():
    return PAGE


@router.get("/admin/api/days")
def api_days(only_open: bool = False):
    data = statuses.unclosed() if only_open else statuses.days()
    return JSONResponse(data)


@router.get("/admin/api/acts")
def api_acts(point: str = ""):
    """Акты убойника с владельцами и отметками «забиты» / «заморожены»."""
    marks = {(d["point"], d["day"], o["owner"]): o for d in statuses.days() for o in d["owners"]}
    out = []
    for a in act_store.list_acts():
        if point and a["point"] != point:
            continue
        real = [s for s in a["scopes"] if not statuses.is_total(s["key"])]
        owners = []
        for s in (real or a["scopes"]):
            m = marks.get((a["point"], a["date"], s["key"]), {})
            owners.append({"owner": s["key"], "label": s["label"] or "Все владельцы", "owner_type": s["owner_type"],
                           "slaughtered": bool(m.get("slaughtered")), "frozen": bool(m.get("frozen"))})
        out.append({"id": a["id"], "point": a["point"], "point_name": act_store.POINT_NAMES.get(a["point"], a["point"]),
                    "date": a["date"], "label": a["label"], "filename": a["filename"],
                    "uploaded_at": a["uploaded_at"], "owners": owners})
    return JSONResponse(out)


@router.post("/admin/api/acts/{act_id}/delete")
def api_delete_act(act_id: int):
    """Удаляет акт целиком (все его владельцы). Отметки дней остаются и вернутся при повторной загрузке."""
    act_store.delete_act(act_id)
    return JSONResponse({"ok": True})


@router.post("/admin/api/upload-act")
async def api_upload_act(file: UploadFile = File(...), act_date: str = Form(""), point: str = Form(""),
                         owner_type: str = Form("")):
    """Загрузка акта со страницы убойника. owner_type (spk / private) нужен только для проверки."""
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "act.xlsx")
    try:
        with open(path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        parsed = parse_act(path, file.filename or "", act_date or None, point or None)
        if not parsed["point"]:
            return JSONResponse({"error": "Не удалось определить убойник — укажите дату и убойник вручную"})
        act_id = act_store.save_act(parsed, file.filename)
    except Exception as ex:
        return JSONResponse({"error": f"Ошибка чтения файла: {ex}"})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    saved = next((a for a in act_store.list_acts() if a["id"] == act_id), None)
    scopes = (saved or {}).get("scopes", [])
    warning = ""
    if owner_type in ("spk", "private") and scopes and not any(s["owner_type"] == owner_type for s in scopes):
        want = "бригад СПК" if owner_type == "spk" else "частников"
        warning = f"В загруженном акте нет владельцев типа «{want}». Акт сохранён; проверьте, ту ли вкладку выбрали."
    return JSONResponse({"ok": True, "id": act_id, "label": (saved or {}).get("label", ""),
                         "owners": len(scopes), "notes": parsed.get("notes", []), "warning": warning})


@router.post("/admin/api/mark")
async def api_mark(request: Request):
    b = await request.json()
    statuses.mark(b["point"], b["day"], b["owner"], b.get("slaughtered"), b.get("frozen"))
    return JSONResponse({"ok": True})


@router.post("/admin/api/mark-range")
async def api_mark_range(request: Request):
    b = await request.json()
    n = statuses.mark_range(b["until"], b.get("since") or None, b.get("point") or None)
    return JSONResponse({"ok": True, "marked": n})


@router.post("/admin/api/mark-act")
async def api_mark_act(request: Request):
    """Отметка из окна расширения по actId и scope."""
    b = await request.json()
    act = act_store.get_act(int(b["actId"]), b.get("actScope") or None)
    if not act:
        return JSONResponse({"ok": False, "error": "Акт не найден"}, status_code=404)
    statuses.mark(act["point"], act["date"], act["scope"], b.get("slaughtered"), b.get("frozen"))
    sl, fr, state = statuses.owner_state(act["point"], act["date"], act["scope"])
    return JSONResponse({"ok": True, "label": act["label"], "state": state, "slaughtered": sl, "frozen": fr})


@router.get("/admin/api/mark-act")
def api_mark_act_get(actId: int, actScope: str = ""):
    act = act_store.get_act(actId, actScope or None)
    if not act:
        return JSONResponse({"ok": False}, status_code=404)
    sl, fr, state = statuses.owner_state(act["point"], act["date"], act["scope"])
    return JSONResponse({"ok": True, "label": act["label"], "state": state, "slaughtered": sl, "frozen": fr})


@router.get("/admin/api/rules")
def api_rules():
    with open(RULES_PATH, encoding="utf-8") as f:
        return JSONResponse(json.load(f))


@router.post("/admin/api/rules")
async def api_save_rules(request: Request):
    """Сохраняет правила. Перед записью предыдущая версия копируется в rules.json.bak."""
    data = await request.json()
    if not isinstance(data, dict):
        return JSONResponse({"ok": False, "error": "Ожидается объект JSON"}, status_code=400)
    if os.path.exists(RULES_PATH):
        shutil.copyfile(RULES_PATH, BACKUP_PATH)
    tmp = RULES_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, RULES_PATH)
    return JSONResponse({"ok": True})


@router.post("/admin/api/rules/restore")
async def api_restore_rules():
    """Возвращает предыдущую сохранённую версию правил."""
    if not os.path.exists(BACKUP_PATH):
        return JSONResponse({"ok": False, "error": "Предыдущей версии нет"}, status_code=404)
    shutil.copyfile(BACKUP_PATH, RULES_PATH)
    return JSONResponse({"ok": True})


def _later(fn, delay=0.4):
    """Ответ успевает уйти в браузер, и только потом сервис выключается."""
    threading.Timer(delay, fn).start()


def _guard(request: Request):
    """Защита от чужих страниц: нужен заголовок X-Helper."""
    return request.headers.get("x-helper") == "1"


@router.post("/admin/api/restart")
async def api_restart(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False}, status_code=403)
    _later(lambda: os.execv(sys.executable, [sys.executable] + sys.argv))
    return JSONResponse({"ok": True})


@router.post("/admin/api/stop")
async def api_stop(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False}, status_code=403)
    _later(lambda: os._exit(0))
    return JSONResponse({"ok": True})


PAGE = r"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><title>Меркурий-помощник</title>
<style>
 body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f6f7f9;color:#18181b}
 header{background:#fff;border-bottom:1px solid #e4e4e7;padding:14px 24px;display:flex;gap:20px;align-items:center}
 h1{font-size:18px;margin:0} h3{margin:0 0 4px} h4{margin:14px 0 6px}
 nav button{background:none;border:none;font-size:14px;padding:8px 12px;border-radius:8px;cursor:pointer;color:#52525b}
 nav button.active{background:#eef2ff;color:#4338ca;font-weight:600}
 .svc{margin-left:auto}.svc button{padding:6px 12px;border:1px solid #d4d4d8;background:#fff;border-radius:8px;cursor:pointer;margin-left:6px}
 main{padding:24px;max-width:1150px;margin:0 auto}
 .card{background:#fff;border:1px solid #e4e4e7;border-radius:12px;padding:16px;margin-bottom:16px}
 table{width:100%;border-collapse:collapse;font-size:14px}
 th,td{text-align:left;padding:8px;border-bottom:1px solid #f1f1f4;vertical-align:top}
 .pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:12px}
 .closed{background:#dcfce7;color:#166534}.half{background:#fef3c7;color:#92400e}.open{background:#fee2e2;color:#991b1b}
 .hidden{display:none} label{margin-right:12px;white-space:nowrap}
 textarea{width:100%;font-family:ui-monospace,Menlo,monospace;font-size:13px;border:1px solid #d4d4d8;border-radius:8px;padding:8px;box-sizing:border-box}
 button.primary{background:#4338ca;color:#fff;border:none;padding:9px 16px;border-radius:8px;cursor:pointer}
 button.sec{background:#fff;border:1px solid #d4d4d8;padding:8px 14px;border-radius:8px;cursor:pointer}
 button.danger{background:#fff;border:1px solid #fca5a5;color:#b91c1c;padding:6px 12px;border-radius:8px;cursor:pointer}
 input,select{padding:6px;border:1px solid #d4d4d8;border-radius:6px} small{color:#71717a}
 .tag{display:inline-block;font-size:12px;padding:2px 8px;border-radius:999px;margin-left:8px;vertical-align:middle}
 .tag.on{background:#dcfce7;color:#166534}.tag.off{background:#f4f4f5;color:#71717a}
 .row{display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end;margin:10px 0}
 .row label{display:flex;flex-direction:column;gap:4px;font-size:13px;color:#3f3f46;white-space:normal}
 .dt input,.dt select{width:100%;box-sizing:border-box} .dt td{padding:4px}
 .msg{margin-left:10px}.err{color:#c62828}.ok{color:#166534}.warn{color:#b26a00}
 .subtabs button{border:1px solid #d4d4d8;background:#fff;padding:6px 14px;border-radius:8px;cursor:pointer;margin-right:6px}
 .subtabs button.on{background:#4338ca;color:#fff;border-color:#4338ca}
 .acthead{display:flex;gap:12px;align-items:center;margin-bottom:8px}
</style></head><body>
<header><h1>Меркурий-помощник</h1><nav>
 <button data-tab="days" class="active">Дни</button><button data-tab="antipauta">Антипаюта</button>
 <button data-tab="tazovsky">Тазовский</button><button data-tab="gyda">Гыда</button><button data-tab="rules">Правила</button>
</nav>
<span class="svc"><button onclick="svc('restart')">Перезапустить сервис</button><button onclick="svc('stop')">Остановить</button></span>
</header><main>
<section id="tab-days">
 <div id="home"></div>
 <div class="card"><b>Статусы дней</b><br><small>День закрыт, когда у каждого владельца акта отмечены «забиты» и «заморожены».
 Показаны только дни, по которым загружен акт.</small><br><br>
 <label><input type="checkbox" id="onlyOpen" onchange="loadDays()"> только незакрытые до сегодняшнего дня</label></div>
 <div class="card"><b>Отметить закрытые дни</b><br><small>В базе нет данных о транзакциях, поэтому отметка ставится по диапазону дат: выбери, до какого дня всё уже оформлено.</small><br><br>
  с <input type="date" id="rngSince"> по <input type="date" id="rngUntil">
  <select id="rngPoint"><option value="">все убойники</option><option value="antipauta">Антипаюта</option><option value="tazovsky">Тазовский</option><option value="gyda">Гыда</option></select>
  <button class="primary" onclick="markRange()">Отметить забитыми и замороженными</button> <span id="rngMsg"></span></div>
 <div class="card"><table id="days"><thead><tr><th>Убойник</th><th>Дата</th><th>Статус</th><th>Владельцы</th></tr></thead><tbody></tbody></table></div>
</section>
<section id="tab-point" class="hidden"></section>
<section id="tab-rules" class="hidden">
 <div class="card"><small>Правила хранятся в rules.json. Каждый раздел сохраняется своей кнопкой, после чего сервис перезапускается сам и новые значения начинают действовать.
 Несохранённые правки в других разделах при этом сбрасываются. Перед каждым сохранением предыдущая версия копируется в rules.json.bak.</small>
 <p><button class="sec" onclick="restoreRules()">Вернуть предыдущую версию</button><span id="rulesMsg" class="msg"></span></p></div>
 <div id="rulesForm"></div>
 <details class="card"><summary>Расширенный режим: правка JSON целиком</summary><br>
  <textarea id="rulesBox" style="height:320px"></textarea>
  <p><button class="sec" onclick="saveJson()">Сохранить JSON и применить</button></p></details>
</section>
</main>
<script>
async function loadHome(){
 try{
  const d=await (await fetch('/api/home')).json();
  document.getElementById('home').innerHTML=d.html;
  const m=new URLSearchParams(location.search).get('msg');
  if(m) document.getElementById('homeMsg').textContent=m;
 }catch(e){}
}
const _loadDays=loadDays;
loadDays=function(){ _loadDays.apply(this,arguments); loadHome(); };
loadHome();
let DAYS=[],R={},POINT=null,SUB='all',ACTS=[],UPMSG='';
const POINTS={antipauta:'Антипаюта',tazovsky:'Тазовский',gyda:'Гыда'};
const NAMES={closed:'закрыт',half:'наполовину',open:'не закрыт'};
const fmt=d=>d.split('-').reverse().join('.');
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const J={'Content-Type':'application/json'};
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('nav button').forEach(x=>x.classList.remove('active'));b.classList.add('active');
 ['tab-days','tab-point','tab-rules'].forEach(t=>document.getElementById(t).classList.add('hidden'));
 const t=b.dataset.tab;
 if(POINTS[t]){POINT=t;SUB='all';UPMSG='';document.getElementById('tab-point').classList.remove('hidden');loadPoint()}
 else{POINT=null;document.getElementById('tab-'+t).classList.remove('hidden');if(t==='rules')loadRules();else loadDays()}
});
async function loadDays(){
 const only=document.getElementById('onlyOpen').checked;
 DAYS=await (await fetch('/admin/api/days?only_open='+only)).json();
 document.querySelector('#days tbody').innerHTML=DAYS.map(d=>{
  const ow=d.owners.map(o=>`${o.label||'Все владельцы'}: ${o.slaughtered?'забиты':'—'} / ${o.frozen?'заморожены':'—'}`).join('<br>');
  return `<tr><td>${d.point_name}</td><td>${fmt(d.day)}</td><td><span class="pill ${d.state}">${NAMES[d.state]}</span></td><td>${ow}</td></tr>`}).join('')||'<tr><td colspan=4>Нет данных</td></tr>';
}
async function markRange(){
 const until=document.getElementById('rngUntil').value;
 if(!until){document.getElementById('rngMsg').textContent='Укажи дату «по»';return}
 const body={until,since:document.getElementById('rngSince').value,point:document.getElementById('rngPoint').value};
 const r=await (await fetch('/admin/api/mark-range',{method:'POST',headers:J,body:JSON.stringify(body)})).json();
 document.getElementById('rngMsg').textContent='Отмечено владельцев: '+r.marked; loadDays();
}

/* ---------- вкладки убойников ---------- */
const isBrig=o=>o.owner_type==='spk'||(o.owner_type!=='private'&&/бригад/i.test(o.label||''));
const subOk=o=>SUB==='all'||(SUB==='spk'?isBrig(o):!isBrig(o));
const SUBS=[['all','Все'],['private','Частники'],['spk','Бригады СПК']];
async function loadPoint(){
 ACTS=await (await fetch('/admin/api/acts?point='+POINT)).json();
 renderPoint();
}
function renderPoint(){
 const hasSub=POINT==='tazovsky';
 if(!hasSub)SUB='all';
 const sub=hasSub?`<div class="subtabs" style="margin-bottom:14px">${SUBS.map(([k,t])=>`<button class="${k===SUB?'on':''}" onclick="setSub('${k}')">${t}</button>`).join('')}</div>`:'';
 const what=SUB==='spk'?' (бригады СПК)':SUB==='private'?' (частники)':'';
 const upload=`<div class="card"><b>Загрузить акт${what}</b><br><small>Убойник — ${POINTS[POINT]}. Дату указывай, только если она не определилась по файлу.</small>
  <div class="row"><label>Файл xlsx<input type="file" id="upFile" accept=".xlsx"></label>
  <label>Дата акта (необязательно)<input type="date" id="upDate"></label>
  <button class="primary" onclick="uploadAct()">Загрузить акт</button></div><div id="upMsg">${UPMSG}</div></div>`;
 const blocks=ACTS.map(a=>{
  const ow=a.owners.filter(subOk); if(!ow.length)return '';
  const rows=ow.map(o=>{const k=encodeURIComponent(JSON.stringify([a.point,a.date,o.owner]));
   return `<tr><td>${esc(o.label)}</td>${hasSub?`<td>${isBrig(o)?'бригада СПК':'частник'}</td>`:''}
    <td><input type="checkbox" ${o.slaughtered?'checked':''} onchange="setMark('${k}','slaughtered',this.checked)"></td>
    <td><input type="checkbox" ${o.frozen?'checked':''} onchange="setMark('${k}','frozen',this.checked)"></td></tr>`}).join('');
  return `<div class="card"><div class="acthead"><b>${fmt(a.date)}</b><small>${esc(a.filename||'')} · загружен ${esc(a.uploaded_at||'')}</small>
   <button class="danger" style="margin-left:auto" data-id="${a.id}" data-label="${esc(a.label)}" onclick="delAct(this)">Удалить акт</button></div>
   <table><thead><tr><th>Владелец</th>${hasSub?'<th>Тип</th>':''}<th>Забиты</th><th>Заморожены</th></tr></thead><tbody>${rows}</tbody></table></div>`}).join('');
 document.getElementById('tab-point').innerHTML=sub+upload+(blocks||'<div class="card"><small>Актов в этой вкладке пока нет.</small></div>');
}
function setSub(k){SUB=k;UPMSG='';renderPoint()}
async function setMark(k,field,val){
 const [point,day,owner]=JSON.parse(decodeURIComponent(k));
 await fetch('/admin/api/mark',{method:'POST',headers:J,body:JSON.stringify({point,day,owner,[field]:val})});
 loadPoint();
}
async function delAct(b){
 if(!confirm('Удалить акт «'+b.dataset.label+'» целиком, со всеми владельцами? Отметки «забиты» и «заморожены» сохранятся и вернутся, если загрузить акт снова.'))return;
 await fetch('/admin/api/acts/'+b.dataset.id+'/delete',{method:'POST'});
 UPMSG='<span class="ok">Акт удалён</span>';loadPoint();
}
async function uploadAct(){
 const f=document.getElementById('upFile').files[0],m=document.getElementById('upMsg');
 if(!f){m.innerHTML='<span class="err">Выбери файл xlsx</span>';return}
 const fd=new FormData();fd.append('file',f);fd.append('act_date',document.getElementById('upDate').value);
 fd.append('point',POINT);fd.append('owner_type',SUB==='all'?'':SUB);
 m.innerHTML='<small>Загружаю…</small>';
 try{
  const r=await (await fetch('/admin/api/upload-act',{method:'POST',body:fd})).json();
  if(r.error){m.innerHTML='<span class="err">'+esc(r.error)+'</span>';return}
  const notes=(r.notes||[]).slice(0,3).map(n=>'<div class="warn">'+esc(n)+'</div>').join('');
  UPMSG='<div class="ok">✔ Загружен: '+esc(r.label)+' (вариантов данных: '+r.owners+')</div>'+(r.warning?'<div class="warn">'+esc(r.warning)+'</div>':'')+notes;
  loadPoint();
 }catch(e){m.innerHTML='<span class="err">Сервис недоступен</span>'}
}

/* ---------- редактор правил ---------- */
const KIND_NAMES={carcass:'Туши и полутуши',head:'Головы',tongue:'Язык',kaltyk:'Калтык',heart:'Сердце',valve:'Сердечный клапан',trim:'Мясная обрезь',liver:'Печень',kidney:'Почки',hide:'Шкуры',kamus:'Камус',hoof:'Копыта',nonfood_sub:'Субпродукты непищевые',waste:'Боенские отходы'};
const PURPOSES={food:'прямо в пищу людям',feed:'прямо в корм животным',people:'для переработки в пищу людям',deactivate:'для переработки с обеззараживанием в пищу людям',animals:'для переработки в корм животным',technical:'для технических целей',util:'на утилизацию'};
const CARCASS_ROWS={free_fresh:'Туши, свободная реализация, свежие',free_frozen:'Туши, свободная реализация, замороженные',finnoz:'Туши, финноз',provarka:'Туши, проварка',util:'Туши, утиль'};
const PACK_FRESH={none:'упаковки нет',ne_act:'неупакованный, количество по акту'};
const PACK_FROZEN={ne_act:'неупакованный, количество по акту',sack_act:'мешок, количество по акту',vp_kg:'вакуум, один пакет на каждый кг',sack_weight:'мешки по весу (кг на мешок задаются ниже)',ne:'неупакованный, количество не проверяется'};
const KIND_LEGEND=Object.entries(KIND_NAMES).map(([k,v])=>k+' — '+v).join('; ');
const getp=(o,p)=>p.split('.').reduce((a,k)=>a==null?a:a[k],o);
function setp(o,p,v){const ks=p.split('.');let a=o;ks.slice(0,-1).forEach(k=>{if(typeof a[k]!=='object'||a[k]===null)a[k]={};a=a[k]});a[ks[ks.length-1]]=v}
const tag=(on,t)=>on?'<span class="tag on">применяется</span>':`<span class="tag off">${t||'пока не подключено'}</span>`;
function num(label,path,step){return `<label>${label}<input type="number" step="${step||'any'}" data-path="${path}" data-type="number" data-label="${esc(label)}" value="${esc(getp(R,path))}"></label>`}
function lst(label,path,hint){return `<label style="width:100%">${label}${hint?' <small>'+hint+'</small>':''}<textarea rows="3" data-path="${path}" data-type="list">${esc((getp(R,path)||[]).join('\n'))}</textarea></label>`}
function txt(label,path,w){return `<label style="min-width:${w||300}px">${label}<input data-path="${path}" data-type="text" value="${esc(getp(R,path))}"></label>`}
function sel(label,path,opts){const cur=getp(R,path);return `<tr><td>${label}</td><td><select data-path="${path}" data-type="text">${Object.entries(opts).map(([k,v])=>`<option value="${k}" ${k===cur?'selected':''}>${v}</option>`).join('')}</select></td></tr>`}
function wRow(r){return '<tr>'+[0,1,2,3].map(i=>`<td><input type="number" value="${esc(r[i])}"></td>`).join('')+`<td style="width:40px"><button type="button" class="sec" onclick="this.closest('tr').remove()">✕</button></td></tr>`}
function wTable(sex,title){const rows=getp(R,'weights.'+sex)||[];
 return `<h4>${title}</h4><table class="dt" data-w="${sex}"><thead><tr><th>Возраст от, мес.</th><th>до, мес.</th><th>Вес от, кг</th><th>до, кг</th><th></th></tr></thead><tbody>${rows.map(wRow).join('')}</tbody></table><button type="button" class="sec" onclick="addW('${sex}')">+ добавить строку</button>`}
function addW(s){document.querySelector(`[data-w="${s}"] tbody`).insertAdjacentHTML('beforeend',wRow(['','','','']))}
function sec(id,title,tg,body){return `<div class="card" id="sec-${id}"><h3>${title} ${tg}</h3>${body}
 <p><button class="primary" onclick="saveSection('${id}')">Сохранить и применить</button><span class="msg" id="msg-${id}"></span></p></div>`}
function renderForm(){
 const kinds=Object.keys(KIND_NAMES);
 const kindsRows=kinds.filter(k=>k!=='carcass').map(k=>sel(KIND_NAMES[k],'purpose_by_kind.'+k,PURPOSES)).join('');
 const carcRows=Object.entries(CARCASS_ROWS).map(([k,v])=>sel(v,'purpose_carcass.'+k,PURPOSES)).join('');
 const hintRows=Object.entries(PURPOSES).map(([k,v])=>`<tr><td>${v}</td><td><input data-path="purpose_hint.${k}" data-type="text" value="${esc(getp(R,'purpose_hint.'+k))}"></td></tr>`).join('');
 const noticeRows=[['free','Свободная реализация'],['finnoz','Финноз'],['provarka','Проварка'],['util','Утиль']].map(([k,v])=>`<tr><td>${v}</td><td><input data-path="notice.${k}" data-type="text" value="${esc(getp(R,'notice.'+k))}"></td></tr>`).join('');
 const packFresh=kinds.map(k=>sel(KIND_NAMES[k],'packaging.fresh.'+k,PACK_FRESH)).join('');
 const packFrozen=kinds.map(k=>sel(KIND_NAMES[k],'packaging.frozen.'+k,PACK_FROZEN)).join('');
 document.getElementById('rulesForm').innerHTML=
 sec('tol','Допуски и выморозка',tag(true),
  `<div class="row">${num('Допуск по весу при сверке с актом, кг','tolerance_kg')}${num('Выморозка: минимум, %','freeze_percent.min')}${num('Выморозка: максимум, %','freeze_percent.max')}${num('Заморозка на сколько дней позже акта','freeze_delay_days','1')}</div>
   <div class="row">${lst('Виды продукции без проверки выморозки','freeze_exempt','коды видов, по одному на строку')}</div><small>Коды видов: ${esc(KIND_LEGEND)}</small>`)+
 sec('shelf','Сроки годности',tag(true),
  `<div class="row">${num('Свежее: срок годности, дней','shelf_life.fresh_days','1')}${num('Замороженные туши и полутуши, месяцев','shelf_life.frozen_carcass_months','1')}${num('Остальное замороженное, месяцев','shelf_life.frozen_other_months','1')}</div>
   <div class="row">${lst('Виды без срока годности и без проверки «скоропортящейся»','no_shelf_life_kinds','например: waste (боенские отходы)')}</div>`)+
 sec('purp','Предназначения',tag(true),
  `<small>Какое предназначение должно стоять у каждого вида продукции. Что именно проверяется в тексте Меркурия, определяется программой по выбранному значению.</small>
   <h4>Туши</h4><table class="dt"><tbody>${carcRows}</tbody></table>
   <h4>Остальная продукция</h4><table class="dt"><tbody>${kindsRows}</tbody></table>
   <div class="row">${lst('Слова, при которых непищевые субпродукты идут на утилизацию (финнозные)','finnoz_util_words','корни слов, по одному на строку')}</div>
   <h4>Подсказки для кнопки «Заполнить по акту»</h4><table class="dt"><tbody>${hintRows}</tbody></table>`)+
 sec('pack','Упаковка',tag(true),
  `<small>Какая упаковка должна быть у каждой продукции. Отдельно для свежей и для замороженной.</small>
   <h4>Свежая продукция</h4><table class="dt"><tbody>${packFresh}</tbody></table>
   <h4>Замороженная продукция</h4><table class="dt"><tbody>${packFrozen}</tbody></table>
   <h4>Мешки по весу</h4><div class="row"><label>Кг веса на один мешок<input type="number" step="any" data-path="sack_kg.per" data-type="number" data-label="Кг на один мешок" value="${esc(getp(R,'sack_kg.per')||20)}"></label><label>Штук камуса на один мешок<input type="number" step="any" data-path="sack_kg.kamus_per" data-type="number" data-label="Штук камуса на мешок" value="${esc(getp(R,'sack_kg.kamus_per')||50)}"></label></div>
   <small>Количество мешков = вес ÷ это число, с округлением вверх: при 20 кг вес 201 кг даёт 11 мешков.</small>`)+
 sec('labels','Этикетки и клейма',tag(true),
  `<div class="row">${txt('Этикетка: частники, Антипаюта, Гыда','labels.private',360)}${txt('Этикетка: бригады СПК (Тазовский)','labels.spk',360)}</div>
   <div class="row">${txt('Код клейма Антипаюта','stamp_codes.antipauta',200)}${txt('Код клейма Тазовский','stamp_codes.tazovsky',200)}${txt('Код клейма Гыда (пока не задан)','stamp_codes.gyda',200)}</div>`)+
 sec('notice','Примечание для туш',tag(true),`<table class="dt"><tbody>${noticeRows}</tbody></table>`)+
 sec('weights','Веса оленей по бирке',tag(false,'заработает с загрузкой описей'),
  `<small>Диапазоны веса для расчёта по описи. Границы входят в диапазон, веса целые.</small>${wTable('male','Самцы')}${wTable('female','Самки')}`);
}
async function loadRules(){
 R=await (await fetch('/admin/api/rules')).json();
 renderForm();
 document.getElementById('rulesBox').value=JSON.stringify(R,null,2);
}
function collect(scope){
 const out=JSON.parse(JSON.stringify(R)),errs=[];
 scope.querySelectorAll('[data-path]').forEach(el=>{
  const t=el.dataset.type,p=el.dataset.path;let v;
  if(t==='number'){v=parseFloat(String(el.value).replace(',','.'));if(!isFinite(v)){errs.push('Некорректное число: '+el.dataset.label);return}}
  else if(t==='bool')v=el.checked;
  else if(t==='list')v=el.value.split('\n').map(s=>s.trim()).filter(Boolean);
  else v=el.value.trim();
  setp(out,p,v)});
 scope.querySelectorAll('[data-w]').forEach(tb=>{const rows=[];
  tb.querySelectorAll('tbody tr').forEach(tr=>{const n=[...tr.querySelectorAll('input')].map(i=>parseInt(i.value,10));
   if(n.some(x=>!isFinite(x))){errs.push('Пустое поле в таблице весов');return}
   if(n[0]>n[1]||n[2]>n[3])errs.push('Таблица весов: «от» больше «до» в строке '+n.join(', '));
   rows.push(n)});
  setp(out,'weights.'+tb.dataset.w,rows)});
 if(out.freeze_percent&&out.freeze_percent.min>=out.freeze_percent.max)errs.push('Выморозка: минимум должен быть меньше максимума');
 if(out.sack_kg&&!(out.sack_kg.per>0))errs.push('Мешок: вес на один мешок должен быть больше нуля');
 ['tolerance_kg','freeze_delay_days'].forEach(k=>{if(typeof out[k]==='number'&&out[k]<0)errs.push('Значение не может быть отрицательным')});
 ['fresh_days','frozen_carcass_months','frozen_other_months'].forEach(k=>{const v=getp(out,'shelf_life.'+k);if(typeof v==='number'&&v<=0)errs.push('Срок годности должен быть больше нуля')});
 return {out,errs};
}
function say(t,ok,id){const m=document.getElementById(id?'msg-'+id:'rulesMsg');if(!m)return;m.className='msg '+(ok?'ok':'err');m.textContent=t}
async function post(data){
 const r=await fetch('/admin/api/rules',{method:'POST',headers:J,body:JSON.stringify(data)});
 return r.ok;
}
async function saveSection(id){
 const {out,errs}=collect(document.getElementById('sec-'+id));
 if(errs.length){say(errs[0],false,id);return}
 if(await post(out)){say('Сохранено. Перезапускаю сервис…',true,id);svc('restart')}else say('Ошибка сохранения',false,id);
}
async function saveJson(){
 let data;try{data=JSON.parse(document.getElementById('rulesBox').value)}catch(e){say('Ошибка JSON: '+e.message,false);return}
 if(await post(data)){say('Сохранено. Перезапускаю сервис…',true);svc('restart')}else say('Ошибка сохранения',false);
}
async function restoreRules(){
 if(!confirm('Вернуть предыдущую сохранённую версию правил и перезапустить сервис?'))return;
 const r=await fetch('/admin/api/rules/restore',{method:'POST'});
 if(r.ok){say('Предыдущая версия возвращена. Перезапускаю сервис…',true);svc('restart')}else say('Предыдущей версии нет',false);
}
async function svc(a){
 if(a==='stop'&&!confirm('Остановить сервис? Запустить снова можно ярлыком.'))return;
 await fetch('/admin/api/'+a,{method:'POST',headers:{'X-Helper':'1'}}).catch(()=>{});
 if(a==='stop'){document.body.innerHTML='<p style="padding:24px">Сервис остановлен. Запусти его ярлыком.</p>';return}
 for(let i=0;i<30;i++){await new Promise(r=>setTimeout(r,500));try{await fetch('/api/ping');location.reload();return}catch(e){}}
}
loadDays();
</script></body></html>"""

from .editor_api import router as _editor_router, extend_page
router.include_router(_editor_router)
PAGE = extend_page(PAGE)

from .act_fix import router as _fix_router, extend_page as _fix_page
router.include_router(_fix_router)
PAGE = _fix_page(PAGE)

from .vedomosti import router as _ved_router, extend_page as _ved_page
router.include_router(_ved_router)
PAGE = _ved_page(PAGE)

