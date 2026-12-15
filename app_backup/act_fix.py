"""Выморозка: один процент от парного веса. Головы, шкуры и камус не трогаем.

Читает rules.json сам, не полагаясь на другие модули:
    "freeze_percent": 2.5      процент выморозки от парного веса
    "freeze_tolerance": 1.0    допуск в п.п.

Подключается в admin.py:
    from .act_fix import router as _fix_router, extend_page as _fix_page
    router.include_router(_fix_router)
    PAGE = _fix_page(PAGE)
"""
import json
import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from . import act_editor as ae
from .editor_api import _pack

router = APIRouter()

DEFAULT_PERCENT = 2.5
DEFAULT_TOLERANCE = 1.0
NO_FREEZE = {"head", "hide", "skin", "kamus", "hooves", "waste"}


def _f(x, default=None):
    try:
        return float(str(x).replace(",", "."))
    except (TypeError, ValueError):
        return default


def _rules():
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, "rules.json"), os.path.join(os.getcwd(), "rules.json"),
                 os.path.join(here, "..", "rules.json"), os.path.join(here, "data", "rules.json")):
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as fh:
                    return json.load(fh)
            except (OSError, ValueError):
                continue
    return {}


def percent(act=None):
    """Единый процент выморозки от парного веса."""
    r = _rules()
    v = r.get("freeze_percent")
    if isinstance(v, dict):
        v = v.get("percent", v.get("max"))
    p = _f(v)
    if p is not None and 0 <= p < 100:
        return p
    try:
        p = _f(ae.get("freeze_percent"))
        if p is not None and 0 <= p < 100:
            return p
    except AttributeError:
        pass
    return DEFAULT_PERCENT


def tolerance():
    r = _rules()
    v = _f(r.get("freeze_tolerance"))
    if v is None:
        t = r.get("freeze")
        if isinstance(t, dict):
            v = _f(t.get("tolerance"))
    if v is not None and v >= 0:
        return v
    return DEFAULT_TOLERANCE


def target(w_d, p=None):
    p = percent() if p is None else p
    return round(w_d * (1 - p / 100), int(_f(ae.settings()["round_digits"], 1)))


def normalize_freeze(act):
    """Замороженный вес по единому проценту там, где он расходится с нормой.
    Головы, шкуры, камус, копыта и биоотходы остаются как есть."""
    dg = int(_f(ae.settings()["round_digits"], 1))
    p = percent()
    tol = tolerance()
    exempt = set(NO_FREEZE) | {str(x) for x in (_rules().get("freeze_exempt") or [])}
    point = act.get("point")
    changes = []
    if not act.get("snapshot"):
        act["snapshot"] = {"owners": [dict((n, dict(v)) for n, v in o["rows"].items()) for o in act["owners"]],
                           "status": dict(act["status"])}
    for i, o in enumerate(act["owners"]):
        for sp in ae.data_rows(ae.variant_of(point)):
            if sp["group"] in exempt:
                continue
            name = sp["name"]
            row = o["rows"].get(name) or {}
            wd, wf = row.get("w_d"), row.get("w_f")
            if not wd or not wf or wd <= 0 or wf <= 0:
                continue
            pct = (wd - wf) / wd * 100
            if abs(pct - p) <= tol:
                continue
            new = round(wd * (1 - p / 100), dg)
            if new <= 0 or new > wd:
                continue
            row["w_f"] = new
            o["rows"][name] = row
            act["status"][f"{i}|{name}|w_f"] = "manual"
            changes.append({"owner": i, "row": name, "old": wf, "new": new,
                            "was": round(pct, 2), "reason": f"выморозка {p:g}% от парного"})
    return {"changes": changes}


@router.get("/admin/api/freeze")
def api_freeze():
    return {"percent": percent(), "tolerance": tolerance()}


@router.post("/admin/api/editor/drafts/{draft_id}/fix-freeze")
def api_fix_freeze(draft_id: int):
    act = ae.load_draft(draft_id)
    if act is None:
        return JSONResponse({"error": "Черновик не найден"}, status_code=404)
    res = normalize_freeze(act)
    ae.save_draft(draft_id, act)
    out = _pack(draft_id, act)
    out["fix"] = {"count": len(res["changes"]), "changes": res["changes"][:40], "percent": percent()}
    return JSONResponse(out)


SCRIPT = r"""<script>
(function(){
 const BTN='edFixFreezeBtn';
 function add(){
  const work=document.getElementById('edWork');
  if(!work||document.getElementById(BTN))return;
  const tools=work.querySelector('.card .row');
  if(!tools||!work.innerHTML.includes('Предложить исправления'))return;
  const b=document.createElement('button');
  b.id=BTN;b.className='sec';b.textContent='Выморозку к норме';
  b.title='Замороженный вес по единому проценту выморозки из Правил';
  b.onclick=fix;
  const anchor=[...tools.querySelectorAll('button')].find(x=>x.textContent.includes('Предложить'));
  (anchor?anchor.parentNode:tools).insertBefore(b,anchor?anchor.nextSibling:null);
 }
 async function fix(){
  if(typeof ED==='undefined'||!ED.id)return;
  let cfg={};
  try{cfg=await fetch('/admin/api/freeze').then(x=>x.json())}catch(e){}
  const bad=ED.d.issues.filter(i=>i.level==='error'&&i.code==='freeze_range').length;
  if(!bad){alert('Строк с выморозкой вне допуска нет.');return}
  if(!confirm('Пересчитать замороженный вес в '+bad+' строке(ах) по проценту '+(cfg.percent??'')+'% от парного?\nПарной вес не меняется. Головы, шкуры и камус не трогаем.'))return;
  let r;
  try{
   r=await fetch('/admin/api/editor/drafts/'+ED.id+'/fix-freeze',{method:'POST'}).then(x=>x.json());
  }catch(e){alert('Сервис не ответил на пересчёт. Загляни в терминал, там будет текст ошибки.');return}
  if(r.error){alert(r.error);return}
  ED.d=r;
  const left=ED.d.issues.filter(i=>i.level==='error').length;
  const list=(r.fix.changes||[]).map(c=>c.row+': '+c.was+'% → '+c.new+' кг').slice(0,8).map(x=>'<div class="warn">'+x+'</div>').join('');
  edRender('<div class="ok">Выморозка '+r.fix.percent+'% поставлена в '+r.fix.count+' ячейке(ах). Красных осталось: '+left+'.</div>'+list);
 }
 new MutationObserver(add).observe(document.documentElement,{childList:true,subtree:true});
 document.addEventListener('DOMContentLoaded',add);
})();
</script>
"""


def extend_page(page):
    if "</body>" not in page:
        return page
    i = page.rindex("</body>")
    return page[:i] + SCRIPT + page[i:]
