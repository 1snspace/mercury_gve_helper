"""Ожидаемая карточка продукции Меркурия и сверка с фактической и с актом."""
import math, re
from datetime import date, timedelta
from .rules import get

CODES = get("stamp_codes", {"antipauta": "80-19-05", "tazovsky": "80-19-01"})
SACK_KG = float(get("sack_kg.per", 20.0) or 20.0)
KAMUS_PER_SACK = float(get("sack_kg.kamus_per", 50) or 50)   # камус считается штуками: 1 мешок = 50 шт
SACK_LO = get("sack_kg.lo", 15.0)
SACK_HI = get("sack_kg.hi", 25.0)
FRESH_DAYS = get("shelf_life.fresh_days", 10)
CARCASS_FROZEN_M = get("shelf_life.frozen_carcass_months", 18)
OTHER_FROZEN_M = get("shelf_life.frozen_other_months", 12)
FREEZE_DELAY_DAYS = get("freeze_delay_days", 1)


def _flt(x, default):
    try:
        return float(str(x).replace(",", "."))
    except (TypeError, ValueError):
        return default


# Единый процент выморозки от парного веса и допуск в п.п.
_fp = get("freeze_percent", 2.5)
if isinstance(_fp, dict):
    _fp = _fp.get("percent", _fp.get("max", 2.5))
FREEZE_PERCENT = _flt(_fp, 2.5)
FREEZE_TOL = _flt(get("freeze_tolerance", 1.0), 1.0)
FREEZE_MIN = round(FREEZE_PERCENT - FREEZE_TOL, 2)
FREEZE_MAX = round(FREEZE_PERCENT + FREEZE_TOL, 2)
_fd = get("freeze_percent", None)
if isinstance(_fd, dict):          # границы из вкладки «Правила»: freeze_percent.min / .max
    _lo, _hi = _flt(_fd.get("min"), None), _flt(_fd.get("max"), None)
    if _lo is not None and _hi is not None:
        FREEZE_MIN, FREEZE_MAX, FREEZE_PERCENT = _lo, _hi, _hi

VOLUME_TOL = get("tolerance_kg", 0.05)

_PACK_FRESH_DEFAULT = {"carcass": "ne_act", "head": "ne_act", "hide": "ne_act", "kamus": "ne_act"}
_PACK_FROZEN_DEFAULT = {"carcass": "ne_act", "head": "sack_act",
                        **{k: "vp_kg" for k in ("tongue", "heart", "liver", "kidney", "valve", "kaltyk", "trim")},
                        **{k: "sack_weight" for k in ("hoof", "waste", "nonfood_sub", "hide", "kamus")}}
PACK_FRESH = dict(_PACK_FRESH_DEFAULT)
PACK_FRESH.update({k: v for k, v in (get("packaging.fresh", {}) or {}).items() if v})
PACK_FROZEN = dict(_PACK_FROZEN_DEFAULT)
PACK_FROZEN.update({k: v for k, v in (get("packaging.frozen", {}) or {}).items() if v})
VACUUM_KINDS = {k for k, v in PACK_FROZEN.items() if v == "vp_kg"}
SACK_KINDS = {k for k, v in PACK_FROZEN.items() if v == "sack_weight"}
FRESH_COUNT_KINDS = {k for k, v in PACK_FRESH.items() if v == "ne_act"}
FROZEN_COUNT_KINDS = {k for k, v in PACK_FROZEN.items() if v == "ne_act"}

PURPOSE_BY_KIND = get("purpose_by_kind", {
    "tongue": "food", "kaltyk": "food", "heart": "food", "valve": "food", "trim": "food",
    "liver": "feed", "kidney": "feed", "hide": "technical", "kamus": "technical", "hoof": "technical",
    "head": "animals", "nonfood_sub": "animals", "waste": "util"})
PURPOSE_CARCASS = get("purpose_carcass", {"free_fresh": "people", "free_frozen": "food", "finnoz": "deactivate",
                                           "provarka": "deactivate", "util": "util"})
DIRECT_FOOD = {k for k, v in PURPOSE_BY_KIND.items() if v == "food"}
FEED = {k for k, v in PURPOSE_BY_KIND.items() if v == "feed"}
TECHNICAL = {k for k, v in PURPOSE_BY_KIND.items() if v == "technical"}
ANIMALS = {k for k, v in PURPOSE_BY_KIND.items() if v == "animals"}
FINNOZ_UTIL_WORDS = tuple(get("finnoz_util_words", ["печен", "почк", "сердц"]))
COUNT_LABEL = {"carcass": "Туш", "head": "Голов", "hide": "Шкур", "kamus": "Камуса"}
NO_SHELF_LIFE = set(get("no_shelf_life_kinds", ["waste"]))
FREEZE_EXEMPT_KINDS = set(get("freeze_exempt", ["head", "hide", "kamus"]))


def by_act_kind(kind, frozen):
    return kind in (FROZEN_COUNT_KINDS if frozen else FRESH_COUNT_KINDS)


def norm(s):
    s = (s or "").lower().replace("ё", "е")
    s = re.sub(r"[\"'«»“”„]", "", s)
    return re.sub(r"\s+", " ", s).strip()


LABEL = norm(get("labels.private", 'Этикетка ООО "Тазовские Олени"'))
LABEL_SPK = norm(get("labels.spk", 'Этикетка СПК "Тазовский"'))


def add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    days = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28,
            31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, days))


def detect_point(enterprise):
    e = norm(enterprise)
    if "гыда" in e:
        return "gyda"
    if "убойно-холодильный" in e or ("спк" in e and "тазовск" in e):
        return "tazovsky"
    if "антипаюта" in e or "200 голов" in e:
        return "antipauta"
    return None


def detect_kind(name):
    n = norm(name)
    for key, kind in [("шкур", "hide"), ("голов", "head"), ("камус", "kamus"),
                      ("копыт", "hoof"), ("боенск", "waste"), ("отход", "waste"),
                      ("непищев", "nonfood_sub"), ("обрезь", "trim"), ("клапан", "valve"),
                      ("язык", "tongue"), ("сердц", "heart"), ("печен", "liver"),
                      ("почк", "kidney"), ("калтык", "kaltyk"),
                      ("в тушах", "carcass"), ("полутуш", "carcass")]:
        if key in n:
            return kind
    return None


def detect_category(name, notice):
    n = norm((name or "") + " " + (notice or ""))
    if "утиль" in n or "утилиз" in n:
        return "util"
    if "финноз" in n:
        return "finnoz"
    if "проварк" in n:
        return "provarka"
    if "свобод" in n:
        return "free"
    return None


def is_frozen(name, subproduct="", perishable=None):
    n = norm((name or "") + " " + (subproduct or ""))
    if "морож" in n:
        return True
    if "непищев" in n and "свеж" not in n and perishable is False:
        return True
    return False


def purpose_key(kind, cat, frozen=False, name=""):
    n = norm(name)
    if kind == "carcass":
        if cat in ("finnoz", "provarka", "util"):
            return PURPOSE_CARCASS.get(cat)
        if cat == "free":
            return PURPOSE_CARCASS.get("free_frozen" if frozen else "free_fresh")
        return None
    if cat == "util":
        return "util"
    if kind == "nonfood_sub" and any(w in n for w in FINNOZ_UTIL_WORDS):
        return "util"
    return PURPOSE_BY_KIND.get(kind)


def purpose_ok(key, text):
    t = norm(text)
    if key == "people":
        return "людям" in t and "обеззараж" not in t and "переработк" in t
    if key == "food":
        return "в пищу людям" in t and "переработк" not in t
    if key == "deactivate":
        return "обеззараж" in t
    if key == "animals":
        return "животным" in t
    if key == "feed":
        return "в корм животным" in t and "переработк" not in t
    if key == "util":
        return "утилиз" in t
    if key == "technical":
        return "технических" in t
    return True


def marking_parts(kind, cat, point, owner_type=None):
    code = CODES.get(point, "")
    if kind == "carcass":
        base = {"free": ["овальное клеймо"], "finnoz": ["обезвреживание"],
                "provarka": ["обезвреживание"], "util": ["ветеринарный штамп", "утилизация"]}.get(cat)
        return base + [code] if base else None
    return [LABEL_SPK if owner_type == "spk" else LABEL]


def round_half_up(x):
    return int(math.floor(x + 0.5))


def expected_made(act_date, frozen):
    return act_date + timedelta(days=FREEZE_DELAY_DAYS if frozen else 0) if act_date else None


def expected_until(kind, frozen, made):
    if not made or kind in NO_SHELF_LIFE:
        return None
    if not frozen:
        return made + timedelta(days=FRESH_DAYS)
    return add_months(made, CARCASS_FROZEN_M if kind == "carcass" else OTHER_FROZEN_M)


def expected_card(kind, cat, frozen, point, made, volume, act_count=None, act_date=None,
                  owner_type=None, name="", weight=None):
    exp_made = expected_made(act_date, frozen) or made
    exp = {"unit": "шт" if kind == "kamus" else "кг", "perishable": not frozen,
           "made": exp_made, "until": expected_until(kind, frozen, exp_made),
           "vse": 2 if frozen else 1}
    cnt = (act_count, act_count) if act_count else None
    if not frozen:
        if PACK_FRESH.get(kind) == "ne_act":
            exp["pack_type"], exp["pack_range"] = "ne", cnt
        else:
            exp["pack_type"], exp["pack_range"] = None, None
    else:
        mode = PACK_FROZEN.get(kind)
        if mode == "ne_act":
            exp["pack_type"], exp["pack_range"] = "ne", cnt
        elif mode in ("sack_act", "sack_weight"):
            if kind == "kamus":      # для камуса объём в штуках: мешков = штуки / KAMUS_PER_SACK, округление вверх
                n = max(1, math.ceil(volume / KAMUS_PER_SACK - 1e-9)) if volume else None
            else:
                w = weight if weight else volume
                n = max(1, math.ceil(w / SACK_KG - 1e-9)) if w else None
            exp["pack_type"], exp["pack_range"] = "sack", ((n, n) if n else None)
        elif mode == "vp_kg":
            c = max(1, math.ceil((volume or 0) - 1e-9)) if volume else None
            exp["pack_type"], exp["pack_range"] = "vp", ((c, c) if c else None)
        else:
            exp["pack_type"], exp["pack_range"] = "ne", None
    exp["marking"] = marking_parts(kind, cat, point, owner_type)
    exp["purpose"] = purpose_key(kind, cat, frozen, name)
    return exp


def pack_type_of(name):
    n = norm(name)
    if "вакуум" in n or "(vp)" in n:
        return "vp"
    if "мешок" in n or "5h" in n or "5н" in n:
        return "sack"
    if "неупаков" in n or "(ne)" in n:
        return "ne"
    return "other"


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace("\u00a0", "").replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def _d(x):
    try:
        return date(int(x["year"]), int(x["month"]), int(x["day"])) if x else None
    except (KeyError, TypeError, ValueError):
        return None


def check_card(card):
    try:
        return _check_card(card)
    except Exception as e:
        return {"point": None, "frozen": None, "issues": [
            {"level": "error", "field": "internal", "message": f"Внутренняя ошибка проверки: {type(e).__name__}: {e}"}]}


def _check_card(card):
    out = []
    add = lambda lvl, f, m: out.append({"level": lvl, "field": f, "message": m})
    name = card.get("productName") or ""
    kind = detect_kind(name)
    frozen = is_frozen(name, card.get("subProduct"), card.get("perishable"))
    point = card.get("point") or (card.get("act") or {}).get("point") or detect_point(card.get("enterprise"))
    cat = detect_category(name, card.get("notice"))
    if not kind:
        add("warn", "product", f"Не распознан вид продукции «{name}», проверка ограничена")
        return {"point": point, "frozen": frozen, "issues": out}
    if not point:
        add("warn", "enterprise", "Не удалось определить убойный пункт — клеймо не проверяется")
    if kind == "carcass" and not cat:
        add("warn", "notice", "Не указана категория (свободная реализация / финноз / проварка / утилизация) в примечании")
    vol = _num(card.get("volume"))
    made, until = _d(card.get("madeDate")), _d(card.get("untilDate"))
    act = card.get("act") or {}
    item = act.get("item")
    act_date = _d(act.get("date")) or _d(card.get("actDate"))
    ac = _num(card.get("actCount"))
    if item and by_act_kind(kind, frozen) and item.get("qty"):
        ac = item["qty"]
    act_count = int(ac) if ac else None
    exp = expected_card(kind, cat, frozen, point, made, vol, act_count, act_date,
                        act.get("owner_type"), name, weight=(item or {}).get("w_f") if frozen else None)
    need_until = kind not in NO_SHELF_LIFE

    if card.get("unit") and norm(exp["unit"]) != norm(card["unit"]).rstrip("."):
        add("error", "unit", f"Единица измерения «{card['unit']}», ожидается «{exp['unit']}»")
    if (need_until and card.get("perishable") is not None and card["perishable"] != exp["perishable"]):
        add("error", "perishable", "Признак скоропортящейся продукции неверен: должна быть "
            + ("скоропортящаяся" if exp["perishable"] else "нескоропортящаяся"))

    if not act:
        add("warn", "act", "Акт не выбран — сверка с актом не выполняется")
    else:
        if act.get("point") and point and act["point"] != point:
            add("error", "act", f"Выбран акт другого пункта: {act.get('label')}")
        if item is None:
            add("warn", "act", "Для этой продукции нет соответствия строке акта (проверьте категорию в примечании)")
        else:
            ev = item.get("volume")
            if ev is None:
                add("info" if cat == "util" else "warn", "volume",
                    "В акте нет значения для «" + ", ".join(item["rows"]) + "»" + (" (утиль могли не взвешивать)" if cat == "util" else ""))
            elif vol is None:
                add("warn", "volume", "Не заполнен объём")
            elif abs(vol - ev) <= VOLUME_TOL:
                add("ok", "volume", f"Объём {vol:g} совпадает с актом ({act.get('label')})")
            else:
                add("error", "volume", f"Объём {vol:g}, по акту {ev:g} (разница {vol - ev:+.1f}). Строка акта: " + ", ".join(item["rows"]))
            if frozen and kind not in FREEZE_EXEMPT_KINDS and cat != "util":
                wd, wf = item.get("w_d"), item.get("w_f")
                if wd and wf is not None:
                    pct = (wd - wf) / wd * 100
                    if pct < FREEZE_MIN or pct > FREEZE_MAX:
                        add("warn", "freezing", f"Выморозка по акту {pct:.2f}% (парной {wd:g} → замороженный {wf:g}) вне {FREEZE_MIN:g}–{FREEZE_MAX:g}%")
                    else:
                        add("ok", "freezing", f"Выморозка по акту {pct:.2f}% в норме")

    if not made or (need_until and not until):
        add("warn", "dates", "Не заполнены дата выработки или срок годности" if need_until
            else "Не заполнена дата выработки")
    else:
        if act_date:
            if made != exp["made"]:
                add("error", "made", f"Дата выработки {made:%d.%m.%Y}, ожидается {exp['made']:%d.%m.%Y} "
                    + ("(заморозка — на следующий день после акта)" if frozen else "(дата акта)"))
            else:
                add("ok", "made", f"Дата выработки {made:%d.%m.%Y} верная")
        if need_until:
            if until != exp["until"]:
                add("error", "until", f"Срок годности {until:%d.%m.%Y}, ожидается {exp['until']:%d.%m.%Y}")
            else:
                add("ok", "until", f"Срок годности {until:%d.%m.%Y} верный")

    packs = card.get("packings") or []
    if exp["pack_type"] is None:
        if packs:
            add("error", "packing", "У свежей продукции этого вида упаковки быть не должно — удалите упаковку")
        else:
            add("ok", "packing", "Упаковки нет — так и должно быть")
    else:
        if not packs:
            add("warn", "packing", "Упаковка не добавлена")
        for p in packs:
            if pack_type_of(p.get("name")) != exp["pack_type"]:
                add("error", "packing", f"Упаковка «{p.get('name')}», ожидается тип «{exp['pack_type']}»")
            rng = exp["pack_range"]
            q = _num(p.get("quantity"))
            q = int(q) if q is not None else None
            by_act = by_act_kind(kind, frozen)
            if rng and rng[0] is not None and q is not None:
                if not (rng[0] <= q <= rng[1]):
                    add("error", "packing", f"Количество упаковок {q}, ожидается {rng[0]}"
                        + (f"–{rng[1]}" if rng[1] != rng[0] else "") + (" (по акту)" if by_act else ""))
                else:
                    add("ok", "packing", f"Количество упаковок {q} в норме" + (" (совпадает с актом)" if by_act else ""))
            elif by_act and q is not None:
                add("info", "packing", f"{COUNT_LABEL.get(kind, 'Единиц')} в упаковке: {q}. "
                    + ("В акте нет количества для сверки" if act else "Выберите акт для сверки"))
        if exp["marking"] and packs:
            views = norm(" | ".join((m.get("view") or "") for p in packs for m in (p.get("marking") or [])))
            miss = [x for x in exp["marking"] if norm(x) not in views]
            if miss:
                add("error", "marking", "Маркировка не соответствует: нет «" + "», «".join(miss)
                    + f"» (указано: {views or 'пусто'})")
            else:
                add("ok", "marking", "Маркировка верная")
    if exp["purpose"] and card.get("purpose"):
        if purpose_ok(exp["purpose"], card["purpose"]):
            add("ok", "purpose", "Предназначение верное")
        else:
            add("error", "purpose", f"Предназначение не соответствует ({exp['purpose']}): «{card['purpose']}»")
    if card.get("vse"):
        want = {1: "в полном объёме", 2: "изготовлена из сырья, прошедшего ВСЭ"}[exp["vse"]]
        if card["vse"] != exp["vse"]:
            add("error", "vse", f"ВСЭ: должна быть «{want}»")
        else:
            add("ok", "vse", "ВСЭ верная")
    return {"point": point, "kind": kind, "category": cat, "frozen": frozen, "issues": out}