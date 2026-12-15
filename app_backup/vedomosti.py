"""Акт из ведомостей приёма (Тазовский): один файл = один акт, один лист = один владелец."""
import os
import re
import shutil
import tempfile

import openpyxl
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse

from . import act_editor as ae

router = APIRouter()

COL_ADULT = 3
COL_CALF = 4
COL_PROV = 5
COL_FIN = 6
COL_UTIL = 7

ROW_FIRST = 7
ROW_LAST = 156
ROW_TOTAL = 157
ROW_HEADS = 158

ROW_OVAL_TOTAL = 163
ROW_OVAL_ADULT = 164
ROW_OVAL_CALF = 165
ROW_PROV = 166
ROW_FIN = 167
ROW_UTIL = 168

ROW_SUB_FIRST = 173
ROW_SUB_LAST = 180
ROW_CAMUS = 181

SUB_ROWS = {
    173: "Сердце",
    174: "Печень",
    175: "Язык",
    176: "Почки",
    177: "Сердце финноз",
    178: "Печень финноз",
    179: "Язык финноз",
    180: "Почки финноз",
}


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"(\d+(?:[.,]\d+)?)", str(v).strip())
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None


def _cell(ws, row, col):
    return ws.cell(row, col).value


def _sender(ws):
    v = _cell(ws, 4, 3)
    if v:
        return str(v).strip()
    v = _cell(ws, 4, 2)
    if v and ":" in str(v):
        return str(v).split(":", 1)[1].strip()
    return ws.title or "Сдатчик"


def parse_sheet(ws):
    res = {
        "sheet": ws.title,
        "sender": _sender(ws),
        "cats": {
            "adult": {"qty": 0, "w": 0.0},
            "calf": {"qty": 0, "w": 0.0},
            "prov": {"qty": 0, "w": 0.0},
            "fin": {"qty": 0, "w": 0.0},
            "util": {"qty": 0, "w": 0.0},
        },
        "frozen": {
            "adult": None,
            "calf": None,
            "oval": None,
            "prov": None,
            "fin": None,
            "util": None,
        },
        "subs": {},
        "camus": None,
        "notes": [],
    }
    for r in range(ROW_FIRST, ROW_LAST + 1):
        vals = {
            "adult": _num(_cell(ws, r, COL_ADULT)),
            "calf": _num(_cell(ws, r, COL_CALF)),
            "prov": _num(_cell(ws, r, COL_PROV)),
            "fin": _num(_cell(ws, r, COL_FIN)),
            "util": _num(_cell(ws, r, COL_UTIL)),
        }
        for k, v in vals.items():
            if v is not None and v > 0:
                res["cats"][k]["qty"] += 1
                res["cats"][k]["w"] += v
    res["frozen"]["adult"] = _num(_cell(ws, ROW_OVAL_ADULT, 5))
    res["frozen"]["calf"] = _num(_cell(ws, ROW_OVAL_CALF, 5))
    res["frozen"]["oval"] = _num(_cell(ws, ROW_OVAL_TOTAL, 5))
    res["frozen"]["prov"] = _num(_cell(ws, ROW_PROV, 5))
    res["frozen"]["fin"] = _num(_cell(ws, ROW_FIN, 5))
    res["frozen"]["util"] = _num(_cell(ws, ROW_UTIL, 5))
    for r, name in SUB_ROWS.items():
        wd = _num(_cell(ws, r, 4))
        wf = _num(_cell(ws, r, 5))
        if wd is not None or wf is not None:
            res["subs"][name] = {"w_d": wd, "w_f": wf}
    camus_qty = _num(_cell(ws, ROW_CAMUS, 4))
    if camus_qty is not None and camus_qty > 0:
        res["camus"] = int(round(camus_qty))
    return res


def build_owner(sheet):
    rows, notes = {}, []
    def row(name):
        return rows.setdefault(name, {"qty_d": None, "w_d": None, "qty_f": None, "w_f": None})
    for key, name in (
        ("adult", ae.N_ADULT),
        ("calf", ae.N_CALF),
        ("prov", ae.N_PROV),
        ("fin", ae.N_FIN),
        ("util", ae.N_UTIL),
    ):
        st = sheet["cats"][key]
        if st["qty"] or st["w"]:
            r = row(name)
            r["qty_d"] = st["qty"]
            r["w_d"] = round(st["w"], 2)
    for key, name in (
        ("prov", ae.N_PROV),
        ("fin", ae.N_FIN),
        ("util", ae.N_UTIL),
    ):
        fz = sheet["frozen"][key]
        if fz is not None and fz > 0:
            row(name)["w_f"] = round(fz, 2)
    adult_f = sheet["frozen"]["adult"]
    calf_f = sheet["frozen"]["calf"]
    oval_f = sheet["frozen"]["oval"]
    if adult_f is not None and adult_f > 0:
        row(ae.N_ADULT)["w_f"] = round(adult_f, 2)
    if calf_f is not None and calf_f > 0:
        row(ae.N_CALF)["w_f"] = round(calf_f, 2)
    adult_w = sheet["cats"]["adult"]["w"]
    calf_w = sheet["cats"]["calf"]["w"]
    if oval_f is not None and oval_f > 0 and not (adult_f or calf_f):
        base = adult_w + calf_w
        if base <= 0:
            notes.append("Указан замороженный овал, но нет парных весов взрослых и телят")
        elif oval_f >= base:
            notes.append(f"Замороженный овал {oval_f:g} кг больше или равен парному {base:g} кг")
        else:
            if adult_w and calf_w:
                a = round(oval_f * adult_w / base, 1)
                c = round(oval_f - a, 1)
            elif adult_w:
                a, c = round(oval_f, 1), 0.0
            else:
                a, c = 0.0, round(oval_f, 1)
            row(ae.N_ADULT)["w_f"] = a
            row(ae.N_CALF)["w_f"] = c
    for name, vals in sheet["subs"].items():
        wd, wf = vals.get("w_d"), vals.get("w_f")
        if wd is None and wf is None:
            continue
        r = row(name)
        if wd is not None:
            r["w_d"] = round(wd, 2)
        if wf is not None:
            r["w_f"] = round(wf, 2)
        if wf is not None and wd is not None and wf > wd:
            notes.append(f"«{name}»: замороженный вес {wf:g} больше парного {wd:g}")
    if sheet["camus"]:
        row(ae.N_CAMUS)["qty_d"] = sheet["camus"]
    if not (adult_f or calf_f or oval_f):
        notes.append("Замороженный овал не указан: вес рассчитается по правилам из раздела «Правила»")
    return {
        "name": sheet["sender"],
        "label": sheet["sender"][:20],
        "owner_type": "spk" if sheet["sender"].lower().startswith("бригада") else "private",
        "rows": rows,
    }, notes


def build_act(sheets, date, sender_override=""):
    owners, notes = [], []
    for sheet in sheets:
        owner, owner_notes = build_owner(sheet)
        owners.append(owner)
        notes += owner_notes
    if not owners:
        raise ValueError("Не найдено ни одного заполненного листа")
    sender = sender_override or (owners[0]["name"] if len(owners) == 1 else "Все сдатчики")
    return {
        "point": "tazovsky",
        "date": date,
        "number": "",
        "filename": f"Ведомости {sender}.xlsx",
        "owners": owners,
        "status": {},
        "snapshot": None,
        "totals_f": {},
        "notes": notes,
    }


def read_file(path, filename):
    wb = openpyxl.load_workbook(path, data_only=True)
    out = []
    for ws in wb.worksheets:
        try:
            out.append(parse_sheet(ws))
        except Exception as ex:
            out.append({"error": f"Лист «{ws.title}»: {ex}"})
    return out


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
    try:
        act = build_act(sheets, date, sender)
        res = ae.suggest(act)
        act["notes"].append(f"Рассчитано по нормам: {len(res['changes'])} ячеек")
        act["notes"] += res["notes"]
        act_id = ae.save_draft(None, act)
    except Exception as ex:
        return JSONResponse({"error": f"Не удалось собрать акт: {ex}"}, status_code=400)
    return JSONResponse({"ok": True, "ids": [act_id], "count": 1,
                         "owners": [o["name"] for o in act["owners"]], "errors": errors})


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
   <div style="margin-top:10px"><small>Укажи дату приёма, выбери ведомости и собери один акт.
   Один лист = один владелец. Правила выморозки берутся из раздела «Правила».</small>
   <div class="row"><label>Дата приёма<input type="date" id="vedDate" required></label>
   <button class="sec" onclick="document.getElementById('vedDate').value=vedToday()">Сегодня</button>
   <label>Сдатчик (если один лист)<input id="vedSender" placeholder="бригада или частник"></label></div>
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