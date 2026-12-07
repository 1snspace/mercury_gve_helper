import pathlib, re
p = pathlib.Path("app/act_parser.py")
s = p.read_text(encoding="utf-8")

helpers = '''

def _fmt_decimals(fmt):
    """Сколько знаков после запятой показывает формат ячейки (None - общий формат)."""
    f = (fmt or "General").split(";")[0]
    m = re.search(r"0[.,](0+)", f)
    if m:
        return len(m.group(1))
    return 0 if re.fullmatch(r"[#,\\s]*0", f) else None


def _cnum(cell):
    """Число из ячейки без хвостов формул: 3.0666666 -> 3.07, -1.4e-16 -> 0."""
    x = _num(cell.value)
    if x is None or not isinstance(cell.value, (int, float)) or isinstance(cell.value, bool):
        return x
    d = _fmt_decimals(cell.number_format)
    r = round(x, 3 if d is None else max(d, 2))
    return r + 0.0


def _canon(label):'''
assert s.count("\n\ndef _canon(label):") == 1
s = s.replace("\n\ndef _canon(label):", helpers, 1)
n_before = s.count("_num(ws.cell(r, c).value)")
s = s.replace("_num(ws.cell(r, c).value)", "_cnum(ws.cell(r, c))")
assert n_before == 3, n_before
p.write_text(s, encoding="utf-8")
print("готово, замен:", n_before)
