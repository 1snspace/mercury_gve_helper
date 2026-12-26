"""Поиск записи в списке «Вырабатываемая продукция» для позиции очереди ВСЭ (чистая логика, без обращений к Меркурию).

Расширение читает строки списка (номер записи, наименование, объём, дата выработки, маркировка) и присылает их вместе с блоком
search позиции (gve_vse.search_params). Здесь решается, какая строка подходит: найдена одна, не найдена или подходит несколько.
Числа голов в списке нет, поэтому ищем по объёму (кг, для камуса шт), словам наименования и маркировки и дате выработки.
"""
import re

from . import card_rules

_VOLUME = re.compile(r"([\d\s\u00a0]*\d(?:[.,]\d+)?)\s*(кг|шт)", re.I)
_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
PIECE_TOL = 0.5


def parse_volume(text):
    """«1 509,6 кг» -> (1509.6, 'кг'); «592 шт.» -> (592.0, 'шт'); не разобрано -> (None, '')."""
    m = _VOLUME.search(str(text or "").lower())
    if not m:
        return None, ""
    return float(re.sub(r"[\s\u00a0]", "", m.group(1)).replace(",", ".")), m.group(2)


def parse_date(text):
    """«21.12.2026:00» -> '2026-12-21'; не разобрано -> ''."""
    m = _DATE.search(str(text or ""))
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""


def _words(values):
    return [card_rules.norm(w) for w in (values or []) if str(w or "").strip()]


def volume_ok(search, row):
    vol, unit = parse_volume(row.get("volume"))
    if vol is None or unit != search["unit"]:
        return False
    tol = PIECE_TOL if unit == "шт" else card_rules.VOLUME_TOL
    return abs(vol - float(search["volume"])) <= tol


def rest_ok(search, row):
    name = card_rules.norm(row.get("name"))
    if any(w not in name for w in _words(search.get("name_has"))):
        return False
    if any(w in name for w in _words(search.get("name_not"))):
        return False
    marking = card_rules.norm(row.get("marking"))
    if any(w not in marking for w in _words([search.get("marking")])):
        return False
    if any(w in marking for w in _words(search.get("marking_not"))):
        return False
    made, want = parse_date(row.get("made")), search.get("made") or ""
    return not (made and want and made != want)


def _brief(row):
    return {k: str(row.get(k) or "") for k in ("pk", "name", "volume", "made", "marking")}


def match(search, rows):
    """status: found (одна запись, pk), none (подходящих нет; volume_only - строки, совпавшие только по объёму),
    ambiguous (подходит несколько - остановиться и спросить пользователя)."""
    found, volume_only = [], []
    for row in rows or []:
        if not isinstance(row, dict) or not volume_ok(search, row):
            continue
        volume_only.append(_brief(row))
        if rest_ok(search, row):
            found.append(_brief(row))
    if len(found) == 1:
        return {"status": "found", "pk": found[0]["pk"], "candidates": found}
    if found:
        return {"status": "ambiguous", "pk": "", "candidates": found}
    return {"status": "none", "pk": "", "candidates": [], "volume_only": volume_only}


def apply(body):
    """Разбор запроса: (код ответа, данные)."""
    search = body.get("search") if isinstance(body, dict) else None
    rows = body.get("rows") if isinstance(body, dict) else None
    if not isinstance(search, dict) or not isinstance(rows, list):
        return 400, {"ok": False, "error": "Ожидаются search и rows"}
    try:
        float(search["volume"])
    except (KeyError, TypeError, ValueError):
        return 400, {"ok": False, "error": "В search нет объёма"}
    if search.get("unit") not in ("кг", "шт"):
        return 400, {"ok": False, "error": "В search единица должна быть кг или шт"}
    return 200, {"ok": True, **match(search, rows)}
