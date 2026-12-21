"""Тесты расчёта упаковки. Не запускались автором в среде без настоящего card_rules: при первом запуске проверьте вывод pytest."""
import math
from app import card_rules as cr


def sacks(kind, volume, weight=None):
    exp = cr.expected_card(kind, None, True, "tazovsky", None, volume, weight=weight)
    return exp["pack_type"], exp["pack_range"]


def test_sacks_by_weight_round_up():
    n = math.ceil(201 / cr.SACK_KG)
    assert sacks("hoof", 201)[1] == (n, n)
    if cr.SACK_KG == 20:
        assert sacks("hoof", 201)[1] == (11, 11) and sacks("hoof", 200)[1] == (10, 10)


def test_kamus_by_pieces_round_up():
    k = cr.KAMUS_PER_SACK
    for pcs in (1, 40, 50, 51, 168, 600):
        n = max(1, math.ceil(pcs / k - 1e-9))
        assert sacks("kamus", pcs) == ("sack", (n, n))
    if k == 50:
        assert sacks("kamus", 50)[1] == (1, 1) and sacks("kamus", 51)[1] == (2, 2) and sacks("kamus", 600)[1] == (12, 12)


def test_kamus_ignores_weight():
    assert sacks("kamus", 168, weight=0.0) == sacks("kamus", 168, weight=999.0)
