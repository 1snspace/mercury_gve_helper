"""Разбор сводных актов приёма-передачи продукции на склад (Антипаюта, Тазовский, Гыда; xlsx).

Акт может содержать несколько владельцев (ФИО или «Бригада №…») на одном или нескольких листах.
Для каждого владельца берутся его собственные колонки: кол-во, вес парной, вес замороженный.
Блок «ИТОГО», если он есть, доступен отдельным вариантом «Все владельцы».
Если у единственного владельца нет колонки замороженного веса, она берётся из общего блока акта.
Скрытые в файле блоки владельцев пропускаются.
"""
import re
from datetime import date, datetime
import openpyxl

CANON = [
    ("Северный олень (всего)", ["северный олень"]),
    ("Оленина, овал", ["оленина, овал"]),
    ("Оленина, 1 категория (взр)", ["оленина, 1 категория (взр"]),
    ("Оленина, 1 категория (телята)", ["оленина, 1 категория (телята"]),
    ("Оленина, ФИННОЗ", ["оленина, финноз"]),
    ("Оленина, ПРОВАРКА", ["оленина, проварка"]),
    ("Оленина, УТИЛЬ", ["оленина, утиль"]),
    ("Мясо обрезь", ["мясо обрезь"]),
    ("Язык финноз", ["язык финноз"]),
    ("Сердце финноз", ["сердце финноз"]),
    ("Печень финноз", ["печень финноз"]),
    ("Язык", ["язык"]), ("Сердце", ["сердце"]), ("Печень", ["печень"]), ("Почки", ["почки"]),
    ("Сердечный клапан", ["сердечный клапан"]), ("Калтык", ["калтык"]),
    ("Головы", ["головы"]),
    ("Шкуры подкожный овод", ["шкуры подкожный овод"]),
    ("Шкуры, овал «»", ["шкуры, овал"]),
    ("Камус", ["камус"]), ("Копыта", ["копыта"]), ("Биоотходы, кишки", ["биоотходы"]),
]
TOL = 0.05
POINTS = ("antipauta", "tazovsky", "gyda")
TOTAL = "__total__"
RANGE_RE = re.compile(r"(\d{1,2})\s*[-–—]\s*(\d{1,2})\s*[.,/]\s*\d{1,2}\s*[.,/]\s*\d{2,4}")
DATE_RE = re.compile(r"(?<!\d)(\d{1,2})\s*[.,/\-]\s*(\d{1,2})\s*[.,/\-]\s*(\d{4}|\d{2})(?!\d)")


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "").lower().replace("ё", "е")).strip()


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", ".").replace(" ", "").replace("\u00a0", ""))
    except ValueError:
        return None


def _fmt_decimals(fmt):
    """Сколько знаков после запятой показывает формат ячейки (None - общий формат)."""
    f = (fmt or "General").split(";")[0]
    m = re.search(r"0[.,](0+)", f)
    if m:
        return len(m.group(1))
    return 0 if re.fullmatch(r"[#,\s]*0", f) else None


def _cnum(cell):
    """Число из ячейки без хвостов формул: 3.0666666 -> 3.07, -1.4e-16 -> 0."""
    x = _num(cell.value)
    if x is None or not isinstance(cell.value, (int, float)) or isinstance(cell.value, bool):
        return x
    d = _fmt_decimals(cell.number_format)
    r = round(x, 3 if d is None else max(d, 2))
    return r + 0.0


def _canon(label):
    n = _norm(label)
    for name, prefixes in CANON:
        if any(n.startswith(p) for p in prefixes):
            return name
    return None


def _col_kind(text):
    t = _norm(text)
    if not t:
        return None
    if "кол-во" in t or "количество" in t:
        return "qty"
    if "морож" in t:
        return "frozen"
    if "вес" in t and "парн" in t:
        return "dressed"
    return None


def find_date(value):
    """Дата из ячейки/текста. Бросает ValueError, если указан период."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "")
    if RANGE_RE.search(text):
        raise ValueError(f"в «{text.strip()}» указан период, а не один день")
    for m in DATE_RE.finditer(text):
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        try:
            return date(y, int(m.group(2)), int(m.group(1)))
        except ValueError:
            continue
    return None


def _short_name(name):
    parts = str(name).split()
    if _norm(name).startswith("бригада"):
        return str(name).strip().capitalize()
    if len(parts) >= 2:
        return parts[0].capitalize() + " " + "".join(p[0].upper() + "." for p in parts[1:3])
    return str(name).strip()


def detect_point(text):
    t = _norm(text)
    if "гыда" in t:
        return "gyda"
    if "антипаюта" in t:
        return "antipauta"
    if "тазовск" in t:
        return "tazovsky"
    return None


def _block_cols(ws, sub, c0, c1):
    """Колонки блока: qty_d, w_d, qty_f, w_f по подписям строки «кол-во / вес»."""
    cols = {"qty_d": None, "w_d": None, "qty_f": None, "w_f": None}
    if c0 is None or c1 is None or c1 < c0:
        return cols
    seq = [(cc, _col_kind(ws.cell(sub, cc).value)) for cc in range(c0, c1 + 1)]
    seq = [(cc, k) for cc, k in seq if k]
    for cc, k in seq:
        if k == "qty" and cols["qty_d"] is None:
            cols["qty_d"] = cc
        elif k == "dressed" and cols["w_d"] is None:
            cols["w_d"] = cc
        elif k == "frozen" and cols["w_f"] is None:
            cols["w_f"] = cc
    if cols["w_f"] is not None:
        idx = next(i for i, (cc, k) in enumerate(seq) if cc == cols["w_f"])
        if idx > 0 and seq[idx - 1][1] == "qty" and seq[idx - 1][0] != cols["qty_d"]:
            cols["qty_f"] = seq[idx - 1][0]
    return cols


def _sheet_layout(ws):
    """Шапка листа: строка «Показатель», строка подписей и блоки владельцев."""
    hdr = next((r for r in range(1, 20) if _norm(ws.cell(r, 2).value) == "показатель"), None)
    if hdr is None:
        return None
    sub = next((r for r in range(hdr + 1, hdr + 4)
                if any("кол-во" in _norm(ws.cell(r, c).value) for c in range(3, ws.max_column + 1))), None)
    if sub is None:
        return None
    names = []
    for c in range(4, ws.max_column + 1):
        v = ws.cell(hdr, c).value
        if v is not None and str(v).strip():
            names.append((c, str(v).strip()))
    if not names:
        return None
    max_sub = max((cc for cc in range(3, ws.max_column + 1) if _col_kind(ws.cell(sub, cc).value)), default=3)
    blocks = []
    for i, (c, n) in enumerate(names):
        end = names[i + 1][0] - 1 if i + 1 < len(names) else max_sub
        blocks.append((c, max(end, c), n))

    def is_total(n):
        t = _norm(n)
        if t.startswith("итого") or t in ("показатель", "проверка"):
            return True
        return not re.search(r"[a-zа-я]", t)      # блок назван только датой («26,11,2026») — это общие цифры

    totals = [b for b in blocks if is_total(b[2])]
    owners = [b for b in blocks if not is_total(b[2])]
    return {"hdr": hdr, "sub": sub, "totals": totals, "owners": owners}


def _hidden_cols(ws):
    """Номера скрытых столбцов листа (с учётом сгруппированных диапазонов)."""
    hid = set()
    for key, dim in ws.column_dimensions.items():
        if dim.hidden:
            lo = dim.min or openpyxl.utils.column_index_from_string(key)
            hid.update(range(lo, (dim.max or lo) + 1))
    return hid


def _apply_frozen_fallback(scopes, notes):
    """Если у единственного владельца нет колонки замороженного веса, берём её из блока,
    где она есть (общий блок с датой или ИТОГО). При нескольких владельцах вес не делим."""
    owners = [k for k in scopes if k != TOTAL and not k.startswith(TOTAL + ":")]
    donor = next((sc for sc in scopes.values()
                  if any((v or {}).get("w_f") for v in (sc.get("rows") or {}).values())), None)
    if donor is None:
        return
    if len(owners) > 1:
        if any(not any((v or {}).get("w_f") for v in (scopes[k].get("rows") or {}).values()) for k in owners):
            notes.append("Замороженный вес указан только в итоговом блоке и не разделён по владельцам: "
                         "у владельцев он оставлен пустым")
        return
    for sc in scopes.values():
        rows = sc.get("rows") or {}
        if sc is donor or any((v or {}).get("w_f") for v in rows.values()):
            continue
        used = False
        for name, row in rows.items():
            d = donor["rows"].get(name)
            if d and d.get("w_f") is not None:
                row["w_f"] = d["w_f"]
                if row.get("qty_f") is None:
                    row["qty_f"] = d.get("qty_f")
                used = True
        if used:
            notes.append(f"{sc.get('title') or 'владелец'}: замороженный вес взят из общего блока "
                         f"«{donor.get('title') or 'ИТОГО'}»")


def parse_act(path, filename="", date_override=None, point_override=None, only_sheets=None):
    wb = openpyxl.load_workbook(path, data_only=True)
    notes = []
    sheets = []
    for ws in wb.worksheets:
        if only_sheets and ws.title not in only_sheets:
            continue
        try:
            lay = _sheet_layout(ws)
        except Exception:
            lay = None
        if lay and (lay["owners"] or lay["totals"]):
            sheets.append((ws, lay))
    if not sheets:
        raise ValueError("Не найдена шапка акта (строка «Показатель» с владельцами)")
    ws0, lay0 = sheets[0]

    head_text = " ".join(str(ws0.cell(r, c).value or "") for r in (1, 2, 3) for c in (1, 2, 3, 4))
    point = detect_point(ws0.cell(2, 2).value) or detect_point(head_text)
    if point_override in POINTS:
        point = point_override
    m = re.search(r"№\s*(\d+)", " ".join(str(ws0.cell(3, c).value or "") for c in (1, 2, 3)))
    number = m.group(1) if m else ""

    act_date = date.fromisoformat(date_override) if date_override else None
    if act_date is None:
        sources = []
        for ws, lay in sheets:
            for c0, c1, n in lay["totals"]:
                sources.append(("заголовка ИТОГО", n))
        for ws, lay in sheets:
            sources += [(f"ячейки {ws.cell(r, c).coordinate}", ws.cell(r, c).value)
                        for r in range(1, lay["sub"] + 1) for c in range(1, ws.max_column + 1)
                        if ws.cell(r, c).value is not None]
        sources += [("названия листа", ws0.title), ("имени файла", filename)]
        try:
            for src, val in sources:
                d = find_date(val)
                if d:
                    act_date = d
                    if src != "заголовка ИТОГО":
                        notes.append(f"Дата {d:%d.%m.%Y} взята из {src}")
                    break
        except ValueError as e:
            raise ValueError(f"{e}. Загрузите акт за один день или укажите дату вручную")
        if act_date is None:
            raise ValueError("в акте не найдена дата. Укажите её вручную в форме загрузки")

    scopes, owner_names = {}, []
    for ws, lay in sheets:
        sub = lay["sub"]
        hid = _hidden_cols(ws)
        own_cols = []
        for c0, c1, n in lay["owners"]:
            cols = _block_cols(ws, sub, c0, c1)
            used = [c for c in cols.values() if c]
            if used and all(c in hid for c in used):
                notes.append(f"Блок «{n}» скрыт в файле и пропущен")
                continue
            own_cols.append((n, cols))
        tot_cols = _block_cols(ws, sub, lay["totals"][0][0], lay["totals"][0][1]) if lay["totals"] else None
        recs = {n: {} for n, _ in own_cols}
        total_rows = {}
        total_title = lay["totals"][0][2] if lay["totals"] else "ИТОГО"
        day_total = not _norm(total_title).startswith("итого по листу")
        for r in range(sub + 1, ws.max_row + 1):
            label = ws.cell(r, 2).value
            if label is None:
                continue
            if _norm(label).startswith("сдал"):
                break
            name = _canon(label)
            if not name:
                continue
            for n, cols in own_cols:
                if name in recs[n]:
                    continue
                recs[n][name] = {k: (_cnum(ws.cell(r, c)) if c else None) for k, c in cols.items()}
            if tot_cols and name not in total_rows:
                def tot(key):
                    c = tot_cols.get(key)
                    return _cnum(ws.cell(r, c)) if c else None

                def own(key):
                    xs = []
                    for _, cols in own_cols:
                        c = cols.get(key)
                        if c:
                            xs.append(_cnum(ws.cell(r, c)))
                    if day_total:
                        for sc in scopes.values():
                            if "full_name" in sc:
                                xs.append((sc["rows"].get(name) or {}).get(key))
                    xs = [x for x in xs if x is not None]
                    return round(sum(xs), 3) if xs else None

                rec = {}
                for key in ("qty_d", "w_d", "qty_f", "w_f"):
                    t = tot(key)
                    o = own(key) if key in ("qty_d", "w_d", "w_f") else None
                    if t is None and o not in (None, 0):
                        rec[key] = o
                        notes.append(f"{name}: {key} в ИТОГО пусто, взята сумма по владельцам ({o:g})")
                    else:
                        rec[key] = t
                        if t is not None and o and abs(t - o) > TOL:
                            notes.append(f"{name}: {key} ИТОГО {t:g} ≠ сумма по владельцам {o:g}")
                total_rows[name] = rec
        title = total_title
        if total_rows and day_total \
                and not any(sc["rows"] == total_rows for sc in scopes.values()):
            first = TOTAL not in scopes
            key = TOTAL if first else f"{TOTAL}:{ws.title}"
            scopes[key] = {"label": "", "owner_type": "", "rows": total_rows,
                           "title": ("Все владельцы (" + title + ")") if first else f"Итого, лист «{ws.title}»"}
        for n, rows in recs.items():
            active = any((v.get("qty_d") or v.get("w_d") or v.get("qty_f") or v.get("w_f"))
                         for v in rows.values() if v)
            if not active:
                continue
            if any(sc.get("full_name") == n and sc["rows"] == rows for sc in scopes.values()):
                continue   # лист-дубликат
            dup = n in scopes
            key = f"{n} ({ws.title})" if dup else n
            otype = ""
            if point == "tazovsky":
                otype = "spk" if _norm(n).startswith("бригада") else "private"
            scopes[key] = {"label": _short_name(n) + (f" (лист {ws.title})" if dup else ""),
                           "owner_type": otype, "rows": rows, "title": n, "full_name": n}
            owner_names.append(n)

    _apply_frozen_fallback(scopes, notes)
    if not scopes:
        raise ValueError("В акте не найдено ни одного владельца с данными")
    try:                                    # мягкие замечания: показываются первыми и никогда не мешают загрузке
        from . import act_checks
        notes[:0] = act_checks.soft_notes(path, scopes, _canon)
    except Exception:
        pass
    default = TOTAL if TOTAL in scopes else next(iter(scopes))
    return {"point": point, "date": act_date.isoformat(), "number": number, "owners": owner_names,
            "scopes": scopes, "default_scope": default, "notes": notes,
            "fingerprint": "|".join(sorted(scopes))}
