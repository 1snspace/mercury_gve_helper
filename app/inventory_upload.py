"""Загрузка описей на вкладках убойников главной (режим ГВЭ): обработчик, список и скрипт карточки «Загрузить опись».

Скрипт INVENTORY_PATCH добавляется на страницу /admin в gve.gve_admin(); сама страница admin.py не меняется.
"""
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse

from . import inventory_store
from .inventories_page import fdate

router = APIRouter()


def handle_upload(point, filename, content):
    """Сохраняет опись из загруженного файла. -> {ok, id, label, owners, animals, replaced} или {error}."""
    try:
        date, _ = inventory_store.parse_bytes(content, filename or "")
        replaced = any(i["point"] == point and i["date"] == date for i in inventory_store.list_inventories())
        inv_id = inventory_store.save_inventory(point, content, filename or "opis.xlsx")
    except Exception as ex:
        return {"error": f"Ошибка чтения файла: {ex}"}
    inv = inventory_store.get_inventory(inv_id)
    return {"ok": True, "id": inv_id, "label": f"{inv['point_name']} {fdate(inv['date'])}", "owners": inv["owners"],
            "animals": inv["animals"], "replaced": replaced}


@router.post("/inventories/api/upload")
async def api_upload(file: UploadFile = File(...), point: str = Form("")):
    return JSONResponse(handle_upload(point, file.filename, await file.read()))


@router.get("/inventories/api/list")
def api_list(point: str = ""):
    return JSONResponse([{"id": i["id"], "date": i["date"], "filename": i["filename"], "owners": i["owners"], "animals": i["animals"]}
                         for i in inventory_store.list_inventories() if not point or i["point"] == point])


# Скрипт для главной (/admin) в режиме ГВЭ: под карточкой «Загрузить акт» на вкладке убойника добавляет карточку «Загрузить опись».
INVENTORY_PATCH = r"""<script>/* inventory-upload */
(function(){
 let INVMSG='';
 const fd2=d=>d.split('-').reverse().join('.');
 async function addInvCard(){
  const host=document.getElementById('tab-point');if(!host||typeof POINT==='undefined'||!POINT)return;
  let list=[];try{list=await (await fetch('/inventories/api/list?point='+POINT)).json()}catch(e){}
  const old=document.getElementById('invCard');if(old)old.remove();
  const rows=list.map(i=>'<div><a href="/inventories?inv='+i.id+'">'+fd2(i.date)+'</a> <small>'+esc(i.filename||'')+' · '+i.owners+' влад., '+i.animals+' гол.</small></div>').join('')||'<small>Описей в этой вкладке пока нет.</small>';
  const card='<div class="card" id="invCard"><b>Загрузить опись</b><br><small>Убойник — '+POINTS[POINT]+'. Дата определяется по файлу.</small>'
   +'<div class="row"><label>Файл xlsx<input type="file" id="invFile" accept=".xlsx"></label><button class="primary" onclick="uploadInv()">Загрузить опись</button></div>'
   +'<div id="invMsg">'+INVMSG+'</div><h4>Загруженные описи</h4>'+rows+'</div>';
  const anchor=document.getElementById('upMsg');const box=anchor?anchor.closest('.card'):null;
  if(box)box.insertAdjacentHTML('afterend',card);else host.insertAdjacentHTML('afterbegin',card);
 }
 window.uploadInv=async function(){
  const f=document.getElementById('invFile').files[0],m=document.getElementById('invMsg');
  if(!f){m.innerHTML='<span class="err">Выбери файл xlsx</span>';return}
  const fd=new FormData();fd.append('file',f);fd.append('point',POINT);m.innerHTML='<small>Загружаю…</small>';
  try{
   const r=await (await fetch('/inventories/api/upload',{method:'POST',body:fd})).json();
   if(r.error){m.innerHTML='<span class="err">'+esc(r.error)+'</span>';return}
   INVMSG='<div class="ok">✔ '+(r.replaced?'Заменена опись: ':'Загружена опись: ')+esc(r.label)+' (владельцев: '+r.owners+', животных: '+r.animals+')</div>';
   addInvCard();
  }catch(e){m.innerHTML='<span class="err">Сервис недоступен</span>'}
 };
 const base=renderPoint;
 renderPoint=function(){base.apply(this,arguments);addInvCard()};
})();
</script>"""
