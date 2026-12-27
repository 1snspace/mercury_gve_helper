"""Заключение по результатам ВСЭ (окно «Заключение»): решение и предназначение по каждому виду продукции.

Решение: радио «Разрешить реализацию» (значение 1) или «Запретить реализацию» (значение 2). Для всех видов по умолчанию
«Разрешить»: у утиля и обезвреживания разрешение нужно, чтобы продукцию можно было передать на утилизацию или переработку.
Предназначение расширение выбирает по тексту варианта в списке «Предназначение»: набор вариантов зависит от продукции,
поэтому числовые значения options не используются. Значения по умолчанию лежат здесь; всё, что задано в rules.json
(ключ expertise), перекрывает их.
"""
from . import gve_rules, rules

ALLOW = "Разрешить реализацию"
FORBID = "Запретить реализацию"
STATUS_VALUE = {ALLOW: "1", FORBID: "2"}

FOOD = "в пищу людям"
DEACTIVATE = "для переработки с обеззараживанием с целью получения подконтрольных товаров, предназначенных в пищу людям"
UTIL = "для утилизации"
TECH = "для технических целей"


def _row(intended_use, status=ALLOW):
    return {"status": status, "intended_use": intended_use}


EXPERTISE_DEFAULTS = {
    "carcass_free": _row(FOOD),
    "carcass_finnoz": _row(DEACTIVATE),
    "carcass_provarka": _row(DEACTIVATE),
    "carcass_util": _row(UTIL),
    "tongue": _row(FOOD),
    "heart": _row(FOOD),
    "liver": _row(FOOD),
    "kidney": _row(FOOD),
    "hide": _row(TECH),
    "kamus": _row(TECH),
}


def expertise_rules():
    """Заключения по видам продукции: значения по умолчанию, перекрытые rules.json."""
    return gve_rules._merge(EXPERTISE_DEFAULTS, rules.get("expertise", {}))


def expertise_for(key):
    """Заключение для вида продукции (ключ из gve_rules.VSE_NAMES) или None.

    status: текст радио; status_value: его значение в форме (пусто, если текст не из ALLOW/FORBID);
    intended_use: текст варианта в списке «Предназначение».
    """
    rule = expertise_rules().get(key)
    if rule is None:
        return None
    status = rule.get("status") or ""
    return {"status": status, "status_value": STATUS_VALUE.get(status, ""), "intended_use": rule.get("intended_use") or ""}
