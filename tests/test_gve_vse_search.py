from app import gve_vse


def item(key, qty, weight):
    return {"key": key, "qty": qty, "weight": weight}


def test_carcass_search_by_weight_not_heads():
    s = gve_vse.search_params(item("carcass_provarka", 3, 268.4), "2026-12-21")
    assert (s["volume"], s["unit"]) == (268.4, "кг")
    assert s["name_has"] == ["в тушах"] and "утиль" in s["name_not"] and "морож" in s["name_not"]
    assert s["marking"] == "обезвреживание" and s["made"] == "2026-12-21"


def test_util_has_util_word_and_stamp():
    s = gve_vse.search_params(item("carcass_util", 1, 32.4), "2026-12-21")
    assert s["volume"] == 32.4 and s["name_has"] == ["в тушах", "утиль"] and s["name_not"] == ["морож"]
    assert s["marking"] == "утилизация"


def test_kamus_searched_by_pieces():
    s = gve_vse.search_params(item("kamus", 592, 46.8), "2026-12-21")
    assert (s["volume"], s["unit"], s["name_has"], s["marking"]) == (592, "шт", ["камус"], "")


def test_hide_and_offal_exclude_util():
    for key, word in (("hide", "шкур"), ("liver", "печен"), ("tongue", "язык")):
        s = gve_vse.search_params(item(key, 5, 12.5), "2026-12-21")
        assert s["volume"] == 12.5 and s["unit"] == "кг" and s["name_has"] == [word] and "утиль" in s["name_not"]
