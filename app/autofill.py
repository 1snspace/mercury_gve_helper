"""Ожидаемые значения карточки по выбранному акту (кнопки «Заполнить по акту») и проверка примечания."""
from datetime import date
from .rules import get
from .card_rules import (detect_kind, detect_category, is_frozen, expected_card, norm, CODES, by_act_kind,
                         NO_SHELF_LIFE)
from . import act_store

NOTICE = {
    "free": 'Мясо северного оленя категории "свободная реализация"',
    "finnoz": 'Мясо северного оленя категории "промышленная переработка", Ветеринарный штамп Финноз',
    "provarka": 'Мясо северного оленя категории "промышленная переработка", Ветеринарный штамп Проварка',
    "util": "На утилизацию",
}
NOTICE.update(get("notice", {}) or {})
PURPOSE_HINT = {"people": "для переработки … в пищу людям", "animals": "для переработки … в корм животным",
                "util": "на утилизацию", "deactivate": "для переработки с обеззараживанием … в пищу людям",
                "technical": "для технических целей", "food": "в пищу людям", "feed": "в корм животным"}
PURPOSE_HINT.update(get("purpose_hint", {}) or {})
PACK_TITLE = {"vp": "Вакуумная упаковка (VP)", "sack": "Мешок из полимерной ткани (5Н)", "ne": "Неупакованный (NE)"}
PACK_LEVEL = "Внутренний уровень"
LABEL_TEXT = get("labels.private", 'Этикетка ООО "Тазовские Олени"')     # частники, Антипаюта, Гыда
LABEL_TEXT_SPK = get("labels.spk", 'Этикетка СПК "Тазовский"')            # бригады СПК (Тазовский)


def _dmy(d):
    return {"day": d.day, "month": d.month, "year": d.year} if d else None


def marking_text(kind, cat, point, owner_type=None):
    """Точный текст маркировки. Для туш зависит от категории и кода пункта; для остального этикетка."""
    if kind != "carcass":
        return LABEL_TEXT_SPK if owner_type == "spk" else LABEL_TEXT
    code = CODES.get(point)
    if not code:
        return None
    return {"free": f'Овальное клеймо "{code}"',
            "finnoz": f'Ветеринарный штамп Обезвреживание "{code}"',
            "provarka": f'Ветеринарный штамп Обезвреживание "{code}"',
            "util": f'Ветеринарный штамп "УТИЛИЗАЦИЯ" "{code}"'}.get(cat)


def notice_issues(card):
    """Сверка примечания туш с шаблоном (добавляется к результатам check_card)."""
    name = card.get("productName") or ""
    if detect_kind(name) != "carcass":
        return []
    cat = detect_category(name, card.get("notice"))
    have = (card.get("notice") or "").strip()
    if not cat or not have:
        return []
    want = NOTICE[cat]
    if norm(have).rstrip(". ") == norm(want):
        return [{"level": "ok", "field": "notice", "message": "Примечание соответствует шаблону"}]
    return [{"level": "error", "field": "notice", "message": f"Примечание не по шаблону. Ожидается: {want}"}]


def build_expected(card):
    if not card.get("actId"):
        return {"error": "Выберите акт: нажмите значок расширения вверху браузера"}
    act = act_store.get_act(int(card["actId"]), card.get("actScope"))
    if not act:
        return {"error": "Акт не найден"}
    name = card.get("productName") or ""
    kind = detect_kind(name)
    if not kind:
        return {"error": f"Не распознана продукция «{name}»: сначала выберите номенклатуру"}
    frozen = is_frozen(name, card.get("subProduct") or "") or (kind == "nonfood_sub" and "свеж" not in norm(name))
    cat = detect_category(name, card.get("notice"))
    if kind == "carcass" and not cat:
        cat = card.get("category") or None
        if not cat:
            return {"error": "Для туш выберите категорию в панели (свободная / финноз / проварка / утиль)"}
    item = act_store.act_item(act, kind, cat, frozen)
    if item is None:
        return {"error": "Для этой продукции нет соответствия строке акта"}
    y, m, d = (int(x) for x in act["date"].split("-"))
    vol = item.get("volume")
    qty = item.get("qty")
    owner_type = act.get("owner_type")
    exp = expected_card(kind, cat, frozen, act["point"], None, vol,
                        int(qty) if qty and by_act_kind(kind, frozen) else None, date(y, m, d),
                        owner_type, name, weight=item.get("w_f") if frozen else None)
    fields = {"unit": exp["unit"], "perishable": exp["perishable"], "vse": exp["vse"],
              "made": _dmy(exp["made"]), "until": _dmy(exp["until"])}
    warnings, hints = [], []
    if kind in NO_SHELF_LIFE:
        fields.pop("perishable", None)       # отходы идут на утилизацию: признак скоропортящейся не заполняется
    if vol:
        fields["volume"] = f"{round(vol, 2):g}"
    else:
        warnings.append("В акте нет значения для «" + ", ".join(item["rows"]) + "» — объём не заполнен")
    if kind == "carcass" and not (card.get("notice") or "").strip():
        fields["notice"] = NOTICE[cat]
    if exp["until"] is None:
        hints.append("Срок годности для этой продукции не заполняется")
    mtext = marking_text(kind, cat, act["point"], owner_type)
    packing = None
    if exp["pack_type"] is None:
        hints.append("Упаковка не нужна: у свежей продукции этого вида упаковки быть не должно")
    else:
        rng = exp["pack_range"]
        count = rng[0] if rng and rng[0] is not None and rng[0] == rng[1] else None
        if rng and rng[0] is not None:
            cnt = f"{rng[0]}" if rng[0] == rng[1] else f"{rng[0]}–{rng[1]}"
            hints.append(f"Упаковка: {PACK_TITLE[exp['pack_type']]}, {cnt} шт.")
        else:
            hints.append(f"Упаковка: {PACK_TITLE[exp['pack_type']]}")
        hints.append("Маркировка: " + (mtext or "укажите вручную"))
        packing = {"type": exp["pack_type"], "level": PACK_LEVEL, "count": count, "marking": mtext,
                   "range": [rng[0], rng[1]] if rng and rng[0] is not None else None}
    if exp["purpose"]:
        hints.append("Предназначение: " + PURPOSE_HINT[exp["purpose"]])
    return {"fields": fields, "hints": hints, "warnings": warnings, "label": act["label"],
            "kind": kind, "frozen": frozen, "purpose": exp["purpose"], "packing": packing}
