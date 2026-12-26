from app import gve_days

ROWS = {
    "Оленина, овал": {"qty_d": 10, "w_d": 250.5},
    "Северный олень (всего)": {"qty_d": 10, "w_d": 300},
    "Оленина, 1 категория (взр)": {"qty_d": 8, "w_d": 200},
    "Язык": {"qty_d": 0, "w_d": None},
    "Камус": {"qty_d": 20, "w_d": None},
}


def _item(point, date, owner, rows=ROWS):
    return {"point": point, "date": date, "owner": owner, "rows": rows}


def test_product_rows_skip_totals_and_empty():
    names = [p["name"] for p in gve_days.product_rows(ROWS)]
    assert names == ["Оленина, овал", "Камус"]


def test_build_days_order():
    items = [_item("gyda", "2026-11-20", "Б"), _item("tazovsky", "2026-11-20", "Я"),
             _item("tazovsky", "2026-11-20", "А"), _item("tazovsky", "2026-11-25", "А"),
             _item("tazovsky", "2026-11-26", "Пусто", {"Язык": {"qty_d": 0}})]
    days = gve_days.build_days(items)
    assert [d["date"] for d in days] == ["2026-11-25", "2026-11-20"]
    assert [(en["point"], en["owner"]) for en in days[1]["entries"]] == [
        ("tazovsky", "А"), ("tazovsky", "Я"), ("gyda", "Б")]


def test_render_escapes_and_formats():
    html = gve_days.render(gve_days.build_days([_item("tazovsky", "2026-11-20", "<b>КФХ</b>")]))
    assert "&lt;b&gt;КФХ&lt;/b&gt;" in html and "<b>КФХ</b>" not in html
    assert "20.11.2026" in html and "250.50" in html and "Тазовский" in html


def test_render_empty():
    assert "Актов с продукцией пока нет" in gve_days.render([])
