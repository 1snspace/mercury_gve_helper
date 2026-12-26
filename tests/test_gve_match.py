from app import gve_match, gve_vse


def row(pk, name, volume, marking="", made="21.12.2026:00"):
    return {"pk": pk, "name": name, "volume": volume, "made": made, "marking": marking}


CARC = "Оленина в тушах и полутушах свежее"
UTIL_MARK = 'Ветеринарный штамп "УТИЛИЗАЦИЯ" "80-19-01"'
DEACT_MARK = 'Ветеринарный штамп Обезвреживание "80-19-01"'
ROWS = [
    row("78389618231", CARC + " утиль", "32,4 кг", UTIL_MARK),
    row("78389618229", CARC, "268,4 кг", DEACT_MARK),
    row("78389618228", "Боенские отходы свежее", "1509,6 кг", "", "21.12.2026"),
    row("78389618225", "Копыта оленьи свежее", "136,16 кг"),
    row("78389618224", "Камус северного оленя свежий", "592 шт."),
    row("78389618222", "Шкуры северного оленя утиль свежие", "46,8 кг"),
]


def search(key, qty, weight, date="2026-12-21"):
    return gve_vse.search_params({"key": key, "qty": qty, "weight": weight}, date)


def test_parse_volume_and_date():
    assert gve_match.parse_volume("1\u00a0509,6 кг") == (1509.6, "кг")
    assert gve_match.parse_volume("592 шт.") == (592.0, "шт")
    assert gve_match.parse_volume("нет") == (None, "")
    assert gve_match.parse_date("21.12.2026:00") == "2026-12-21" and gve_match.parse_date("") == ""


def test_util_and_provarka_found_by_weight():
    assert gve_match.match(search("carcass_util", 1, 32.4), ROWS)["pk"] == "78389618231"
    assert gve_match.match(search("carcass_provarka", 3, 268.4), ROWS)["pk"] == "78389618229"
    assert gve_match.match(search("carcass_finnoz", 3, 268.4), ROWS)["status"] == "found"


def test_free_carcass_skips_deactivation_and_util_rows():
    res = gve_match.match(search("carcass_free", 100, 268.4), ROWS)
    assert res["status"] == "none" and [r["pk"] for r in res["volume_only"]] == ["78389618229"]
    assert gve_match.match(search("carcass_free", 100, 32.4), ROWS)["status"] == "none"


def test_kamus_found_by_pieces_not_weight():
    assert gve_match.match(search("kamus", 592, 46.8), ROWS)["pk"] == "78389618224"
    assert gve_match.match(search("kamus", 500, 46.8), ROWS)["status"] == "none"


def test_hide_ignores_util_hide_row():
    assert gve_match.match(search("hide", 5, 46.8), ROWS)["status"] == "none"
    rows = ROWS + [row("1", "Шкуры северного оленя свежие", "46,8 кг")]
    assert gve_match.match(search("hide", 5, 46.8), rows)["pk"] == "1"


def test_two_matches_stop_and_ask():
    rows = ROWS + [row("2", CARC, "268,4 кг", DEACT_MARK)]
    res = gve_match.match(search("carcass_provarka", 3, 268.4), rows)
    assert res["status"] == "ambiguous" and res["pk"] == "" and [c["pk"] for c in res["candidates"]] == ["78389618229", "2"]


def test_wrong_date_or_volume_not_found():
    assert gve_match.match(search("carcass_util", 1, 32.4, "2026-12-20"), ROWS)["status"] == "none"
    assert gve_match.match(search("carcass_util", 1, 35.0), ROWS)["status"] == "none"
    assert gve_match.match(search("carcass_util", 1, 32.4), [])["status"] == "none"


def test_apply_validates_request():
    assert gve_match.apply({})[0] == 400
    assert gve_match.apply({"search": {"unit": "кг"}, "rows": []})[0] == 400
    assert gve_match.apply({"search": {"volume": 1, "unit": "л"}, "rows": []})[0] == 400
    code, data = gve_match.apply({"search": search("carcass_util", 1, 32.4), "rows": ROWS})
    assert code == 200 and data["ok"] and data["status"] == "found"
