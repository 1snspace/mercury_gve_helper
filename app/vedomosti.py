"""Акт из сводных ведомостей приёма (Тазовский): свежая и замороженная ведомости.

Подключается в admin.py двумя строками после редактора:
    from .vedomosti import router as _ved_router, extend_page as _ved_page
    router.include_router(_ved_router)
    PAGE = _ved_page(PAGE)
"""
import os
import re
import shutil
import tempfile

import openpyxl
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse

from . import act_editor as ae

router = APIRouter()

CATS = {3: "adult", 4: "calf", 5: "prov", 6: "fin", 7: "util"}
SUBS = [
    ("сердце фин", "Сердце финноз"), ("печен фин", "Печень финноз"),
    ("язык фин", "Язык финноз"), ("языки фин", "Язык финноз"), ("почк фин", "Почки финноз"),
    ("сердц", "Сердце"), ("печен", "Печень"), ("язык", "Язык"), ("языки", "Язык"), ("почк", "Почки"),
    ("лапы", "Камус"),
]
CAT_TO_ROW = {"adult": ae.N_ADULT, "calf": ae.N_CALF, "prov": ae.N_PROV, "fin": ae.N_FIN, "util": ae.N_UTIL}


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*$", str(v).strip())
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None


def _tail(v):
    if v is None:
        return None
    text = str(v)
    if "-" not in text and "–" not in text:
        return None
    return _num(re.split(r"[-–]", text)[-1])


def _kind(title):
    t = str(title).lower()
    if "замор" in t:
        return "frozen"
    if "свеж" in t:
        return "fresh"
    return None


def _sender(ws, head_row):
    skip = ("сводн", "сдатчик", "принял", "сдал", "бригада или", "№", "показат")
    for r in range(1, head_row):
        for c in range(2, 10):
            v = ws.cell(r, c).value
            if not v or not isinstance(v, str):
                continue
            t = v.strip().strip(":：")
            low = t.lower()
            if len(t) < 3 or any(low.startswith(s) for s in skip):
                continue
            if any(x in low for x in ("свеж", "замор", "ведомост", "продукц")):
                continue
            return t
    return ""


def parse_sheet(ws):
    """Ведомость одного сдатчика: построчные веса туш и субпродукты в примечании."""
    head = None
    for r in range(1, 20):
        row = " ".join(str(ws.cell(r, c).value or "") for c in range(2, 10)).lower()
        if "овал" in row and ("примеч" in row or "№" in row):
            head = r
            break
    if head is None:
        raise ValueError(f"Лист «{ws.title}»: не найдена шапка с колонками «ОВАЛ … ПРИМЕЧАНИЕ»")
    res = {"sheet": ws.title, "kind": _kind(ws.title) or "fresh", "sender": _sender(ws, head),
           "cats": {k: {"qty": 0, "w": 0.0} for k in CATS.values()}, "subs": {}, "notes": [], "head": head}
    for r in range(head + 1, ws.max_row + 1):
        b = ws.cell(r, 2).value
        if isinstance(b, str) and ("итого" in b.lower() or "принял" in b.lower()):
            break
        if isinstance(b, str) and "№" in b:
            continue
        for c, cat in CATS.items():
            v = _num(ws.cell(r, c).value)
            if v is not None and v > 0:
                res["cats"][cat]["qty"] += 1
                res["cats"][cat]["w"] += v
        note = ws.cell(r, 8).value
        if isinstance(note, str):
            low = note.lower().replace("ё", "е")
            for key, name in SUBS:
                if key in low:
                    val = _tail(note)
                    if val is None:
                        val = _num(note)
                    if val is None:
                        for c in (9, 10, 7, 6, 5):
                            val = _num(ws.cell(r, c).value)
                            if val is not None:
                                break
                    if val is not None:
                        res["subs"][name] = res["subs"].get(name, 0.0) + val
                    elif name not in res["subs"]:
                        res["notes"].append(f"«{note}» без веса")
                    break
    return res


def read_file(path, filename):
    wb = openpyxl.load_workbook(path, data_only=True)
    out = []
    for i, ws in enumerate(wb.worksheets):
        if _kind(ws.title) is None and i > 0:
            continue
        try:
            out.append(parse_sheet(ws))
        except ValueError as e:
            if len(wb.worksheets) == 1:
                raise
            out.append({"error": str(e)})
    return out


def build_act(sheets, date, sender_override=""):
    fresh = next((s for s in sheets if s.get("kind") == "fresh"), None)
    frozen = next((s for s in sheets if s.get("kind") == "frozen"), None)
    if fresh is None and frozen is None:
        raise ValueError("Не найдены листы «Свежая» и «Замороженная»")
    sender = sender_override or (fresh or frozen).get("sender") or "Сдатчик"
    rows, notes = {}, []
    for src, fld in ((fresh, "w_d"), (frozen, "w_f")):
        if not src:
            continue
        for cat, st in src["cats"].items():
            if st["qty"] or st["w"]:
                row = rows.setdefault(CAT_TO_ROW[cat], {"qty_d": None, "w_d": None, "qty_f": None, "w_f": None})
                if cat in ("adult", "calf") or fld == "w_d":
                    row["qty_d"] = st["qty"]
                row[fld] = round(st["w"], 2)
        for name, w in src["subs"].items():
            row = rows.setdefault(name, {"qty_d": None, "w_d": None, "qty_f": None, "w_f": None})
            if name == ae.N_CAMUS:
                row["qty_d"] = int(round(w))
            else:
                row[fld] = round(w, 2)
        for n in src.get("notes", []):
            if n not in notes:
                notes.append(n)
    if fresh is None:
        notes.append("Нет листа со свежей продукцией: парной вес пуст, рассчитается по кнопке «Предложить исправления»")
    if frozen is None:
        notes.append("Нет листа с замороженной продукцией: замороженный вес рассчитается по проценту выморозки")
    return {"point": "tazovsky", "date": date, "number": "", "filename": f"Ведомости {sender}.xlsx",
            "owners": [{"name": sender, "label": sender[:20],
                        "owner_type": "spk" if sender.lower().startswith("бригада") else "private",
                        "rows": rows}],
            "status": {}, "snapshot": None, "totals_f": {}, "notes": notes}


@router.post("/admin/api/editor/from-vedomosti")
async def api_from_vedomosti(date: str = Form(""), sender: str = Form(""),
                             files: list[UploadFile] = File(default=[])):
    date = (date or "").strip()
    if not date:
        return JSONResponse({"error": "Укажи дату приёма (поле «Дата приёма»)"}, status_code=400)
    tmp = tempfile.mkdtemp()
    sheets, errors = [], []
    try:
        for i, f in enumerate(files or []):
            path = os.path.join(tmp, f"v{i}.xlsx")
            with open(path, "wb") as out:
                shutil.copyfileobj(f.file, out)
            try:
                for s in read_file(path, f.filename or ""):
                    if s.get("error"):
                        errors.append(s["error"])
                    else:
                        sheets.append(s)
            except Exception as ex:
                errors.append(f"{f.filename}: {ex}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not sheets:
        return JSONResponse({"error": "; ".join(errors) or "Не удалось прочитать ведомости"}, status_code=400)

    by_sender = {}
    for s in sheets:
        by_sender.setdefault(s["sender"] or "", []).append(s)
    if sender:
        by_sender = {"": sheets}
    ids = []
    try:
        for name, group in by_sender.items():
            act = build_act(group, date, sender or name)
            res = ae.suggest(act)
            act["notes"].append(f"Рассчитано по нормам: {len(res['changes'])} ячеек")
            act["notes"] += res["notes"]
            ids.append(ae.save_draft(None, act))
    except Exception as ex:
        return JSONResponse({"error": f"Не удалось собрать акт: {ex}"}, status_code=400)
    return JSONResponse({"ok": True, "ids": ids, "count": len(ids),
                         "senders": list(by_sender.keys()), "errors": errors})


SCRIPT = r"""<script>
(function(){
 const BOX='vedBox';
 function today(){
  const n=new Date(),p=x=>String(x).padStart(2,'0');
  return n.getFullYear()+'-'+p(n.getMonth()+1)+'-'+p(n.getDate());
 }
 function build(){
  const tab=document.getElementById('tab-editor');
  if(!tab||tab.querySelector('#'+BOX))return;
  const card=tab.querySelector('.card');
  if(!card)return;
  const d=document.createElement('details');
  d.id=BOX;d.className='card';
  d.innerHTML=`<summary><b>Сформировать акт из ведомостей (Тазовский)</b></summary>
   <div style="margin-top:10px"><small>Укажи дату приёма, выбери ведомости и собери акт.
   Субпродукты берутся из примечания, головы, шкуры, копыта и биоотходы рассчитаются по нормам из Правил.</small>
   <div class="row"><label>Дата приёма<input type="date" id="vedDate" required></label>
   <button class="sec" onclick="document.getElementById('vedDate').value=vedToday()">Сегодня</button>
   <label>Сдатчик (если не определился)<input id="vedSender" placeholder="бригада или частник"></label></div>
   <div class="row"><label>Ведомости xlsx<input type="file" id="vedFiles" accept=".xlsx" multiple></label>
   <button class="primary" onclick="vedBuild()">Собрать акт</button></div><div id="vedMsg"></div></div>`;
  card.parentNode.insertBefore(d,card.nextSibling);
 }
 async function vedBuild(){
  const m=document.getElementById('vedMsg'),dt=document.getElementById('vedDate').value;
  const fs=document.getElementById('vedFiles').files;
  if(!dt){m.innerHTML='<span class="err">Сначала укажи дату приёма: выбери её в поле «Дата приёма»</span>';return}
  if(!fs.length){m.innerHTML='<span class="err">Выбери файл ведомости</span>';return}
  const fd=new FormData();fd.append('date',dt);fd.append('sender',document.getElementById('vedSender').value.trim());
  for(const f of fs)fd.append('files',f);
  m.innerHTML='<small>Собираю акт за '+dt+'…</small>';
  const r=await fetch('/admin/api/editor/from-vedomosti',{method:'POST',body:fd}).then(x=>x.json());
  if(r.error){m.innerHTML='<span class="err">'+esc(r.error)+'</span>';return}
  await edLoadList();await edOpen(r.ids[0]);
 }
 window.vedBuild=vedBuild;window.vedToday=today;
 new MutationObserver(build).observe(document.body,{childList:true,subtree:true});
 document.addEventListener('DOMContentLoaded',build);
})();
</script>
"""


def extend_page(page):
    if "</body>" not in page:
        return page
    i = page.rindex("</body>")
    return page[:i] + SCRIPT + page[i:]
