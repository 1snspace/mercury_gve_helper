"""Мягкие проверки акта при загрузке. Только замечания: загрузку в базу они никогда не останавливают."""
import openpyxl

TOTAL = "__total__"
HIGH_FREEZE_PCT = 10.0      # выморозка выше — повод посмотреть (у мелких позиций вроде «финноз» бывает и больше)
MIN_WEIGHT_KG = 20.0        # мелкие позиции в проверке выморозки не участвуют


def _uncached_formulas(path, canon):
    """Строки акта, где формула есть, а сохранённого значения нет (файл не пересохранён в Excel)."""
    wf = openpyxl.load_workbook(path, data_only=False)
    wv = openpyxl.load_workbook(path, data_only=True)
    bad = {}
    for ws in wf.worksheets:
        if ws.title not in wv.sheetnames:
            continue
        wsv = wv[ws.title]
        for r in range(1, min(ws.max_row, 150) + 1):
            label = ws.cell(r, 2).value
            name = canon(label) if label else None
            if not name:
                continue
            for c in range(4, min(ws.max_column, 45) + 1):
                v = ws.cell(r, c).value
                if isinstance(v, str) and v.startswith("=") and wsv.cell(r, c).value is None:
                    bad.setdefault(name, set()).add(ws.title)
    return bad


def soft_notes(path, scopes, canon):
    """Список замечаний (строки). Любая ошибка внутри не мешает загрузке: вызывающий код её игнорирует."""
    out = []
    try:
        bad = _uncached_formulas(path, canon)
        if bad:
            names = ", ".join(sorted(bad)[:6]) + (" и др." if len(bad) > 6 else "")
            out.append("⚠ В файле есть формулы без сохранённых значений (" + names + "): программа читает их как пустые. "
                       "Откройте файл в Excel, дождитесь пересчёта, сохраните и загрузите снова, если цифры выглядят неверно")
    except Exception:
        pass
    for key, sc in scopes.items():
        if key == TOTAL or key.startswith(TOTAL + ":"):
            continue
        rows = sc.get("rows") or {}
        who = sc.get("label") or sc.get("title") or key
        has_d = any((v or {}).get("w_d") for v in rows.values())
        has_f = any((v or {}).get("w_f") for v in rows.values())
        if has_d and not has_f:
            out.append(f"⚠ {who}: есть парной вес, но нет замороженного — при заморозке объёмы по этому владельцу будут пустыми")
            continue
        odd = []
        for name, v in rows.items():
            wd, wf = (v or {}).get("w_d"), (v or {}).get("w_f")
            if not wd or wf is None or wd < MIN_WEIGHT_KG:
                continue
            pct = (wd - wf) / wd * 100
            if wf > wd + 1e-9:
                odd.append(f"{name}: замороженный {wf:g} больше парного {wd:g}")
            elif pct > HIGH_FREEZE_PCT:
                odd.append(f"{name}: выморозка {pct:.1f}%")
        if odd:
            out.append(f"ℹ {who}: необычная выморозка — " + "; ".join(odd[:5]) + (" и др." if len(odd) > 5 else "")
                       + ". Акт загружен как есть")
    return out
