"""Страница «Дни» режима ГВЭ: по дням, убойникам и хозяйствам — какая продукция записана в актах.

Только чтение: данные берутся из dashboard.collect(), акты и база не меняются.
"""
import html

from . import dashboard
from .dashboard import NOT_PRODUCT, POINTS

e = html.escape
NAMES = {"tazovsky": "Тазовский", "antipauta": "Антипаюта", "gyda": "Гыда"}
STYLE = ("<style>body{font:15px Arial;margin:24px;max-width:1000px}table{border-collapse:collapse;margin-bottom:8px}"
         "td,th{border:1px solid #bbb;padding:4px 8px;vertical-align:top}th{background:#f1e6e2}"
         ".r{text-align:right}.m{color:#71717a}h2{margin:22px 0 6px}</style>")


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fdate(iso):
    return "—" if not iso else "{2}.{1}.{0}".format(*iso.split("-"))


def _qty(v):
    return "—" if not _num(v) else f"{v:g}"


def _wt(v):
    return "—" if not _num(v) else f"{v:,.2f}".replace(",", " ")


def product_rows(rows):
    """Строки акта с продукцией: ненулевое количество или вес (парное), без итоговых строк."""
    out = []
    for name, r in rows.items():
        if name in NOT_PRODUCT:
            continue
        qty, weight = r.get("qty_d"), r.get("w_d")
        if not ((_num(qty) and qty) or (_num(weight) and weight)):
            continue
        out.append({"name": name, "qty": qty, "weight": weight})
    return out


def build_days(items):
    """[{date, entries: [{point, owner, products}]}]: даты — новые сверху, внутри — убойники по порядку, затем хозяйства."""
    days = {}
    for i in items:
        prods = product_rows(i["rows"])
        if prods:
            days.setdefault(i["date"], []).append({"point": i["point"], "owner": i["owner"], "products": prods})
    order = {p: n for n, p in enumerate(POINTS)}
    return [{"date": d, "entries": sorted(days[d], key=lambda en: (order.get(en["point"], 99), en["owner"]))}
            for d in sorted(days, reverse=True)]


def render(days):
    if not days:
        return "<p class='m'>Актов с продукцией пока нет. Загрузите акты в режиме ХС.</p>"
    out = []
    for d in days:
        rows = []
        for en in d["entries"]:
            n = len(en["products"])
            for k, p in enumerate(en["products"]):
                head = (f"<td rowspan='{n}'>{e(NAMES.get(en['point'], en['point']))}</td>"
                        f"<td rowspan='{n}'>{e(en['owner'])}</td>") if k == 0 else ""
                rows.append(f"<tr>{head}<td>{e(p['name'])}</td><td class='r'>{_qty(p['qty'])}</td>"
                            f"<td class='r'>{_wt(p['weight'])}</td></tr>")
        out.append(f"<h2>{fdate(d['date'])}</h2><table><tr><th>Убойник</th><th>Хозяйство</th><th>Продукция</th>"
                   f"<th>Кол-во</th><th>Вес, кг</th></tr>{''.join(rows)}</table>")
    return "".join(out)


def page():
    body = render(build_days(dashboard.collect()))
    return (f"<!doctype html><meta charset='utf-8'><title>Режим ГВЭ · Дни</title>{STYLE}"
            "<h1>Режим ГВЭ: дни</h1>"
            "<p class='m'>Продукция по актам (парное мясо и субпродукты): что записано за каждым хозяйством в каждый день убоя. "
            "Заполнение форм ВСЭ будет добавлено следующим шагом.</p>"
            f"{body}<p><a href='/admin'>← к режиму ХС</a></p>")
