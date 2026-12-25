"""Страница «Все загруженные акты»: слева дерево убойник → хозяйство → дата, справа выбранный акт в формате шаблона (тем же рисовальщиком,
что и во вкладке «Редактор актов») с выморозкой и правкой ячеек прямо в таблице.

Правки пишутся в сам акт в базе (таблица acts_v3) на месте: номер акта, ключи владельцев и отметки «забиты/заморожены» не меняются.
Каждая исправленная ячейка запоминается вместе с исходным значением (поле edits в данных акта): её можно вернуть по одной или все сразу.
Подключается в ext_api.py до home_router: этот модуль забирает адреса /acts и /act/{id}.
"""
import copy
import datetime
import html
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from . import act_editor as ae
from . import act_store, act_view, day_plan

router = APIRouter()
e = html.escape
F4 = ("qty_d", "w_d", "qty_f", "w_f")
GROUPS = {"meat": "Мясо", "sub": "Субпродукты", "head": "Прочая продукция", "skin": "Прочая продукция", "hooves": "Прочая продукция", "waste": "Прочая продукция"}
LEVEL_CLASS = {"error": "fe", "warn": "fw"}
fdate = lambda iso: "—" if not iso else "{2}.{1}.{0}".format(*iso.split("-"))


# ------------------------------------------------------------------ данные
def _is_total(key):
    return key == ae.TOTAL or key.startswith(ae.TOTAL + ":")


def _raw(act_id):
    import json
    with act_store._conn() as c:
        r = c.execute("SELECT * FROM acts_v3 WHERE id=?", (act_id,)).fetchone()
    if not r:
        return None
    return {"id": r["id"], "point": r["point"], "date": r["act_date"], "number": r["number"], "filename": r["filename"],
            "uploaded_at": r["uploaded_at"], "data": json.loads(r["data"])}


def _save(act_id, parsed):
    import json
    with act_store._conn() as c:
        c.execute("UPDATE acts_v3 SET data=? WHERE id=?", (json.dumps(parsed, ensure_ascii=False), act_id))


def _companies(point, owners):
    """Коды хозяйств, чьи владельцы есть в акте (порядок как на /plan)."""
    names = {day_plan.company_of(point, (o or {}).get("owner_type", "")) for o in owners} or {day_plan.COMPANY_OOO}
    return [code for code, name in day_plan.COMPANIES if name in names]


def tree():
    """[{point, point_name, companies: [{code, company, acts: [{id, date, owners, edits, filename}]}]}]; убойники по порядку плана, даты новые сверху.
    Акт попадает в каждое хозяйство, чьи владельцы в нём есть; хозяйства показываются, только если их в убойнике несколько."""
    acts = act_store.list_acts()
    by_point = {}
    for a in acts:
        real = [s for s in a["scopes"] if not _is_total(s["key"])] or a["scopes"]
        edits = len((_raw_edits(a["id"])))
        for code in _companies(a["point"], real):
            comp = dict(day_plan.COMPANIES)[code]
            n = sum(1 for s in real if day_plan.company_of(a["point"], s.get("owner_type", "")) == comp)
            by_point.setdefault(a["point"], {}).setdefault(code, []).append(
                {"id": a["id"], "date": a["date"], "owners": n, "edits": edits, "filename": a["filename"]})
    out = []
    for p in sorted(by_point, key=day_plan.point_rank):
        comps = [{"code": code, "company": name, "acts": sorted(by_point[p][code], key=lambda x: (x["date"], x["id"]), reverse=True)}
                 for code, name in day_plan.COMPANIES if code in by_point[p]]
        out.append({"point": p, "point_name": act_store.POINT_NAMES.get(p, p), "companies": comps, "single": len(comps) == 1})
    return out


def _raw_edits(act_id):
    r = _raw(act_id)
    return (r["data"].get("edits") or {}) if r else {}


def build_view(act_id, company=""):
    """Акт в виде черновика редактора (как его рисует вкладка «Редактор актов») плюс соответствие владельцев ключам акта в базе.

    Значения владельцев показываются как лежат в акте. Исключение: строка, где замороженный вес указан только в колонке ИТОГО
    (так бывает у Антипаюты), раскладывается по владельцам пропорционально парному весу, как в редакторе; такие ячейки помечены «расчёт»."""
    raw = _raw(act_id)
    if not raw:
        return None
    parsed = raw["data"]
    act = ae.from_parsed(parsed, raw["filename"] or "")
    real = [k for k in parsed["scopes"] if not _is_total(k)]
    tkey = next((k for k in parsed["scopes"] if _is_total(k)), None)
    keys = real if real else ([tkey] if tkey else [])
    if len(keys) != len(act["owners"]):
        raise ValueError("Состав владельцев акта не совпал с данными: акт нужно загрузить заново")
    rows = [sp for sp in ae.data_rows(ae.variant_of(act["point"])) if sp["group"] in ("meat", "sub")]
    stored = act.get("totals_f") or {}
    need = {sp["name"]: stored[sp["name"]] for sp in rows
            if stored.get(sp["name"]) and not any(((o["rows"].get(sp["name"]) or {}).get("w_f") or 0) > 0 for o in act["owners"])}
    dist = set()
    if need:
        act["totals_f"], act["status"] = need, {}
        ae.apply_totals(act)
        dist = {tuple(k.split("|", 2)[:2]) for k, st in act["status"].items() if st == "dist"}      # {(индекс владельца, строка)}
    keep = list(range(len(act["owners"])))
    name = dict(day_plan.COMPANIES).get(company)
    if name:
        idx = [i for i, o in enumerate(act["owners"]) if day_plan.company_of(act["point"], o.get("owner_type", "")) == name]
        if idx and len(idx) < len(act["owners"]):
            keep = idx
    new_index = {old: new for new, old in enumerate(keep)}
    all_keys = keys
    act["owners"] = [act["owners"][i] for i in keep]
    keys = [keys[i] for i in keep]
    status = {f"{new_index[int(i)]}|{n}|w_f": "dist" for i, n in dist if int(i) in new_index}
    for ek in (parsed.get("edits") or {}):
        sk, row, field = ek.rsplit("|", 2)
        if sk in keys:
            status[f"{keys.index(sk)}|{row}|{field}"] = "manual"
    for ek in (parsed.get("edits") or {}):             # правка веса владельцев - это правка общего замороженного веса: подсвечиваем и ИТОГО
        sk, row, field = ek.rsplit("|", 2)
        if field == "w_f" and any(sp["name"] == row for sp in rows):
            status[f"T|{row}|w_f"] = "manual"
    act["status"] = status
    # колонка ИТОГО - сумма показанных владельцев
    act["totals_f"] = {n: x for n, x in ((sp["name"], ae._sum([(o["rows"].get(sp["name"]) or {}).get("w_f") for o in act["owners"]])) for sp in rows) if x}
    return {"raw": raw, "parsed": parsed, "act": act, "keys": keys, "all_keys": all_keys, "tkey": tkey, "real": real,
            "dist": {(new_index[int(i)], n) for i, n in dist if int(i) in new_index}, "company": company if name else ""}


# ------------------------------------------------------------------ правка
def _snapshot(v):
    names = {sp["name"] for sp in ae.data_rows(ae.variant_of(v["act"]["point"]))}
    cells = {}
    for i, o in enumerate(v["act"]["owners"]):
        for n in names:
            r = o["rows"].get(n) or {}
            for f in ae.FIELDS:
                cells[(i, n, f)] = r.get(f)
    return {"cells": cells}


def _same(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 1e-9)


def _write_owner(parsed, key, o):
    rows = {n: {f: v.get(f) for f in F4} for n, v in o["rows"].items()}
    for n, d in ae.derived(o["rows"]).items():
        rows[n] = {"qty_d": d["qty_d"], "w_d": d["w_d"], "qty_f": (rows.get(n) or {}).get("qty_f"), "w_f": d["w_f"]}
    parsed["scopes"][key]["rows"] = rows


def _commit(v, before, record=True, clear_edits=False):
    """Записывает изменённых владельцев обратно в акт и ведёт список правок (старое значение запоминается один раз)."""
    parsed, act, keys = v["parsed"], v["act"], v["keys"]
    after = _snapshot(v)
    changed = {k for k, val in after["cells"].items() if not _same(val, before["cells"].get(k))}
    edits = {} if clear_edits else dict(parsed.get("edits") or {})
    stamp = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    touched = set()
    for (i, n, f) in sorted(changed, key=lambda x: (x[0], x[1], x[2])):
        touched.add(n)
        if record:
            ek = f"{keys[i]}|{n}|{f}"
            old = edits[ek]["old"] if ek in edits else before["cells"].get((i, n, f))
            new = after["cells"][(i, n, f)]
            if _same(old, new):
                edits.pop(ek, None)
            else:
                edits[ek] = {"old": old, "new": new, "at": stamp}
    rows_changed = {c[1] for c in changed}
    write = {c[0] for c in changed} | {i for (i, n) in v["dist"] if n in rows_changed}       # расчётные доли той же строки сохраняем вместе
    for i in sorted(write):
        _write_owner(parsed, keys[i], act["owners"][i])
    if v["tkey"] and v["real"] and touched:
        if touched & {ae.N_ADULT, ae.N_CALF, ae.N_FIN, ae.N_PROV, ae.N_UTIL}:
            touched |= {ae.N_OVAL, ae.N_ALL}
        trows = parsed["scopes"][v["tkey"]].setdefault("rows", {})
        for n in touched:
            stored = [parsed["scopes"][k]["rows"].get(n) or {} for k in v["real"]]
            if n in (ae.N_OVAL, ae.N_ALL):         # строки-суммы считаются по составляющим каждого владельца
                vals = [ae.derived(parsed["scopes"][k]["rows"]).get(n) or {} for k in v["real"]]
                trows[n] = {"qty_d": ae._sum([x.get("qty_d") for x in vals]), "w_d": ae._sum([x.get("w_d") for x in vals]),
                            "qty_f": ae._sum([x.get("qty_f") for x in stored]), "w_f": ae._sum([x.get("w_f") for x in vals])}
            else:
                trows[n] = {f: ae._sum([x.get(f) for x in stored]) for f in F4}
    if edits:
        parsed["edits"] = edits
    else:
        parsed.pop("edits", None)
    _save(v["raw"]["id"], parsed)


def edit_cell(act_id, company, owner, row, field, value):
    """-> (view, None) или (None, текст ошибки)."""
    v = build_view(act_id, company)
    if v is None:
        return None, "Акт не найден"
    act = v["act"]
    if field not in ae.FIELDS:
        return None, "Неверная ячейка"
    before = _snapshot(v)
    if owner == "T":
        if field != "w_f" or not (ae._f(value) or 0) > 0:
            return None, "Введите общий замороженный вес больше нуля"
        ae.set_total_f(act, row, value)         # раскладывается по показанным владельцам пропорционально парному; правятся ячейки владельцев
    else:
        try:
            i = int(owner)
        except (TypeError, ValueError):
            return None, "Неверная ячейка"
        if not 0 <= i < len(act["owners"]):
            return None, "Неверная ячейка"
        ae.set_cell(act, i, row, field, value)
    _commit(v, before)
    return build_view(act_id, company), None


def revert(act_id, company="", edit_key=None):
    """Возвращает исходное значение одной правки (edit_key) или всех правок акта."""
    v = build_view(act_id, "")
    if v is None:
        return None, "Акт не найден"
    edits = dict(v["parsed"].get("edits") or {})
    if edit_key and edit_key not in edits:
        return None, "Такой правки нет"
    pick = {edit_key: edits[edit_key]} if edit_key else edits
    before = _snapshot(v)
    act = v["act"]
    for ek, rec in pick.items():
        sk, row, f = ek.rsplit("|", 2)
        if sk in v["keys"]:
            ae.set_cell(act, v["keys"].index(sk), row, f, rec["old"])
    left = {k: x for k, x in edits.items() if k not in pick}
    _commit(v, before, record=False)
    p = _raw(act_id)["data"]
    if left:
        p["edits"] = left
    else:
        p.pop("edits", None)
    _save(act_id, p)
    return build_view(act_id, company), None


# ------------------------------------------------------------------ рисование
def _issues(v):
    by = {}
    for i in ae.validate(v["act"]):
        if i.get("row"):
            by.setdefault(f"{i['owner']}|{i['row']}|{i['field']}", []).append(i)
    return by


def sheet_html(sh, iss, status):
    total = sum(sh["cols"])
    rows = []
    for r in sh["rows"]:
        tds = []
        for ci, c in enumerate(r["cells"]):
            inner = e(str(c["t"] if c["t"] is not None else ""))
            if c["k"]:
                key = f"{c['k'][0]}|{c['k'][1]}|{c['k'][2]}"
                msgs = iss.get(key, [])
                lv = [x["level"] for x in msgs]
                cls = ("e " if "error" in lv else "w " if "warn" in lv else "") + (status.get(key) or "")
                val = "" if c["v"] is None else c["v"]
                inner = (f'<input class="xi {cls}" title="{e(chr(10).join(x["message"] for x in msgs))}" data-k="{e(key)}" data-c="{ci}" '
                         f'value="{e(str(val))}">')
            tds.append(f'<td colspan="{c["cs"]}" rowspan="{c["rs"]}" style="{e(c["css"])}">{inner}</td>')
        rows.append(f'<tr style="height:{r["h"]}px">{"".join(tds)}</tr>')
    cols = "".join(f'<col style="width:{w}px">' for w in sh["cols"])
    return f'<table class="xl" style="width:{total}px"><colgroup>{cols}</colgroup><tbody>{"".join(rows)}</tbody></table>'


def freeze_html(v, by):
    """Выморозка по продукции и владельцам: парной → замороженный, процент; цвет по замечаниям редактора актов."""
    act = v["act"]
    owners = act["owners"]
    spec = [sp for sp in ae.data_rows(ae.variant_of(act["point"])) if sp["group"] != "camus"]
    head = "".join(f"<th>{e(o['label'])}</th>" for o in owners) + "<th>Итого</th>"
    body, last_group = "", None
    for sp in spec:
        n = sp["name"]
        cells, tw, tf, any_ = "", 0.0, 0.0, False
        for i, o in enumerate(owners):
            r = o["rows"].get(n) or {}
            wd, wf = r.get("w_d"), r.get("w_f")
            if wd and wd > 0:
                any_ = True
                lv = [x["level"] for x in by.get(f"{i}|{n}|w_f", [])]
                cls = LEVEL_CLASS["error"] if "error" in lv else LEVEL_CLASS["warn"] if "warn" in lv else ""
                if wf and wf > 0:
                    tw += wd; tf += wf
                    cells += f'<td class="{cls}">{wd:.2f} → {wf:.2f}<br><b>{(wd - wf) / wd * 100:.2f}%</b></td>'
                else:
                    cells += f'<td class="{cls or "fw"}">{wd:.2f} → <i>нет</i></td>'
            else:
                cells += "<td></td>"
        if not any_:
            continue
        lv = [x["level"] for x in by.get(f"T|{n}|w_f", [])]
        cls = LEVEL_CLASS["error"] if "error" in lv else LEVEL_CLASS["warn"] if "warn" in lv else ""
        total = f'<td class="{cls}">{tw:.2f} → {tf:.2f}<br><b>{(tw - tf) / tw * 100:.2f}%</b></td>' if tw > 0 and tf > 0 else "<td></td>"
        g = GROUPS.get(sp["group"], "")
        if g != last_group:
            body += f'<tr class="fg"><td colspan="{len(owners) + 2}">{e(g)}</td></tr>'
            last_group = g
        label = sp["label"] or n
        body += f"<tr><td>{e(label)}</td>{cells}{total}</tr>"
    if not body:
        return '<p class="muted">В акте нет продукции с парным весом.</p>'
    return (f'<table class="fz"><thead><tr><th>Продукция</th>{head}</tr></thead><tbody>{body}</tbody></table>'
            '<p class="muted">Парной вес → замороженный, выморозка в процентах. Красным и жёлтым отмечено то, что редактор актов считает ошибкой или замечанием.</p>')


def _owner_label(v, ek):
    sk = ek.split("|")[0]
    sc = v["parsed"]["scopes"].get(sk) or {}
    return sc.get("label") or sc.get("title") or sk


_g = lambda x: "" if x is None else format(x, "g")
FIELD_NAME = {"qty_d": "количество", "w_d": "парной вес", "w_f": "замороженный вес", "qty_f": "количество замороженной"}


def viewer_html(v):
    if v is None:
        return '<div class="card muted">Выберите акт слева.</div>'
    raw, act, parsed = v["raw"], v["act"], v["parsed"]
    by = _issues(v)
    cnt = {"error": 0, "warn": 0}
    issues = ae.validate(act)
    for i in issues:
        cnt[i["level"]] = cnt.get(i["level"], 0) + 1
    sheets = act_view.sheet_views(act)
    status = act["status"]
    edits = parsed.get("edits") or {}
    comp = dict(day_plan.COMPANIES).get(v["company"], "")
    title = f"{act_store.POINT_NAMES.get(raw['point'], raw['point'])} · {fdate(raw['date'])}" + (f" · {comp}" if comp else "")
    notes = "".join(f'<div class="warn">{e(n)}</div>' for n in (parsed.get("notes") or []))
    ilist = "".join(f'<div class="{"fe" if i["level"] == "error" else "fw"}">{"●" if i["level"] == "error" else "○"} {e(i["message"])}</div>' for i in issues[:80])
    erows = "".join(
        f'<tr><td>{e(_owner_label(v, ek))}</td><td>{e(ek.split("|")[1])}</td><td>{e(FIELD_NAME.get(ek.split("|")[2], ek.split("|")[2]))}</td>'
        f'<td>{_g(r["old"])}</td><td>{_g(r["new"])}</td><td>{e(r.get("at", ""))}</td>'
        f'<td><button class="sec" data-revert="{e(ek)}">Вернуть</button></td></tr>' for ek, r in edits.items())
    sheets_html = "".join(f'<h4>{e(s["name"])}</h4><div class="xlw">{sheet_html(s, by, status)}</div>' for s in sheets)
    dl = f"/acts/{raw['id']}/download" + (f"?company={quote(v['company'])}" if v["company"] else "")
    return (f'<div class="card"><div class="acthead"><b>{e(title)}</b><small>{e(raw["filename"] or "")} · загружен {e(raw["uploaded_at"] or "")}</small></div>'
            f'<div class="row"><a href="{e(dl)}"><button class="sec">Скачать по шаблону (xlsx)</button></a>'
            + (f'<button class="sec" id="revAll">Вернуть все исходные значения ({len(edits)})</button>' if edits else "")
            + f'<form method="post" action="/acts/{raw["id"]}/delete" onsubmit="return confirm(\'Удалить акт целиком, со всеми владельцами?\')" style="margin-left:auto">'
            '<button class="danger">Удалить акт</button></form></div>'
            f'{notes}<div><span class="fe">Красных: {cnt["error"]}</span> · <span class="fw">жёлтых: {cnt["warn"]}</span> · '
            '<small>нормы в «Настройки → Правила»; изменённые вами ячейки подсвечены оранжевым</small></div>'
            f'<details><summary>Список замечаний ({len(issues)})</summary>{ilist or "<small>Замечаний нет</small>"}</details>'
            + (f'<details open><summary>Исправлено вручную ({len(edits)})</summary><table class="fz"><thead><tr><th>Владелец</th><th>Строка</th><th>Что</th>'
               f'<th>Было</th><th>Стало</th><th>Когда</th><th></th></tr></thead><tbody>{erows}</tbody></table></details>' if edits else "")
            + '</div>'
            f'<div class="card"><h3>Выморозка</h3>{freeze_html(v, by)}</div>'
            f'<div class="card"><div class="row" style="align-items:center"><b>Акт в формате шаблона</b>'
            '<label style="flex-direction:row;align-items:center;gap:6px">Масштаб <select id="zoom">'
            + "".join(f'<option value="{z}">{int(z * 100)}%</option>' for z in (0.5, 0.6, 0.7, 0.8, 0.9, 1))
            + '</select></label><span class="edleg"><span style="background:#fecaca">ошибка</span><span style="background:#fde68a">замечание</span>'
            '<span style="background:#fce4d6">исправлено</span><span style="background:#fff2cc">расчёт</span></span></div>'
            f'<div class="zw">{sheets_html}</div></div>')


def tree_html(selected, company):
    out = []
    for p in tree():
        inner = ""
        for c in p["companies"]:
            items = "".join(
                f'<div class="ai{" sel" if a["id"] == selected and (company == c["code"] or p["single"]) else ""}">'
                f'<a href="/acts?act={a["id"]}&company={c["code"]}">{fdate(a["date"])}</a> '
                f'<small>{a["owners"]} влад.{" · ✎" + str(a["edits"]) if a["edits"] else ""}</small></div>' for a in c["acts"])
            inner += items if p["single"] else f'<details open><summary>{e(c["company"])} <small>({len(c["acts"])})</small></summary>{items}</details>'
        total = sum(len(c["acts"]) for c in p["companies"])
        out.append(f'<details open><summary><b>{e(p["point_name"])}</b> <small>({total})</small></summary>{inner}</details>')
    return "".join(out) or '<p class="muted">Актов пока нет. Загрузите их на главной, во вкладке убойника.</p>'


CSS = """<style>
 body{font:14px Arial,sans-serif;margin:0;background:#f6f7f9;color:#18181b}
 header{background:#fff;border-bottom:1px solid #e4e4e7;padding:12px 24px;display:flex;gap:20px;align-items:baseline}
 header h1{font-size:18px;margin:0} a{color:#4338ca}
 .wrap{display:flex;gap:16px;padding:16px 24px;align-items:flex-start}
 aside{width:270px;flex:none;background:#fff;border:1px solid #e4e4e7;border-radius:12px;padding:10px 12px;max-height:88vh;overflow:auto;position:sticky;top:8px}
 aside details{margin:2px 0} aside details details{margin-left:12px} aside summary{cursor:pointer;padding:3px 0}
 .ai{padding:2px 4px 2px 16px;border-radius:6px}.ai.sel{background:#eef2ff;font-weight:600}.ai a{text-decoration:none}
 section{flex:1;min-width:0}
 .card{background:#fff;border:1px solid #e4e4e7;border-radius:12px;padding:14px 16px;margin-bottom:14px}
 .acthead{display:flex;gap:12px;align-items:baseline;margin-bottom:8px}.row{display:flex;gap:12px;flex-wrap:wrap;margin:8px 0;align-items:center}
 .muted,small{color:#71717a}.warn{color:#b26a00}.fe{color:#b91c1c}.fw{color:#a16207}
 button{font:14px Arial;cursor:pointer;padding:6px 12px;border-radius:8px;border:1px solid #d4d4d8;background:#fff}
 button.danger{border-color:#fca5a5;color:#b91c1c}
 table.fz{border-collapse:collapse;font-size:13px;width:100%}table.fz td,table.fz th{border:1px solid #e4e4e7;padding:4px 8px;text-align:left}
 table.fz th{background:#f4f4f5}table.fz td.fe{background:#fee2e2;color:#7f1d1d}table.fz td.fw{background:#fef3c7;color:#78350f}
 tr.fg td{background:#f1e6e2;font-weight:600}
 .xlw{overflow:auto;max-height:78vh;background:#fff;border:1px solid #d4d4d8;border-radius:8px;padding:6px;margin-bottom:10px}
 table.xl{border-collapse:collapse;table-layout:fixed}table.xl td{padding:0 3px;overflow:hidden;white-space:nowrap;text-overflow:clip}
 .xi{width:100%;height:100%;box-sizing:border-box;border:none;background:transparent;font:inherit;text-align:right;padding:0 2px;outline:none;margin:0;color:inherit}
 .xi:focus{outline:2px solid #4338ca;outline-offset:-2px;background:#eef2ff}
 .xi.e{background:#fecaca}.xi.w{background:#fde68a}.xi.calc,.xi.dist{background:#fff2cc;box-shadow:inset 0 0 0 1px #eab308}
 .xi.manual{background:#fce4d6;box-shadow:inset 0 0 0 1px #f97316}
 .edleg span{display:inline-block;padding:1px 8px;margin-right:6px;border-radius:4px;font-size:12px}
</style>"""

SCRIPT = r"""<script>
const ACT=%(act)s,COMPANY=%(company)s,H={'Content-Type':'application/json','X-Helper':'1'};
let fk=null;
const zoomVal=()=>+(localStorage.getItem('actsZoom')||0.8);
function applyZoom(){const z=document.getElementById('zoom');if(!z)return;z.value=String(zoomVal());document.querySelectorAll('.zw').forEach(w=>w.style.zoom=zoomVal());}
async function post(u,b){const r=await fetch(u,{method:'POST',headers:H,body:JSON.stringify(b||{})});return r.json();}
function show(r){if(r.error){alert(r.error);return}const v=document.getElementById('viewer');v.innerHTML=r.html;applyZoom();
 if(fk){const el=[...document.querySelectorAll('.xi')].find(x=>x.dataset.k===fk);if(el)el.focus()}}
document.addEventListener('focusin',ev=>{const k=ev.target&&ev.target.dataset&&ev.target.dataset.k;if(k)fk=k});
document.addEventListener('change',async ev=>{const el=ev.target;
 if(el.id==='zoom'){localStorage.setItem('actsZoom',el.value);applyZoom();return}
 if(!el.classList.contains('xi')||!el.dataset.k)return;
 const p=el.dataset.k.split('|');
 show(await post('/acts/api/'+ACT+'/cell',{company:COMPANY,owner:p[0],row:p[1],field:p[2],value:el.value}));});
document.addEventListener('click',async ev=>{const b=ev.target.closest('button');if(!b)return;
 if(b.id==='revAll'){if(!confirm('Вернуть исходные значения во всех исправленных ячейках?'))return;show(await post('/acts/api/'+ACT+'/revert',{company:COMPANY}))}
 else if(b.dataset.revert){show(await post('/acts/api/'+ACT+'/revert',{company:COMPANY,key:b.dataset.revert}))}});
document.addEventListener('keydown',ev=>{const el=ev.target;if(!el.dataset||!el.dataset.k)return;
 const dn=ev.key==='Enter'||ev.key==='ArrowDown',up=ev.key==='ArrowUp';if(!dn&&!up)return;ev.preventDefault();
 const col=[...el.closest('table').querySelectorAll('input.xi')].filter(x=>x.dataset.c===el.dataset.c);const nx=col[col.indexOf(el)+(dn?1:-1)];if(nx){nx.focus();nx.select()}});
applyZoom();
</script>"""


def page(act_id=None, company=""):
    import json
    v = None
    err = ""
    if act_id:
        try:
            v = build_view(act_id, company)
        except Exception as ex:
            err = f'<div class="card fe">Не удалось открыть акт: {e(str(ex))}</div>'
    body = err or viewer_html(v)
    script = SCRIPT % {"act": json.dumps(act_id if v else None), "company": json.dumps(v["company"] if v else "")}
    return (f"<!doctype html><meta charset='utf-8'><title>Загруженные акты</title>{CSS}"
            "<header><a href='/admin'>← на главную</a><h1>Загруженные акты</h1></header>"
            f'<div class="wrap"><aside>{tree_html(act_id, company)}</aside><section id="viewer">{body}</section></div>{script}')


# ------------------------------------------------------------------ адреса
def _guard(request: Request):
    return request.headers.get("x-helper") == "1"


@router.get("/acts", response_class=HTMLResponse)
def acts_page(act: int = 0, company: str = ""):
    return page(act or None, company)


@router.get("/act/{act_id}")
def old_act_link(act_id: int):
    return RedirectResponse(f"/acts?act={act_id}", status_code=303)


@router.get("/acts/{act_id}/download")
def download(act_id: int, company: str = ""):
    v = build_view(act_id, company)
    if v is None:
        return JSONResponse({"error": "Акт не найден"}, status_code=404)
    data = ae.render(v["act"], mark=True)
    base = (v["raw"]["filename"] or "акт").rsplit(".", 1)[0]
    name = f"{base} — по шаблону {fdate(v['raw']['date'])}.xlsx"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(name)})


def _answer(view, err):
    if err:
        return JSONResponse({"error": err}, status_code=400)
    return JSONResponse({"ok": True, "html": viewer_html(view)})


@router.post("/acts/api/{act_id}/cell")
async def api_cell(act_id: int, request: Request):
    if not _guard(request):
        return JSONResponse({"error": "Запрос не принят"}, status_code=403)
    b = await request.json()
    value = b.get("value")
    return _answer(*edit_cell(act_id, str(b.get("company") or ""), b.get("owner"), str(b.get("row") or ""), b.get("field"),
                              None if value is None or str(value).strip() == "" else value))


@router.post("/acts/api/{act_id}/revert")
async def api_revert(act_id: int, request: Request):
    if not _guard(request):
        return JSONResponse({"error": "Запрос не принят"}, status_code=403)
    b = await request.json()
    return _answer(*revert(act_id, str(b.get("company") or ""), b.get("key") or None))
