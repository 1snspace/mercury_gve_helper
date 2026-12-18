"""Маршруты и интерфейс вкладки «Редактор актов» (подключается из admin.py)."""
import os
import shutil
import tempfile
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from . import act_editor as ae
from . import act_store
from . import act_view

router = APIRouter()


def _pack(draft_id, act):
    s = ae.settings()
    return {"id": draft_id,
            "act": {"point": act["point"], "point_name": act_store.POINT_NAMES.get(act["point"], act["point"]),
                    "date": act["date"], "number": act.get("number", ""), "filename": act.get("filename", ""),
                    "owners": [{"name": o["name"], "label": o["label"], "owner_type": o.get("owner_type", "")}
                               for o in act["owners"]],
                    "status": act["status"], "notes": act.get("notes", []), "can_undo": bool(act.get("snapshot"))},
            "sheets": act_view.sheet_views(act),
            "issues": ae.validate(act), "mode": s["mode"]}


def _load(draft_id):
    act = ae.load_draft(draft_id)
    if act is None:
        raise KeyError(draft_id)
    if ae.apply_totals(act):
        ae.save_draft(draft_id, act)
    return act


@router.get("/admin/api/editor/drafts")
def api_drafts():
    return JSONResponse(ae.list_drafts())


@router.post("/admin/api/editor/upload")
async def api_upload(file: UploadFile = File(...), act_date: str = Form(""), point: str = Form("")):
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "act.xlsx")
    try:
        with open(path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        draft_id = ae.create_draft(path, file.filename or "", act_date or None, point or None)
    except Exception as ex:
        return JSONResponse({"error": f"Не удалось разобрать файл: {ex}"})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return JSONResponse({"ok": True, "id": draft_id})


@router.get("/admin/api/editor/drafts/{draft_id}")
def api_draft(draft_id: int):
    try:
        return JSONResponse(_pack(draft_id, _load(draft_id)))
    except KeyError:
        return JSONResponse({"error": "Черновик не найден"}, status_code=404)


@router.post("/admin/api/editor/drafts/{draft_id}/cell")
async def api_cell(draft_id: int, request: Request):
    b = await request.json()
    act = _load(draft_id)
    if b.get("field") not in ae.FIELDS:
        return JSONResponse({"error": "Неверная ячейка"}, status_code=400)
    if b.get("owner") == "T":
        if ae.variant_of(act["point"]) != "antipauta":
            return JSONResponse({"error": "Общий замороженный вес есть только у Антипаюты"}, status_code=400)
        ae.set_total_f(act, b["row"], b.get("value"))
    else:
        if not (0 <= int(b["owner"]) < len(act["owners"])):
            return JSONResponse({"error": "Неверная ячейка"}, status_code=400)
        ae.set_cell(act, int(b["owner"]), b["row"], b["field"], b.get("value"))
        ae.apply_totals(act)
    ae.save_draft(draft_id, act)
    return JSONResponse(_pack(draft_id, act))


@router.post("/admin/api/editor/drafts/{draft_id}/owner")
async def api_owner(draft_id: int, request: Request):
    b = await request.json()
    act = _load(draft_id)
    o = act["owners"][int(b["owner"])]
    if b.get("name"):
        o["name"] = str(b["name"]).strip()
        o["label"] = ae._short_name(o["name"])
    if b.get("owner_type") in ("", "spk", "private"):
        o["owner_type"] = b["owner_type"]
    ae.save_draft(draft_id, act)
    return JSONResponse(_pack(draft_id, act))


@router.post("/admin/api/editor/drafts/{draft_id}/suggest")
def api_suggest(draft_id: int):
    act = _load(draft_id)
    res = ae.suggest(act)
    ae.save_draft(draft_id, act)
    out = _pack(draft_id, act)
    out["suggest"] = {"count": len(res["changes"]), "notes": res["notes"]}
    return JSONResponse(out)


@router.post("/admin/api/editor/drafts/{draft_id}/undo")
def api_undo(draft_id: int):
    act = _load(draft_id)
    ae.undo_suggest(act)
    ae.save_draft(draft_id, act)
    return JSONResponse(_pack(draft_id, act))


@router.post("/admin/api/editor/drafts/{draft_id}/finish")
def api_finish(draft_id: int):
    try:
        act_id = ae.finish_draft(draft_id)
    except Exception as ex:
        return JSONResponse({"error": str(ex)}, status_code=400)
    return JSONResponse({"ok": True, "act_id": act_id})


@router.post("/admin/api/editor/drafts/{draft_id}/delete")
def api_delete(draft_id: int):
    ae.delete_draft(draft_id)
    return JSONResponse({"ok": True})


@router.get("/admin/api/editor/drafts/{draft_id}/download")
def api_download(draft_id: int, mark: int = 1):
    act = _load(draft_id)
    data = ae.render(act, mark=bool(mark))
    base = os.path.splitext(act.get("filename") or "акт")[0]
    d = act["date"].split("-")
    name = f"{base} — по шаблону {d[2]}.{d[1]}.{d[0]}.xlsx"
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(name)})


# ------------------------------------------------------------------ интерфейс
NAV_BTN = '<button data-tab="editor">Редактор актов</button>'
SECTION = r"""<section id="tab-editor" class="hidden">
 <div class="card"><b>Редактор актов</b><br><small>Загрузите акт в любом виде: он будет приведён к единому шаблону. Значения не подставляются сами:
 сначала только оформление, расчёт включается кнопкой «Предложить исправления». Любой акт можно отправить в базу, даже с красными предупреждениями.</small>
 <div class="row"><label>Убойник<select id="edPoint"><option value="">определить по файлу</option><option value="antipauta">Антипаюта</option><option value="tazovsky">Тазовский</option><option value="gyda">Гыда</option></select></label>
 <label>Файл xlsx<input type="file" id="edFile" accept=".xlsx"></label>
 <label>Дата акта (необязательно)<input type="date" id="edDate"></label>
 <button class="primary" onclick="edUpload()">Загрузить в редактор</button></div><div id="edMsg"></div></div>
 <div class="card" id="edList"></div>
 <div id="edWork"></div>
</section>
<style>
 .xlw{overflow:auto;max-height:78vh;background:#fff;border:1px solid #d4d4d8;border-radius:8px;padding:6px}
 table.xl{border-collapse:collapse;table-layout:fixed}
 table.xl td{padding:0 3px;overflow:hidden;white-space:nowrap;text-overflow:clip}
 .xi{width:100%;height:100%;box-sizing:border-box;border:none;background:transparent;font:inherit;text-align:right;padding:0 2px;outline:none;margin:0;color:inherit}
 .xi:focus{outline:2px solid #4338ca;outline-offset:-2px;background:#eef2ff}
 .xi.e{background:#fecaca}.xi.w{background:#fde68a}.xi.calc{background:#fff2cc;box-shadow:inset 0 0 0 1px #eab308}.xi.manual{background:#fce4d6;box-shadow:inset 0 0 0 1px #f97316}
 .xi.nm{text-align:center;font-weight:700}
 .eder{color:#b91c1c}.edwa{color:#a16207}
 .edleg span{display:inline-block;padding:1px 8px;margin-right:6px;border-radius:4px;font-size:12px}
</style>
"""
SCRIPT = r"""<script>
let ED={id:null,d:null,sheet:0,fk:null,zoom:0.8};
const edPost=(u,b)=>fetch(u,{method:'POST',headers:J,body:JSON.stringify(b||{})}).then(r=>r.json());
document.addEventListener('focusin',e=>{const k=e.target&&e.target.dataset&&e.target.dataset.k;if(k)ED.fk=k});
document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>{
 const sec=document.getElementById('tab-editor');
 if(b.dataset.tab==='editor'){edLoadList()}else sec.classList.add('hidden');
}));
async function edLoadList(){
 const r=await (await fetch('/admin/api/editor/drafts')).json();
 document.getElementById('edList').innerHTML=r.length?`<b>Черновики</b><table><thead><tr><th>Убойник</th><th>Дата</th><th>Файл</th><th>Владельцев</th><th>Красных</th><th>Жёлтых</th><th></th></tr></thead><tbody>${r.map(x=>
  `<tr><td>${esc(x.point_name)}</td><td>${fmt(x.date)}</td><td>${esc(x.filename||'')}</td><td>${x.owners}</td><td class="eder">${x.errors}</td><td class="edwa">${x.warnings}</td>
  <td><button class="sec" onclick="edOpen(${x.id})">Открыть</button> <button class="danger" onclick="edDelete(${x.id})">Удалить</button></td></tr>`).join('')}</tbody></table>`:'<small>Черновиков нет.</small>';
}
async function edUpload(){
 const f=document.getElementById('edFile').files[0],m=document.getElementById('edMsg');
 if(!f){m.innerHTML='<span class="err">Выбери файл xlsx</span>';return}
 const fd=new FormData();fd.append('file',f);fd.append('point',document.getElementById('edPoint').value);fd.append('act_date',document.getElementById('edDate').value);
 m.innerHTML='<small>Разбираю файл…</small>';
 try{const r=await (await fetch('/admin/api/editor/upload',{method:'POST',body:fd})).json();
  if(r.error){m.innerHTML='<span class="err">'+esc(r.error)+'</span>';return}
  m.innerHTML='<span class="ok">Акт загружен в редактор</span>';await edLoadList();edOpen(r.id)}
 catch(e){m.innerHTML='<span class="err">Сервис недоступен</span>'}
}
async function edDelete(id){if(!confirm('Удалить черновик?'))return;await edPost('/admin/api/editor/drafts/'+id+'/delete');if(ED.id===id){ED.id=null;document.getElementById('edWork').innerHTML=''}edLoadList()}
async function edOpen(id){ED.id=id;ED.sheet=0;ED.fk=null;ED.d=await (await fetch('/admin/api/editor/drafts/'+id)).json();edRender()}
function edTable(sh,iss,st){
 const total=sh.cols.reduce((a,b)=>a+b,0);
 const rows=sh.rows.map(r=>`<tr style="height:${r.h}px">${r.cells.map((c,ci)=>{
  let inner=esc(c.t);
  if(c.k){
   const key=c.k[0]+'|'+c.k[1]+'|'+c.k[2],l=(iss[key]||[]).map(x=>x.level),s=st[key];
   const cls=(l.includes('error')?'e ':l.includes('warn')?'w ':'')+(s||''),tip=esc((iss[key]||[]).map(x=>x.message).join('\n'));
   inner=`<input class="xi ${cls}" title="${tip}" data-k="${esc(key)}" data-c="${ci}" value="${c.v==null?'':c.v}">`;
  }else if(c.name!=null){
   inner=`<input class="xi nm" data-n="${c.name}" value="${esc(c.t)}">`;
  }
  return `<td colspan="${c.cs}" rowspan="${c.rs}" style="${c.css}">${inner}</td>`}).join('')}</tr>`).join('');
 return `<table class="xl" style="width:${total}px" onchange="edChange(event)" onkeydown="edKey(event)"><colgroup>${sh.cols.map(w=>`<col style="width:${w}px">`).join('')}</colgroup><tbody>${rows}</tbody></table>`;
}
function edRender(msg){
 const d=ED.d,a=d.act,iss={},cnt={error:0,warn:0};
 d.issues.forEach(i=>{cnt[i.level]=(cnt[i.level]||0)+1;if(i.row){const k=i.owner+'|'+i.row+'|'+i.field;(iss[k]=iss[k]||[]).push(i)}});
 if(ED.sheet>=d.sheets.length)ED.sheet=0;
 const tabs=d.sheets.length>1?d.sheets.map((s,i)=>`<button class="${i===ED.sheet?'primary':'sec'}" onclick="ED.sheet=${i};edRender()">${esc(s.name)}</button>`).join(' '):'';
 const types=a.point==='tazovsky'?'<div class="row">'+a.owners.map((o,i)=>`<label>${esc(o.label)}<select onchange="edOwner(${i},null,this.value)"><option value="private" ${o.owner_type==='private'?'selected':''}>частник</option><option value="spk" ${o.owner_type==='spk'?'selected':''}>бригада СПК</option></select></label>`).join('')+'</div>':'';
 const list=d.issues.slice(0,60).map(i=>`<div class="${i.level==='error'?'eder':'edwa'}">${i.level==='error'?'●':'○'} ${esc(i.message)}</div>`).join('');
 const notes=(a.notes||[]).map(n=>'<div class="warn">'+esc(n)+'</div>').join('');
 document.getElementById('edWork').innerHTML=`<div class="card"><div class="acthead"><b>${esc(a.point_name)} · ${fmt(a.date)}</b><small>${esc(a.filename||'')}</small></div>
  <div class="row"><button class="sec" onclick="edSuggest()">Предложить исправления</button>
  <button class="sec" ${a.can_undo?'':'disabled'} onclick="edUndo()">Отменить предложения</button>
  <label style="flex-direction:row;align-items:center;gap:6px"><input type="checkbox" id="edMark" checked> выделять расчётные ячейки при выгрузке</label>
  <button class="sec" onclick="edDownload()">Скачать по шаблону</button>
  <button class="primary" onclick="edFinish()">Закончить оценку и отправить в базу</button></div>
  <div id="edNote">${msg||''}</div>${notes}
  <div><span class="eder">Красных: ${cnt.error||0}</span> · <span class="edwa">жёлтых: ${cnt.warn||0}</span> · <small>Расчёт: ${d.mode==='offset'?'нормы на штуку':'процент выморозки'}; настраивается во вкладке «Правила»</small></div>
  <details ${d.issues.length&&d.issues.length<=15?'open':''}><summary>Список замечаний (${d.issues.length})</summary>${list||'<small>Замечаний нет</small>'}</details>${types}
  <div class="row" style="align-items:center">${tabs}<label style="flex-direction:row;align-items:center;gap:6px">Масштаб <select onchange="ED.zoom=+this.value;edRender()">${[0.5,0.6,0.7,0.8,0.9,1].map(z=>`<option value="${z}" ${z===ED.zoom?'selected':''}>${Math.round(z*100)}%</option>`).join('')}</select></label>
  <span class="edleg"><span style="background:#fecaca">ошибка</span><span style="background:#fde68a">замечание</span><span style="background:#fff2cc">расчёт</span><span style="background:#fce4d6">вручную</span></span></div></div>
  <div class="xlw"><div style="zoom:${ED.zoom}">${edTable(d.sheets[ED.sheet],iss,a.status)}</div></div>`;
 if(ED.fk){const el=[...document.querySelectorAll('#edWork input.xi')].find(x=>x.dataset.k===ED.fk);if(el)el.focus()}
}
async function edChange(ev){
 const el=ev.target;
 if(el.dataset.k){
  const p=el.dataset.k.split('|');
    ED.d=await edPost('/admin/api/editor/drafts/'+ED.id+'/cell',{owner:(p[0]==='T'?'T':+p[0]),row:p[1],field:p[2],value:el.value.trim()===''?null:el.value});
  edRender();
 }else if(el.dataset.n!=null){
  ED.d=await edPost('/admin/api/editor/drafts/'+ED.id+'/owner',{owner:+el.dataset.n,name:el.value,owner_type:null});edRender();
 }
}
function edKey(ev){
 const el=ev.target;if(!el.dataset||!el.dataset.k)return;
 const dn=ev.key==='Enter'||ev.key==='ArrowDown',up=ev.key==='ArrowUp';
 if(!dn&&!up)return;
 ev.preventDefault();
 const col=[...el.closest('table').querySelectorAll('input.xi')].filter(x=>x.dataset.c===el.dataset.c&&x.dataset.k);
 const nx=col[col.indexOf(el)+(dn?1:-1)];
 if(nx){nx.focus();nx.select()}
}
async function edOwner(i,name,type){ED.d=await edPost('/admin/api/editor/drafts/'+ED.id+'/owner',{owner:i,name:name,owner_type:type});edRender()}
async function edSuggest(){
 const r=await edPost('/admin/api/editor/drafts/'+ED.id+'/suggest');ED.d=r;
 const n=(r.suggest.notes||[]).map(x=>'<div class="warn">'+esc(x)+'</div>').join('');
 edRender('<div class="ok">Подставлено значений: '+r.suggest.count+'. Они выделены цветом. Перепроверьте перед отправкой.</div>'+n);
}
async function edUndo(){ED.d=await edPost('/admin/api/editor/drafts/'+ED.id+'/undo');edRender('<div class="ok">Предложения отменены</div>')}
function edDownload(){window.location='/admin/api/editor/drafts/'+ED.id+'/download?mark='+(document.getElementById('edMark').checked?1:0)}
async function edFinish(){
 const e=ED.d.issues.filter(i=>i.level==='error').length;
 if(!confirm(e?('В акте красных замечаний: '+e+'. Всё равно отправить в базу?'):'Отправить акт в базу?'))return;
 const r=await edPost('/admin/api/editor/drafts/'+ED.id+'/finish');
 if(r.error){document.getElementById('edNote').innerHTML='<span class="err">'+esc(r.error)+'</span>';return}
 ED.id=null;document.getElementById('edWork').innerHTML='<div class="card ok">Акт отправлен в базу. Он появился на вкладке своего убойника.</div>';edLoadList();
}
/* ---- правила расчёта недостающих весов ---- */
const ED_DEF={mode:'offset',camus_per_head:4,round_digits:1,k_default:2.5,offset:{head_p:6,head_f:5,skin_p:8,skin_f:7,hooves_minus:2,waste_minus:5},k:{},norms:{head:{adult:6,calf:6},skin:{adult:8,calf:8},hooves:{adult:'',calf:''},waste:{adult:'',calf:''}}};
function edEnsure(){
 const fill=(t,s)=>{for(const k in s){if(typeof s[k]==='object'&&s[k]!==null){if(typeof t[k]!=='object'||t[k]===null)t[k]={};fill(t[k],s[k])}else if(t[k]===undefined)t[k]=s[k]}};
 if(!R.act_editor)R.act_editor={};fill(R.act_editor,ED_DEF);
}
function edT(label,path,w){const v=getp(R,path);return `<label style="min-width:${w||120}px">${label}<input data-path="${path}" data-type="text" value="${esc(v==null?'':v)}"></label>`}
function edRulesCard(){
 edEnsure();
 const groups=[['meat','Мясо'],['sub','Субпродукты'],['head','Головы'],['skin','Шкуры'],['hooves','Копыта'],['waste','Биоотходы']],pts=[['antipauta','Антипаюта'],['tazovsky','Тазовский'],['gyda','Гыда']];
 const kRows=groups.map(([g,n])=>`<tr><td>${n}</td>${pts.map(([p])=>`<td><input data-path="act_editor.k.${p}.${g}" data-type="text" placeholder="${R.act_editor.k_default}" value="${esc(getp(R,'act_editor.k.'+p+'.'+g)||'')}"></td>`).join('')}</tr>`).join('');
 const nRows=[['head','Головы, кг парной'],['skin','Шкуры, кг парной'],['hooves','Копыта, кг парной'],['waste','Биоотходы, кг парной']].map(([g,n])=>`<tr><td>${n}</td><td><input data-path="act_editor.norms.${g}.adult" data-type="text" value="${esc(getp(R,'act_editor.norms.'+g+'.adult')||'')}"></td><td><input data-path="act_editor.norms.${g}.calf" data-type="text" value="${esc(getp(R,'act_editor.norms.'+g+'.calf')||'')}"></td></tr>`).join('');
 const mode=getp(R,'act_editor.mode');
 return sec('acted','Расчёт недостающих весов (редактор актов)',tag(true),
  `<small>Работает только по кнопке «Предложить исправления». Заполняются пустые, нулевые и отрицательные ячейки; положительные значения не трогаются. Мясо и субпродукты считаются всегда по проценту выморозки.</small>
  <div class="row"><label>Для голов, шкур, копыт и биоотходов<select data-path="act_editor.mode" data-type="text"><option value="offset" ${mode==='offset'?'selected':''}>нормы Антипаюты: вес на штуку</option><option value="percent" ${mode==='percent'?'selected':''}>процент выморозки от парного</option></select></label>
  ${edT('Камус на голову','act_editor.camus_per_head')}${edT('Знаков после запятой','act_editor.round_digits')}${edT('Процент выморозки по умолчанию','act_editor.k_default',200)}</div>
  <h4>Нормы Антипаюты (режим «вес на штуку»)</h4>
  <div class="row">${edT('Голова: парной, кг','act_editor.offset.head_p')}${edT('Голова: заморож., кг','act_editor.offset.head_f')}${edT('Шкура: парной, кг','act_editor.offset.skin_p')}${edT('Шкура: заморож., кг','act_editor.offset.skin_f')}${edT('Копыта: вычесть, кг','act_editor.offset.hooves_minus')}${edT('Биоотходы: вычесть, кг','act_editor.offset.waste_minus')}</div>
  <h4>Процент выморозки, % (пусто — значение по умолчанию)</h4>
  <table class="dt"><thead><tr><th></th>${pts.map(([p,n])=>'<th>'+n+'</th>').join('')}</tr></thead><tbody>${kRows}</tbody></table>
  <h4>Нормы на голову: взрослый и телёнок (пусто — не рассчитывать)</h4>
  <table class="dt"><thead><tr><th></th><th>взрослый</th><th>телёнок</th></tr></thead><tbody>${nRows}</tbody></table>`);
}
const _edRF=renderForm;
renderForm=function(){_edRF();document.getElementById('rulesForm').insertAdjacentHTML('beforeend',edRulesCard())};
</script>
"""


def extend_page(page):
    """Добавляет вкладку «Редактор актов» и раздел правил к странице администратора."""
    a1, a2 = '<button data-tab="rules">Правила</button>', '<section id="tab-rules" class="hidden">'
    if a1 not in page or a2 not in page or "</body>" not in page:
        return page
    page = page.replace(a1, NAV_BTN + a1, 1).replace(a2, SECTION + a2, 1)
    i = page.rindex("</body>")
    return page[:i] + SCRIPT + page[i:]
