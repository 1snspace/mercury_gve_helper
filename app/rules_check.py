"""Проверка правил (rules.json): ошибки, подозрительные значения и заметки. Работает и по сохранённым правилам, и по значениям, которые ещё
стоят в форме (кнопка «Проверить правила» и перед сохранением в «Настройки → Правила»).

Пути в сообщениях записаны так же, как поля формы (data-path): freeze_percent.min, packaging.fresh.head ...: по ним форма переходит к нужному полю.
Уровни: error - так сохранять нельзя (программа поведёт себя неверно), warn - странное значение или пустое место, info - заметка.
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import rules

router = APIRouter()

KINDS = ("carcass", "head", "tongue", "kaltyk", "heart", "valve", "trim", "liver", "kidney", "hide", "kamus", "hoof", "nonfood_sub", "waste")
PURPOSES = ("food", "feed", "people", "deactivate", "animals", "technical", "util")
PACK_FRESH = ("none", "ne_act")
PACK_FROZEN = ("ne_act", "sack_act", "vp_kg", "sack_weight", "ne")
CARCASS_ROWS = ("free_fresh", "free_frozen", "finnoz", "provarka", "util")
NOTICE_KEYS = ("free", "finnoz", "provarka", "util")
POINTS = ("antipauta", "tazovsky", "gyda")
OTHER_ROWS = ("head", "skin", "ovod", "hooves", "waste")
TOP = ("tolerance_kg", "freeze_percent", "freeze_delay_days", "shelf_life", "packaging", "purpose_by_kind", "purpose_carcass",
       "purpose_hint", "labels", "stamp_codes", "notice", "sack_kg")
LEVELS = {"error": 0, "warn": 1, "info": 2}


def _num(x):
    """Число из значения формы или None (пустое и нечисловое)."""
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", ".").replace(" ", ""))
    except ValueError:
        return None


def _empty(x):
    return x is None or (isinstance(x, str) and not x.strip())


def check(data):
    """-> [{level, path, message}] от самых серьёзных к заметкам."""
    out = []

    def add(level, path, message):
        out.append({"level": level, "path": path, "message": message})

    def get(path, default=None):
        cur = data
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def number(path, label, lo=None, hi=None, lo_incl=True, required=True):
        v = get(path)
        if _empty(v):
            if required:
                add("warn", path, f"{label}: не задано, будет использовано значение по умолчанию")
            return None
        n = _num(v)
        if n is None:
            add("error", path, f"{label}: «{v}» - не число")
            return None
        if lo is not None and (n < lo or (not lo_incl and n == lo)):
            add("error", path, f"{label}: {n:g} - должно быть {'не меньше' if lo_incl else 'больше'} {lo:g}")
        if hi is not None and n > hi:
            add("error", path, f"{label}: {n:g} - должно быть не больше {hi:g}")
        return n

    if not isinstance(data, dict):
        return [{"level": "error", "path": "", "message": "Правила должны быть объектом JSON"}]
    for key in TOP:
        if key not in data:
            add("warn", key, f"Раздела «{key}» нет в правилах: используются значения по умолчанию")

    # допуски и выморозка
    tol = number("tolerance_kg", "Допуск по весу при сверке с актом, кг", lo=0, required=False)
    if tol is not None and tol > 1:
        add("warn", "tolerance_kg", f"Допуск по весу {tol:g} кг очень большой: сверка с актом почти ничего не поймает")
    fp = get("freeze_percent")
    if isinstance(fp, dict):
        mn, mx = number("freeze_percent.min", "Выморозка: минимум, %", lo=0, hi=100), number("freeze_percent.max", "Выморозка: максимум, %", lo=0, hi=100)
        if mn is not None and mx is not None:
            if mn >= mx:
                add("error", "freeze_percent.min", f"Выморозка: минимум {mn:g}% должен быть меньше максимума {mx:g}%")
            elif mn < 1:
                add("warn", "freeze_percent.min", f"Выморозка: минимум {mn:g}% очень низкий: почти нулевая выморозка будет считаться нормой")
    elif fp is not None:
        add("info", "freeze_percent", "Выморозка задана одним числом (старый формат): допуск берётся из «freeze_tolerance»")
    ft = number("freeze_tolerance", "Допуск выморозки, ± п.п.", lo=0, hi=20, required=False)
    if ft is None and _empty(get("freeze_tolerance")):
        add("info", "freeze_tolerance", "Допуск выморозки ± п.п. не задан: используется 1 (он нужен редактору актов и проверке итогов за день)")
    dd = number("freeze_delay_days", "Заморозка на сколько дней позже акта", lo=0, required=False)
    if dd is not None and dd != int(dd):
        add("error", "freeze_delay_days", f"Задержка заморозки {dd:g}: нужно целое число дней")
    elif dd is not None and dd > 7:
        add("warn", "freeze_delay_days", f"Заморозка через {dd:g} дн. после акта - проверьте, не опечатка ли")
    for path, label in (("freeze_exempt", "Виды без проверки выморозки"), ("no_shelf_life_kinds", "Виды без срока годности")):
        v = get(path)
        if v is None:
            continue
        if not isinstance(v, list):
            add("error", path, f"{label}: нужен список кодов видов")
            continue
        for k in v:
            if k not in KINDS:
                add("warn", path, f"{label}: неизвестный код вида «{k}»")

    # сроки годности
    for path, label, cap in (("shelf_life.fresh_days", "Свежее: срок годности, дней", 90), ("shelf_life.frozen_carcass_months", "Замороженные туши, месяцев", 36),
                             ("shelf_life.frozen_other_months", "Остальное замороженное, месяцев", 36)):
        n = number(path, label, lo=0, lo_incl=False)
        if n is not None and n > cap:
            add("warn", path, f"{label}: {n:g} - необычно много, проверьте")

    # упаковка и мешки
    for state, allowed in (("fresh", PACK_FRESH), ("frozen", PACK_FROZEN)):
        block = get(f"packaging.{state}")
        if not isinstance(block, dict):
            continue
        for kind in KINDS:
            v = block.get(kind)
            if v is None:
                add("warn", f"packaging.{state}.{kind}", f"Упаковка ({'свежая' if state == 'fresh' else 'замороженная'}): для вида «{kind}» ничего не выбрано")
            elif v not in allowed:
                add("error", f"packaging.{state}.{kind}", f"Упаковка ({state}): «{v}» для вида «{kind}» не подходит; допустимо: {', '.join(allowed)}")
    number("sack_kg.per", "Кг веса на один мешок", lo=0, lo_incl=False)
    number("sack_kg.kamus_per", "Штук камуса на один мешок", lo=0, lo_incl=False)
    if isinstance(get("sack_kg"), dict) and ("lo" in get("sack_kg") or "hi" in get("sack_kg")):
        add("info", "sack_kg.lo", "Поля «lo» и «hi» (допустимый вес мешка) читаются программой, но в проверках карточек не применяются")

    # предназначения
    for path, keys in (("purpose_by_kind", [k for k in KINDS if k != "carcass"]), ("purpose_carcass", CARCASS_ROWS)):
        block = get(path)
        if not isinstance(block, dict):
            continue
        for k in keys:
            v = block.get(k)
            if v is None:
                add("warn", f"{path}.{k}", f"Предназначение: для «{k}» ничего не выбрано")
            elif v not in PURPOSES:
                add("error", f"{path}.{k}", f"Предназначение: «{v}» для «{k}» неизвестно; допустимо: {', '.join(PURPOSES)}")
    hints = get("purpose_hint")
    if isinstance(hints, dict):
        for p in PURPOSES:
            if _empty(hints.get(p)):
                add("warn", f"purpose_hint.{p}", f"Подсказка для кнопки «Заполнить по акту»: пусто для предназначения «{p}»")
    words = get("finnoz_util_words")
    if words is not None and (not isinstance(words, list) or not [w for w in words if str(w).strip()]):
        add("warn", "finnoz_util_words", "Слова для финнозных субпродуктов на утилизацию: список пуст")

    # этикетки, клейма, примечания
    for k in ("private", "spk"):
        if get("labels") is not None and _empty(get(f"labels.{k}")):
            add("error", f"labels.{k}", f"Этикетка «{k}» пустая: карточки будут проверяться по пустому тексту")
    for p in POINTS:
        v = get(f"stamp_codes.{p}")
        if get("stamp_codes") is None:
            break
        if _empty(v):
            add("warn", f"stamp_codes.{p}", f"Код клейма убойника «{p}» не задан")
        elif not (len(str(v).split("-")) == 3 and all(x.isdigit() and len(x) == 2 for x in str(v).split("-"))):
            add("warn", f"stamp_codes.{p}", f"Код клейма «{v}» непохож на привычный вид 80-19-01")
    if get("notice") is not None:
        for k in NOTICE_KEYS:
            if _empty(get(f"notice.{k}")):
                add("warn", f"notice.{k}", f"Примечание для туш «{k}» пустое")

    # расчёт весов (редактор актов)
    if isinstance(get("act_editor"), dict):
        number("act_editor.camus_per_head", "Камус на голову", lo=0, lo_incl=False, required=False)
        rd = number("act_editor.round_digits", "Знаков после запятой", lo=0, hi=3, required=False)
        if rd is not None and rd != int(rd):
            add("error", "act_editor.round_digits", f"Знаков после запятой: {rd:g} - нужно целое число")
        number("act_editor.k_default", "Выморозка по умолчанию, %", lo=0, hi=100, required=False)
        number("act_editor.tolerance", "Допуск выморозки за день, ± п.п.", lo=0, hi=20, required=False)
        hi_, mx_ = number("act_editor.owner_high", "Выморозка убойщика: замечание выше, %", lo=0, hi=100, required=False), \
            number("act_editor.owner_max", "Выморозка убойщика: ошибка выше, %", lo=0, hi=100, required=False)
        if hi_ is not None and mx_ is not None and hi_ >= mx_:
            add("error", "act_editor.owner_high", f"Замечание выше {hi_:g}% должно срабатывать раньше ошибки выше {mx_:g}%")
        for p in POINTS:
            for g in ("meat", "sub"):
                path = f"act_editor.k.{p}.{g}"
                if get("act_editor.k") is not None:
                    n = number(path, f"Выморозка по итогу дня ({p}, {'мясо' if g == 'meat' else 'субпродукты'}), %", lo=0, hi=100, required=False)
                    if n is None and _empty(get(path)) and p != "antipauta":
                        add("info", path, f"Выморозка по итогу дня ({p}, {'мясо' if g == 'meat' else 'субпродукты'}) не задана: используется значение редактора по умолчанию")
            for r in OTHER_ROWS:
                base = f"act_editor.other.{p}.{r}"
                if get("act_editor.other") is None:
                    break
                number(base + ".adult", f"Вес на единицу ({p}, {r}), взрослый", lo=0, lo_incl=False, required=False)
                number(base + ".calf", f"Вес на единицу ({p}, {r}), телёнок", lo=0, lo_incl=False, required=False)
                number(base + ".pct", f"Выморозка от парного ({p}, {r}), %", lo=0, hi=100, required=False)
    out.sort(key=lambda p: LEVELS[p["level"]])
    return out


def summary(problems):
    return {"errors": sum(p["level"] == "error" for p in problems), "warnings": sum(p["level"] == "warn" for p in problems),
            "infos": sum(p["level"] == "info" for p in problems)}


@router.get("/admin/api/rules/check")
def api_check_saved():
    probs = check(rules.load())
    return JSONResponse({"ok": True, "problems": probs, **summary(probs)})


@router.post("/admin/api/rules/check")
async def api_check_form(request: Request):
    """Проверяет присланные значения (то, что сейчас в форме, ещё не сохранённое)."""
    try:
        data = await request.json()
    except ValueError:
        return JSONResponse({"ok": False, "error": "Ожидается JSON"}, status_code=400)
    probs = check(data)
    return JSONResponse({"ok": True, "problems": probs, **summary(probs)})
