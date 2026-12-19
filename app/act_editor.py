"""Редактор актов: приведение акта к единому шаблону, проверка, предложение исправлений, выгрузка xlsx.

Черновик акта хранится в SQLite (таблица act_drafts). Фактические значения никогда не
перезаписываются автоматически: «предложить исправления» заполняет только пустые и
отрицательные ячейки и помечает их как расчётные.
"""
import copy
import datetime
import io
import json
import os
import sqlite3

import openpyxl
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter as CL
from openpyxl.workbook.properties import CalcProperties

from .rules import get
from .act_parser import parse_act, TOTAL, TOL, _short_name
from . import act_store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_ANTIPAUTA = os.path.join(ROOT, "templates", "shablon_aktov_antipauta.xlsx")   # Антипаюта, Гыда
TEMPLATE_TAZOVSKY = os.path.join(ROOT, "templates", "shablon_aktov_tazovsky.xlsx")     # без обрези, клапана и калтыка
TEMPLATE_GYDA = os.path.join(ROOT, "templates", "shablon_aktov_gyda.xlsx")
TEMPLATES = {"antipauta": TEMPLATE_ANTIPAUTA, "tazovsky": TEMPLATE_TAZOVSKY, "gyda": TEMPLATE_GYDA}
POINT_PLACE = {"tazovsky": "п.Тазовский", "antipauta": "с.Антипаюта", "gyda": "с.Гыда"}
FIELDS = ("qty_d", "w_d", "w_f")

N_OVAL, N_ADULT, N_CALF = "Оленина, овал", "Оленина, 1 категория (взр)", "Оленина, 1 категория (телята)"
N_FIN, N_PROV, N_UTIL = "Оленина, ФИННОЗ", "Оленина, ПРОВАРКА", "Оленина, УТИЛЬ"
N_ALL = "Северный олень (всего)"
N_HEAD, N_SKIN, N_OVOD = "Головы", "Шкуры, овал «»", "Шкуры подкожный овод"
N_CAMUS, N_HOOF, N_WASTE = "Камус", "Копыта", "Биоотходы, кишки"
EDIBLE = ["Язык", "Сердце", "Печень", "Почки"]
EDIBLE_COMMON = EDIBLE + ["Сердечный клапан", "Калтык"]
NONFOOD = ["Язык финноз", "Сердце финноз", "Печень финноз", "Почки финноз"]

OTHER_ROWS = ("head", "skin", "ovod", "hooves", "waste")   # прочая продукция: головы, шкуры, овод, копыта, биоотходы
_ANTI = {r: {"adult": w, "calf": None, "pct": 3.0} for r, w in zip(OTHER_ROWS, (5.2, 7.5, 7.8, 0.23, 10.2))}
_TAZ = {r: {"adult": w, "calf": None, "pct": 2.5} for r, w in zip(OTHER_ROWS, (5.2, 7.8, 7.8, 0.5, 12.6))}
DEFAULTS = {
    "camus_per_head": 4, "round_digits": 1, "k_default": 2.5, "owner_max": 15, "owner_high": 10, "tolerance": None,
    # выморозка мяса и субпродуктов по итогу дня, %
    "k": {"antipauta": {"meat": 3, "sub": 3}, "tazovsky": {"meat": 4, "sub": 4}, "gyda": {"meat": 4, "sub": 4}},
    # прочая продукция: парной вес на единицу (взрослый / телёнок) и выморозка от парного, %
    "other": {"antipauta": copy.deepcopy(_ANTI), "tazovsky": copy.deepcopy(_TAZ), "gyda": copy.deepcopy(_TAZ)},
}


def _f(x, default=None):
    if x is None or x == "":
        return default
    try:
        return float(str(x).replace(",", ".").replace(" ", ""))
    except ValueError:
        return default


def settings():
    """Все расчётные настройки берутся из rules.json (раздел act_editor); пустое поле = значение по умолчанию."""
    s = copy.deepcopy(DEFAULTS)
    cfg = get("act_editor", {}) or {}
    for key in ("camus_per_head", "round_digits", "k_default", "owner_max", "owner_high", "tolerance"):
        s[key] = _f(cfg.get(key), s[key])
    for point, groups in (cfg.get("k") or {}).items():
        for g in ("meat", "sub"):
            v = _f((groups or {}).get(g))
            if v is not None:
                s["k"].setdefault(point, {})[g] = v
    for point, rows in (cfg.get("other") or {}).items():
        for r in OTHER_ROWS:
            for fld in ("adult", "calf", "pct"):
                v = _f(((rows or {}).get(r) or {}).get(fld))
                if v is not None:
                    s["other"].setdefault(point, {}).setdefault(r, {})[fld] = v
    if s["tolerance"] is None:
        s["tolerance"] = _f(get("freeze_tolerance"), 1.0)
    s["round_digits"] = int(s["round_digits"])
    return s


def k_for(s, point, group):
    """Норма выморозки мяса/субпродуктов по итогу дня, %."""
    v = _f(((s["k"].get(point) or {}).get(group)))
    return v if v is not None else s["k_default"]


# ---------------------------------------------------------------- структура шаблона
def variant_of(point):
    """Единая раскладка для всех убойников; у Тазовского в шаблоне нет обрези, сердечного клапана и калтыка."""
    return point if point in ("tazovsky", "gyda") else "antipauta"


def antipauta_spec():
    spec = []

    def add(name, src, kind, group=None, label=None, unit=None, children=None):
        spec.append({"name": name, "src": src, "kind": kind, "group": group, "label": label,
                     "unit": unit, "children": children or []})

    add(N_ALL, 7, "total", children=[N_OVAL, N_FIN, N_PROV, N_UTIL])
    for i, s in enumerate((8, 9, 10, 11)):
        add(f"__plain{i}", s, "plain")
    add(N_OVAL, 12, "sum", children=[N_ADULT, N_CALF])
    for n, s in ((N_ADULT, 13), (N_CALF, 14), (N_FIN, 15), (N_PROV, 16), (N_UTIL, 17)):
        add(n, s, "leaf", "meat")
    add("Мясо обрезь", 18, "leaf", "meat", label="Мясо обрезь", unit="Кг")
    add("__sub", 19, "sum", children=EDIBLE_COMMON)
    styles = {"Язык": 20, "Сердце": 21, "Печень": 22, "Почки": 23,
              "Сердечный клапан": 24, "Калтык": 25}
    for n in EDIBLE_COMMON:
        add(n, styles[n], "leaf", "sub", label=n if n in ("Сердечный клапан", "Калтык") else None,
            unit="Кг" if n in ("Сердечный клапан", "Калтык") else None)
    add("__nonfood", 26, "sum", children=NONFOOD)
    for n, s in zip(NONFOOD, (27, 28, 29, 30)):
        add(n, s, "leaf", "sub", label=n, unit="Кг")
    add("__other", 31, "sum", children=[N_HEAD, N_SKIN, N_OVOD, N_HOOF, N_WASTE])
    add(N_HEAD, 32, "leaf", "head")
    add(N_SKIN, 33, "leaf", "skin")
    add(N_OVOD, 34, "leaf", "skin")
    add(N_CAMUS, 35, "count", "camus")
    add(N_HOOF, 36, "leaf", "hooves")
    add(N_WASTE, 37, "leaf", "waste")
    return spec

TAZOVSKY_SKIP = ("Мясо обрезь", "Сердечный клапан", "Калтык")


def row_spec(variant):
    spec = antipauta_spec()
    if variant != "tazovsky":
        return spec
    gone = sorted(sp["src"] for sp in spec if sp["name"] in TAZOVSKY_SKIP)
    out = []
    for sp in spec:
        if sp["name"] in TAZOVSKY_SKIP:
            continue
        sp = dict(sp)
        sp["src"] = sp["src"] - sum(1 for g in gone if g < sp["src"])
        sp["children"] = [c for c in sp["children"] if c not in TAZOVSKY_SKIP]
        out.append(sp)
    return out


def data_rows(variant):
    return [r for r in row_spec(variant) if r["kind"] in ("leaf", "count")]


# ---------------------------------------------------------------- модель
def _num(v):
    return None if v is None else float(v)


def blank_owner(name, label=None, owner_type=""):
    return {"name": name, "label": label or _short_name(name), "owner_type": owner_type, "rows": {}}


def from_parsed(parsed, filename=""):
    owners = []
    totals_f = {}
    for key, sc in parsed["scopes"].items():
        if key == TOTAL or key.startswith(TOTAL + ":"):
            if not totals_f:
                totals_f = {n: v.get("w_f") for n, v in (sc.get("rows") or {}).items() if v and v.get("w_f")}
            continue
        o = blank_owner(sc.get("full_name") or sc.get("title") or key, sc.get("label"), sc.get("owner_type", ""))
        o["rows"] = {n: {k: _num(v.get(k)) for k in ("qty_d", "w_d", "qty_f", "w_f")}
                     for n, v in (sc.get("rows") or {}).items() if v}
        owners.append(o)
    notes = list(parsed.get("notes") or [])
    if not owners:
        tot = next((sc for k, sc in parsed["scopes"].items() if k == TOTAL or k.startswith(TOTAL + ":")), None)
        if tot:
            o = blank_owner("Все владельцы", "Все владельцы")
            o["rows"] = {n: {k: _num(v.get(k)) for k in ("qty_d", "w_d", "qty_f", "w_f")}
                         for n, v in tot["rows"].items() if v}
            owners.append(o)
            totals_f = {}
            notes.append("В акте нет разбивки по владельцам: все данные помещены в одного владельца «Все владельцы»")
    return {"point": parsed["point"], "date": parsed["date"], "number": parsed.get("number", ""),
            "filename": filename, "owners": owners, "status": {}, "snapshot": None, "notes": notes,
            "totals_f": totals_f}


def _sum(vals):
    xs = [v for v in vals if v is not None]
    return round(sum(xs), 3) if xs else None


def derived(rows):
    """Строки-суммы (овал, всего) по составляющим; если составляющих нет, берём исходные значения."""
    out = {}
    for f in ("qty_d", "w_d", "w_f"):
        g = lambda n: (rows.get(n) or {}).get(f)
        oval = _sum([g(N_ADULT), g(N_CALF)])
        if oval is None:
            oval = g(N_OVAL)
        total = _sum([oval, g(N_FIN), g(N_PROV), g(N_UTIL)])
        if total is None:
            total = g(N_ALL)
        out.setdefault(N_OVAL, {})[f] = oval
        out.setdefault(N_ALL, {})[f] = total
    return out


def heads(rows):
    d = derived(rows)
    h = d[N_ALL]["qty_d"]
    return h if h else None


def _is_int(v):
    return v is not None and abs(v - round(v)) < 1e-6


# ---------------------------------------------------------------- проверка
def validate(act):
    s = settings()
    tol = s["tolerance"]
    camus_per = s["camus_per_head"]
    issues = []
    spec = data_rows(variant_of(act["point"]))

    def add(i, row, field, level, code, msg):
        issues.append({"owner": i, "row": row, "field": field, "level": level, "code": code, "message": msg})

    for i, o in enumerate(act["owners"]):
        rows = o["rows"]
        name = o["label"]
        if not any((v.get("qty_d") or v.get("w_d") or v.get("w_f")) for v in rows.values()):
            add(i, None, None, "warn", "empty_owner", f"{name}: нет данных")
            continue
        for sp in spec:
            n, grp = sp["name"], sp["group"]
            v = rows.get(n) or {}
            q, wd, wf, qf = v.get("qty_d"), v.get("w_d"), v.get("w_f"), v.get("qty_f")
            for fld, val in (("qty_d", q), ("w_d", wd), ("w_f", wf)):
                if val is not None and val < 0:
                    add(i, n, fld, "error", "negative", f"{name}, «{n}»: отрицательное значение {val:g}")
            if q is not None and q > 0 and grp in ("meat", "head", "skin", "camus") and not _is_int(q):
                add(i, n, "qty_d", "error", "qty_not_int", f"{name}, «{n}»: количество {q:g} не целое число")
            if grp == "camus":
                continue
            if wd and wf is not None and wf > wd + 1e-9:
                add(i, n, "w_f", "error", "frozen_gt_dressed",
                    f"{name}, «{n}»: замороженный вес {wf:g} больше парного {wd:g}")
            elif wd and wd > 0 and wf and wf > 0 and grp in ("meat", "sub"):
                pct = (wd - wf) / wd * 100
                if pct > s["owner_max"]:
                    add(i, n, "w_f", "error", "freeze_owner_max",
                        f"{name}, «{n}»: выморозка {pct:.2f}% больше {s['owner_max']:g}%")
                elif pct > s["owner_high"]:
                    add(i, n, "w_f", "warn", "freeze_owner_high",
                        f"{name}, «{n}»: выморозка {pct:.2f}% больше {s['owner_high']:g}%")
            if wd and (wf is None or wf == 0) and grp not in ("meat", "sub"):
                add(i, n, "w_f", "warn", "no_frozen", f"{name}, «{n}»: нет замороженного веса")
            if wf and (wd is None or wd == 0):
                add(i, n, "w_d", "warn", "no_dressed", f"{name}, «{n}»: нет парного веса")
            if grp == "meat" and q and qf is not None and abs(q - qf) > 0.5:
                add(i, n, "qty_d", "warn", "qty_mismatch",
                    f"{name}, «{n}»: количество парной {q:g}, замороженной {qf:g}. В шаблоне одно количество на владельца")
        d = derived(rows)
        for fld, label in (("qty_d", "количество"), ("w_d", "парной вес"), ("w_f", "замороженный вес")):
            src = (rows.get(N_OVAL) or {}).get(fld)
            calc = _sum([(rows.get(N_ADULT) or {}).get(fld), (rows.get(N_CALF) or {}).get(fld)])
            if src is not None and calc is not None and abs(src - calc) > TOL + 1e-9:
                add(i, N_OVAL, fld, "warn", "sum_oval",
                    f"{name}: «овал» ({label}) {src:g} не равен взрослые + телята {calc:g}")
            src = (rows.get(N_ALL) or {}).get(fld)
            comp = _sum([d[N_OVAL][fld], (rows.get(N_FIN) or {}).get(fld), (rows.get(N_PROV) or {}).get(fld),
                         (rows.get(N_UTIL) or {}).get(fld)])
            if src is not None and comp is not None and abs(src - comp) > TOL + 1e-9:
                add(i, N_ALL, fld, "warn", "sum_all",
                    f"{name}: «всего» ({label}) {src:g} не равно сумме категорий {comp:g}")
        h = heads(rows)
        hq = (rows.get(N_HEAD) or {}).get("qty_d")
        if h and hq and abs(h - hq) > 0.5:
            add(i, N_HEAD, "qty_d", "warn", "heads_count", f"{name}: голов {hq:g}, а туш {h:g}")
        cq = (rows.get(N_CAMUS) or {}).get("qty_d")
        if h and cq and abs(cq - h * camus_per) > 0.5:
            add(i, N_CAMUS, "qty_d", "warn", "camus_count",
                f"{name}: камуса {cq:g}, по норме {camus_per:g} на голову ожидается {h * camus_per:g}")
        sq = _sum([(rows.get(N_SKIN) or {}).get("qty_d"), (rows.get(N_OVOD) or {}).get("qty_d")])
        if h and sq and abs(sq - h) > 0.5:
            add(i, N_SKIN, "qty_d", "warn", "skins_count", f"{name}: шкур {sq:g}, туш {h:g}")
    totals = act.get("totals_f") or {}
    for sp in spec:
        if sp["group"] not in ("meat", "sub"):
            continue
        n = sp["name"]
        wd = sum(((o["rows"].get(n) or {}).get("w_d") or 0) for o in act["owners"])
        if wd <= 0:
            continue
        tf = _f(totals.get(n))
        if not tf:
            if any(((o["rows"].get(n) or {}).get("w_d") or 0) > 0 and not ((o["rows"].get(n) or {}).get("w_f") or 0)
                   for o in act["owners"]):
                add("T", n, "w_f", "warn", "no_total_f", f"«{n}»: не указан общий замороженный вес за день")
        elif tf > wd:
            add("T", n, "w_f", "error", "total_gt_dressed",
                f"«{n}»: общий замороженный вес {tf:g} больше парного {wd:g}")
        else:
            pct = (wd - tf) / wd * 100
            kc = k_for(s, act["point"], sp["group"])
            if pct < kc - tol or pct > kc + tol:
                add("T", n, "w_f", "error", "total_freeze_range",
                    f"«{n}»: выморозка за день {pct:.2f}%, норма {kc:g}% ± {tol:g} п.п.")
    return issues


# ---------------------------------------------------------------- предложение исправлений
def suggest(act):
    """Заполняет только пустые, нулевые и отрицательные ячейки. Положительные значения не трогает."""
    s = settings()
    dg = s["round_digits"]
    point = act["point"]
    changes, notes = [], []
    act["snapshot"] = {"owners": copy.deepcopy([o["rows"] for o in act["owners"]]), "status": dict(act["status"])}
    apply_totals(act)

    # 1. замороженный вес, указанный только в ИТОГО: делим между владельцами пропорционально парному
    for name, total in (act.get("totals_f") or {}).items():
        if name in (N_OVAL, N_ALL) or not total or total <= 0:
            continue
        idx = [i for i, o in enumerate(act["owners"]) if ((o["rows"].get(name) or {}).get("w_d") or 0) > 0]
        missing = [i for i in idx if not ((act["owners"][i]["rows"][name].get("w_f") or 0) > 0)]
        if not missing:
            continue
        rest = total - sum((act["owners"][i]["rows"][name].get("w_f") or 0) for i in idx if i not in missing)
        base = sum(act["owners"][i]["rows"][name]["w_d"] for i in missing)
        if rest <= 0 or base <= 0:
            continue
        for i in missing:
            r = act["owners"][i]["rows"][name]
            old = r.get("w_f")
            r["w_f"] = round(rest * r["w_d"] / base, dg)
            act["status"][f"{i}|{name}|w_f"] = "calc"
            changes.append({"owner": i, "row": name, "field": "w_f", "old": old, "new": r["w_f"],
                            "reason": "доля от замороженного веса в ИТОГО, пропорционально парному"})

    for i, o in enumerate(act["owners"]):
        rows = o["rows"]
        name = o["label"]

        def cur(n, f):
            v = (rows.get(n) or {}).get(f)
            return v if v is not None and v > 0 else None

        def put(n, f, val, reason, force=False):
            if val is None or val <= 0:
                return None
            old = (rows.get(n) or {}).get(f)
            if old is not None and old > 0 and not force:
                return None
            val = round(val, dg) if f != "qty_d" else int(round(val))
            rows.setdefault(n, {"qty_d": None, "w_d": None, "qty_f": None, "w_f": None})[f] = val
            act["status"][f"{i}|{n}|{f}"] = "calc"
            changes.append({"owner": i, "row": n, "field": f, "old": old, "new": val, "reason": reason})
            return val

        for n, v in rows.items():
            for f in ("qty_d", "w_d", "w_f"):
                if v.get(f) is not None and v[f] < 0:
                    changes.append({"owner": i, "row": n, "field": f, "old": v[f], "new": None,
                                    "reason": "отрицательное значение убрано"})
                    v[f] = None
        H = heads(rows)
        if not H:
            notes.append(f"{name}: нет количества туш, прочая продукция не рассчитана")
            continue
        if not _is_int(H):
            notes.append(f"{name}: количество туш {H:g} не целое, прочая продукция не рассчитана")
            continue
        calves = cur(N_CALF, "qty_d") or 0
        adults = max(H - calves, 0)
        put(N_CAMUS, "qty_d", H * s["camus_per_head"], f"{s['camus_per_head']:g} на голову")
        put(N_HEAD, "qty_d", H, "по числу туш")
        ovod = cur(N_OVOD, "qty_d") or 0
        put(N_SKIN, "qty_d", H - ovod, "головы минус шкуры с оводом")

        norms = s["other"].get(point) or {}
        row_key = {N_HEAD: "head", N_SKIN: "skin", N_OVOD: "ovod", N_HOOF: "hooves", N_WASTE: "waste"}

        def unit_weights(key):
            n = norms.get(key) or {}
            a = n.get("adult")
            if a is None:
                return None
            c = n.get("calf")
            return a, (a if c is None else c)

        def dressed_and_frozen(row):
            key = row_key[row]
            w = unit_weights(key)
            if w is None:
                if not cur(row, "w_d"):
                    notes.append(f"{name}: «{row}» не рассчитано: в Правилах не задан вес на единицу")
                return
            a, c = w
            avg = (adults * a + calves * c) / H           # средний вес на тушу с учётом телят
            wd = None
            if row == N_HEAD:
                wd = adults * a + calves * c
            elif row in (N_SKIN, N_OVOD):
                qty = cur(row, "qty_d")
                wd = qty * avg if qty else None
            elif row == N_HOOF:
                camus = cur(N_CAMUS, "qty_d")
                wd = camus * avg if camus else None
            elif row == N_WASTE:
                wd = adults * a + calves * c
            if wd and not cur(row, "w_d"):
                put(row, "w_d", wd, "по Правилам: вес на единицу")
            pct = (norms.get(key) or {}).get("pct")
            if pct is not None and cur(row, "w_d") and not cur(row, "w_f"):
                put(row, "w_f", cur(row, "w_d") * (1 - pct / 100), f"парной × (1 − {pct:g}%)")

        for r in (N_HEAD, N_SKIN, N_OVOD, N_HOOF, N_WASTE):
            dressed_and_frozen(r)
    return {"changes": changes, "notes": notes}

def spread(total, weights, nd=2):
    """Делит total между weights пропорционально. Сумма долей ровно равна total:
    остатки от округления получают те, у кого дробная часть больше (метод наибольших остатков)."""
    unit = 10 ** nd
    units = int(round(total * unit))
    s = sum(weights)
    if units <= 0 or s <= 0:
        return [None] * len(weights)
    raw = [units * w / s for w in weights]
    parts = [int(x) for x in raw]
    left = units - sum(parts)
    order = sorted(range(len(weights)), key=lambda i: raw[i] - parts[i], reverse=True)
    for i in order[:left]:
        parts[i] += 1
    return [p / unit for p in parts]


def apply_totals(act):
    """Общий замороженный вес за день (колонка ИТОГО) раскладывается по убойщикам
    пропорционально их парному весу. Возвращает True, если что-то изменилось."""
    changed = False
    for sp in data_rows(variant_of(act["point"])):
        if sp["group"] not in ("meat", "sub"):
            continue
        name = sp["name"]
        total = _f((act.get("totals_f") or {}).get(name))
        idx = [i for i, o in enumerate(act["owners"]) if ((o["rows"].get(name) or {}).get("w_d") or 0) > 0]
        if not total or total <= 0 or not idx:
            continue
        parts = spread(total, [act["owners"][i]["rows"][name]["w_d"] for i in idx])
        for i, part in zip(idx, parts):
            row = act["owners"][i]["rows"][name]
            if row.get("w_f") != part:
                row["w_f"] = part
                changed = True
            act["status"][f"{i}|{name}|w_f"] = "dist"
    return changed


def set_total_f(act, row, value):
    """Записывает общий замороженный вес по строке и сразу раскладывает его по убойщикам."""
    v = _f(value)
    totals = act.setdefault("totals_f", {})
    if v is None or v <= 0:
        totals.pop(row, None)
        act["status"].pop(f"T|{row}|w_f", None)
        for i, o in enumerate(act["owners"]):
            if act["status"].get(f"{i}|{row}|w_f") == "dist":
                (o["rows"].get(row) or {})["w_f"] = None
                act["status"].pop(f"{i}|{row}|w_f", None)
    else:
        totals[row] = v
        act["status"][f"T|{row}|w_f"] = "manual"
    apply_totals(act)

def undo_suggest(act):
    snap = act.get("snapshot")
    if not snap:
        return False
    for o, rows in zip(act["owners"], snap["owners"]):
        o["rows"] = rows
    act["status"] = snap["status"]
    act["snapshot"] = None
    return True


def set_cell(act, owner, row, field, value):
    o = act["owners"][owner]
    r = o["rows"].setdefault(row, {"qty_d": None, "w_d": None, "qty_f": None, "w_f": None})
    r[field] = _f(value)
    act["status"][f"{owner}|{row}|{field}"] = "manual"


# ---------------------------------------------------------------- в базу актов
def to_parsed(act):
    scopes, names = {}, []
    for o in act["owners"]:
        rows = {n: {"qty_d": v.get("qty_d"), "w_d": v.get("w_d"), "qty_f": v.get("qty_f"), "w_f": v.get("w_f")}
                for n, v in o["rows"].items()}
        for n, v in derived(o["rows"]).items():
            rows[n] = {"qty_d": v["qty_d"], "w_d": v["w_d"], "qty_f": (rows.get(n) or {}).get("qty_f"), "w_f": v["w_f"]}
        key = o["name"] if o["name"] not in scopes else f"{o['name']} ({len(scopes)})"
        scopes[key] = {"label": o["label"], "owner_type": o.get("owner_type", ""), "rows": rows,
                       "title": o["name"], "full_name": o["name"]}
        names.append(o["name"])
    if len(scopes) > 1:
        tot = {}
        all_names = {n for sc in scopes.values() for n in sc["rows"]}
        for n in all_names:
            tot[n] = {f: _sum([sc["rows"].get(n, {}).get(f) for sc in scopes.values()])
                      for f in ("qty_d", "w_d", "qty_f", "w_f")}
        scopes = {TOTAL: {"label": "", "owner_type": "", "rows": tot, "title": "Все владельцы"}, **scopes}
    notes = list(act.get("notes") or [])
    calc = sum(1 for v in act["status"].values() if v == "calc")
    man = sum(1 for v in act["status"].values() if v == "manual")
    if calc or man:
        notes.append(f"Часть значений изменена в редакторе: расчётных {calc}, исправленных вручную {man}")
    return {"point": act["point"], "date": act["date"], "number": act.get("number", ""), "owners": names,
            "scopes": scopes, "default_scope": TOTAL if TOTAL in scopes else next(iter(scopes)),
            "notes": notes, "fingerprint": "|".join(sorted(scopes))}


# ---------------------------------------------------------------- выгрузка по шаблону
FILL = {"calc": PatternFill("solid", fgColor="FFF2CC"), "manual": PatternFill("solid", fgColor="FCE4D6")}
FOOTNOTE = ("Выделенные значения получены расчётом по нормам и подлежат уточнению "
            "по результатам фактического взвешивания")


def split_sheets(n, per=2):
    if n <= 0:
        return [0]
    return [per] * (n // per) + ([n % per] if n % per else [])


def render(act, mark=True):
    variant = variant_of(act["point"])
    spec = row_spec(variant)
    path = TEMPLATES[variant]
    wb = openpyxl.load_workbook(path)
    src = wb.active
    for extra in wb.worksheets[1:]:
        wb.remove(extra)
    src.title = "__шаблон"
    owners = act["owners"]
    per = 2
    sizes = split_sheets(len(owners), per)
    names = [f"Лист{i + 1}" for i in range(len(sizes))]
    rowno = {sp["name"]: 7 + i for i, sp in enumerate(spec)}
    body_end = 6 + len(spec)
    has_marks = mark and any(v in ("calc", "manual") for v in act["status"].values())
    owner_base = [sum(sizes[:i]) for i in range(len(sizes))]
    dt = datetime.date.fromisoformat(act["date"])
    ncols = 41

    def terms(rn, which, cur_idx, last):
        out = []
        for si, k in enumerate(sizes):
            if not last and si != cur_idx:
                continue
            for j in range(k):
                ref = f"{CL(4 + 3 * j + which)}{rn}"
                out.append(ref if si == cur_idx else f"'{names[si]}'!{ref}")
        return out

    for si, k in enumerate(sizes):
        last = si == len(sizes) - 1
        ws = wb.copy_worksheet(src)
        ws.title = names[si]
        for rng in list(ws.merged_cells.ranges):
            if rng.min_row >= (36 if variant == "tazovsky" else 38):
                ws.unmerge_cells(str(rng))
        for r in range(7, 80):
            for c in range(1, ncols + 1):
                cell = ws.cell(r, c)
                cell.value = None
                cell._style = copy.copy(src.cell(100, c)._style)
            ws.row_dimensions[r].height = None
        ws["B1"] = src["B1"].value
        ws["B2"] = POINT_PLACE.get(act["point"], "")
        ws["B3"] = f"Сводный акт приема передачи продукции на склад № {act.get('number') or ''}".rstrip()
        slots, tcol = 8, 28
        for j in range(slots):
            ws.cell(4, 4 + 3 * j).value = (owners[owner_base[si] + j]["name"] if j < k else None)
            if j >= k:
                for c in range(4 + 3 * j, 7 + 3 * j):
                    ws.column_dimensions[CL(c)].hidden = True
        ws.cell(4, tcol).value = f"ИТОГО ЗА {dt:%d.%m.%Y}" if last else "ИТОГО ПО ЛИСТУ"
        if not last:
            for c in range(tcol, tcol + 4):
                ws.column_dimensions[CL(c)].hidden = True
        for idx, sp in enumerate(spec):
            r = 7 + idx
            s_row = sp["src"]
            for c in range(1, ncols + 1):
                ws.cell(r, c)._style = copy.copy(src.cell(s_row, c)._style)
            ws.row_dimensions[r].height = src.row_dimensions[s_row].height
            kind = sp["kind"]
            label = sp["label"] or src.cell(s_row, 2).value
            unit = sp["unit"] or src.cell(s_row, 3).value
            if sp["name"] == N_ALL:
                label = src.cell(7, 2).value
            ws.cell(r, 2).value = label
            ws.cell(r, 3).value = unit
            ws.cell(r, 35).value = label
            if kind == "plain":
                continue
            child_rows = [rowno[c] for c in sp["children"]]
            for j in range(k):
                owner = owners[owner_base[si] + j]
                oi = owner_base[si] + j
                for w in range(3):
                    col = 4 + 3 * j + w
                    cell = ws.cell(r, col)
                    fld = FIELDS[w]
                    cell.number_format = "0" if w == 0 else "0.00"
                    if kind in ("total", "sum"):
                        if sp["name"] == "__other" and w == 0:
                            continue
                        cell.value = "=" + "+".join(f"{CL(col)}{cr}" for cr in child_rows) if child_rows else None
                    else:
                        if kind == "count" and w > 0:
                            continue
                        v = (owner["rows"].get(sp["name"]) or {}).get(fld)
                        if v is not None and v <= 0:
                            v = None
                        cell.value = v
                        st = act["status"].get(f"{oi}|{sp['name']}|{fld}")
                        if mark and st in FILL:
                            cell.fill = FILL[st]
            if kind in ("total", "sum"):
                for col in (28, 29, 30):
                    if sp["name"] == "__other" and col == 28:
                        continue
                    if not child_rows:
                        continue
                    ws.cell(r, col).value = "=" + "+".join(f"{CL(col)}{cr}" for cr in child_rows)
            else:
                for col, which in ((28, 0), (29, 1), (30, 2)):
                    if kind == "count" and which > 0:
                        continue
                    t = terms(r, which, si, last)
                    ws.cell(r, col).value = "=" + "+".join(t) if t else 0
            ws.cell(r, 28).number_format = "0"
            for col in (29, 30, 32, 33, 34):
                ws.cell(r, col).number_format = "0.00"
            if ws.cell(r, 30).value is not None:
                ws.cell(r, 32).value = f"=AD{r}"
                ws.cell(r, 33).value = f"=AC{r}-AD{r}"
                ws.cell(r, 34).value = f"=IFERROR(AG{r}/AC{r}*100,0)"
        foot = body_end + 2
        if has_marks and last:
            ws.cell(body_end + 1, 2).value = FOOTNOTE
        fs = 36 if variant == "tazovsky" else 39
        for off in range(0, 5):
            for c in range(1, ncols + 1):
                ws.cell(foot + off, c)._style = copy.copy(src.cell(fs + off, c)._style)
                ws.cell(foot + off, c).value = None
            ws.cell(foot + off, 2).value = src.cell(fs + off, 2).value
        if variant == "tazovsky":
            ws.cell(foot + 1, 4).value = src.cell(37, 4).value
            ws.cell(foot + 4, 4).value = src.cell(40, 4).value
    wb.remove(src)
    wb.calculation = CalcProperties(fullCalcOnLoad=True)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- хранилище черновиков
def _conn():
    c = sqlite3.connect(act_store.DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS act_drafts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, point TEXT, act_date TEXT, filename TEXT,
        uploaded_at TEXT, data TEXT)""")
    c.commit()
    return c


def _merge(acts):
    """Склеивает листы одного дня в один акт."""
    base = acts[0]
    for extra in acts[1:]:
        for o in extra["owners"]:
            same = next((x for x in base["owners"] if x["name"] == o["name"]), None)
            if same and same["rows"] == o["rows"]:
                continue
            if same:
                o["label"] = o["label"] + f" ({len(base['owners']) + 1})"
            base["owners"].append(o)
        base["notes"] += extra["notes"]
        base["totals_f"] = base.get("totals_f") or extra.get("totals_f") or {}
    return base


def create_drafts(path, filename, act_date=None, point=None):
    """Каждый лист с отдельной датой становится отдельным черновиком; листы одного дня склеиваются.
    Если дата указана вручную, весь файл считается одним днём."""
    if act_date:
        acts = [from_parsed(parse_act(path, filename or "", act_date, point or None), filename)]
        errors = []
    else:
        titles = openpyxl.load_workbook(path, read_only=True, data_only=True).sheetnames
        by_day, errors, fatal = {}, [], []
        for t in titles:
            try:
                p = parse_act(path, filename or "", None, point or None, only_sheets=[t])
            except ValueError as e:
                (errors if str(e).startswith("Не найдена шапка") else fatal).append(f"Лист «{t}»: {e}")
                continue
            by_day.setdefault((p["point"], p["date"]), []).append(from_parsed(p, filename))
        if not by_day:
            raise ValueError("; ".join(fatal + errors) or "В файле нет листов с актом")
        acts = [_merge(v) for _, v in sorted(by_day.items(), key=lambda kv: kv[0][1])]
        errors = fatal
    for a in acts:
        if not a["point"]:
            raise ValueError("Не удалось определить убойник — выберите его вручную")
    if len(acts) > 1:
        acts[0]["notes"].insert(0, f"В файле {len(acts)} дня(ей): акты разделены по датам на отдельные черновики")
    if errors:
        acts[0]["notes"] += errors
    return [save_draft(None, a) for a in acts]


def create_draft(path, filename, act_date=None, point=None):
    return create_drafts(path, filename, act_date, point)[0]


def save_draft(draft_id, act):
    data = json.dumps(act, ensure_ascii=False)
    with _conn() as c:
        if draft_id is None:
            cur = c.execute("INSERT INTO act_drafts(point,act_date,filename,uploaded_at,data) VALUES(?,?,?,?,?)",
                            (act["point"], act["date"], act.get("filename"),
                             datetime.datetime.now().strftime("%d.%m.%Y %H:%M"), data))
            return cur.lastrowid
        c.execute("UPDATE act_drafts SET data=?, point=?, act_date=? WHERE id=?",
                  (data, act["point"], act["date"], draft_id))
        return draft_id


def load_draft(draft_id):
    with _conn() as c:
        r = c.execute("SELECT * FROM act_drafts WHERE id=?", (draft_id,)).fetchone()
    return json.loads(r["data"]) if r else None


def list_drafts():
    with _conn() as c:
        rs = c.execute("SELECT * FROM act_drafts ORDER BY id DESC").fetchall()
    out = []
    for r in rs:
        act = json.loads(r["data"])
        iss = validate(act)
        out.append({"id": r["id"], "point": r["point"], "point_name": act_store.POINT_NAMES.get(r["point"], r["point"]),
                    "date": r["act_date"], "filename": r["filename"], "uploaded_at": r["uploaded_at"],
                    "owners": len(act["owners"]), "errors": sum(i["level"] == "error" for i in iss),
                    "warnings": sum(i["level"] == "warn" for i in iss)})
    return out


def delete_draft(draft_id):
    with _conn() as c:
        c.execute("DELETE FROM act_drafts WHERE id=?", (draft_id,))


def finish_draft(draft_id):
    act = load_draft(draft_id)
    if not act:
        raise ValueError("Черновик не найден")
    act_id = act_store.save_act(to_parsed(act), act.get("filename") or "")
    delete_draft(draft_id)
    return act_id
