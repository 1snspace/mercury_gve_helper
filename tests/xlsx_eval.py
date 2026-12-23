"""Мини-вычислитель формул Excel для тестов отчётов: SUM, SUMIFS, COUNTIFS и арифметика над ячейками (в том числе других листов), то есть всё, что
используют recon_report и science_report. Нужен, чтобы проверять не текст формул, а числа, которые увидит бухгалтер, без LibreOffice."""
import re

from openpyxl.utils import column_index_from_string

REF = re.compile(r"^\$?([A-Z]+)\$?(\d+)$")
TOKEN = re.compile(r"(?:'([^']+)'!|([A-Za-z0-9_]+)!)?\$?([A-Z]{1,3})\$?(\d+)")
RANGE = re.compile(r"^(?:'([^']+)'!|([A-Za-z0-9_]+)!)?\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)$")


def _split_args(s):
    out, cur, quote = [], "", False
    for ch in s:
        if ch == '"':
            quote = not quote
            cur += ch
        elif ch == "," and not quote:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


class Book:
    def __init__(self, wb):
        self.wb, self.cache = wb, {}

    def value(self, sheet, row, col):
        key = (sheet, row, col)
        if key not in self.cache:
            self.cache[key] = self._eval(sheet, self.wb[sheet].cell(row, col).value)
        return self.cache[key]

    def at(self, sheet, ref):
        m = REF.match(ref)
        return self.value(sheet, int(m.group(2)), column_index_from_string(m.group(1)))

    def _cells(self, sheet, rng):
        m = RANGE.match(rng)
        sh = m.group(1) or m.group(2) or sheet
        c1, r1, c2, r2 = column_index_from_string(m.group(3)), int(m.group(4)), column_index_from_string(m.group(5)), int(m.group(6))
        return sh, [(r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]

    def _number(self, v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0

    def _eval(self, sheet, raw):
        if not (isinstance(raw, str) and raw.startswith("=")):
            return raw
        f = raw[1:]
        m = re.match(r"^(SUMIFS|COUNTIFS|SUM)\((.*)\)$", f)
        if m:
            fn, args = m.group(1), _split_args(m.group(2))
            if fn == "SUM":
                sh, cells = self._cells(sheet, args[0])
                return sum(self._number(self.value(sh, r, c)) for r, c in cells)
            if fn == "SUMIFS":
                sum_sheet, sum_cells = self._cells(sheet, args[0])
                pairs = args[1:]
            else:
                sum_sheet, sum_cells = None, None
                pairs = args
            conds = []
            for i in range(0, len(pairs), 2):
                sh, cells = self._cells(sheet, pairs[i])
                conds.append((sh, cells, pairs[i + 1].strip().strip('"')))
            total, count = 0, 0
            for idx in range(len(conds[0][1])):
                if all(str(self.value(sh, *cells[idx]) if self.value(sh, *cells[idx]) is not None else "") == want for sh, cells, want in conds):
                    count += 1
                    if sum_cells:
                        total += self._number(self.value(sum_sheet, *sum_cells[idx]))
            return total if fn == "SUMIFS" else count
        expr = TOKEN.sub(lambda m: repr(float(self._number(self.value(m.group(1) or m.group(2) or sheet, int(m.group(4)),
                                                                       column_index_from_string(m.group(3)))))), f)
        if not re.fullmatch(r"[0-9eE+\-*/(). ]+", expr):
            raise ValueError(f"формула не поддерживается вычислителем: {raw}")
        return eval(expr, {"__builtins__": {}})     # только числа и + - * / ( ): другие символы отсечены проверкой выше


def find_row(wb, sheet, col, text, start=1):
    """Первая строка листа, где в колонке col (номер) значение начинается с text."""
    ws = wb[sheet]
    for r in range(start, ws.max_row + 1):
        v = ws.cell(r, col).value
        if isinstance(v, str) and v.startswith(text):
            return r
    raise AssertionError(f"в листе «{sheet}» нет строки «{text}» в колонке {col}")
