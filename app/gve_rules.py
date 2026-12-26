"""Правила режима ГВЭ: ВСЭ (показатели, нормативные тексты, заключения) и автозаполнение бирок и весов оленей из описи.

Значения по умолчанию лежат здесь; в rules.json они появляются после первого сохранения раздела «Правила».
Всё, что задано в rules.json (ключи vse и autofill), перекрывает значения по умолчанию.
"""
import json
from copy import deepcopy

from . import rules

# Пустое «Фактическое значение» = взять текст из поля «нормативные значения» формы «Добавление показателя».
FROM_NORM = ""

CARCASS_INDICATOR = "наличие патологоанатомических изменений"
OK = "Соответствует НД"
DOUBT = "Сомнительно"
FOOD = "Реализация в пищу людям"
HEAVY = "Реализация в пищу людям после лабораторного подтверждения на концентрацию тяжелых металлов"
STORE = "Для хранения и реализации"
DEACTIVATE = "Обезвреживание, промышленная переработка"

VSE_NAMES = {
    "carcass_free": "Туши, овал (свободная реализация)",
    "carcass_finnoz": "Туши, финноз",
    "carcass_provarka": "Туши, проварка",
    "carcass_util": "Туши, утиль",
    "tongue": "Языки",
    "heart": "Сердце",
    "liver": "Печень",
    "kidney": "Почки",
    "hide": "Шкуры",
    "kamus": "Камус",
}


def _row(indicator, fact, result, conclusion):
    return {"indicator": indicator, "fact": fact, "result": result, "conclusion": conclusion}


VSE_DEFAULTS = {
    "carcass_free": _row(CARCASS_INDICATOR,
                         "отсутствуют опухоли и патологические изменения, не обнаружено наличие цистицерков", OK, FOOD),
    "carcass_finnoz": _row(CARCASS_INDICATOR, "обнаружено наличие цистицерков", DOUBT, DEACTIVATE),
    "carcass_provarka": _row(CARCASS_INDICATOR,
                             "обнаружены изменения, отсутствие внешних и внутренних жировых отложений, "
                             "уменьшение мышечной массы вследствие ВНБ", DOUBT, DEACTIVATE),
    "carcass_util": _row(CARCASS_INDICATOR,
                         "обнаружено наличие цистицерков, обнаружены изменения, отсутствие внешних и внутренних "
                         "жировых отложений, уменьшение мышечной массы вследствие ВНБ", DOUBT,
                         "Утилизация, для производства кормов непродуктивным животным"),
    "tongue": _row("органолептические показатели языков", FROM_NORM, OK, FOOD),
    "heart": _row("органолептические показатели сердца", FROM_NORM, OK, FOOD),
    "liver": _row("органолептические показатели печени", FROM_NORM, OK, HEAVY),
    "kidney": _row("органолептические показатели почек", FROM_NORM, OK, HEAVY),
    "hide": _row("органолептическое исследование шкур", FROM_NORM, OK, STORE),
    "kamus": _row("органолептическое исследование шкур", FROM_NORM, OK, STORE),
}

AUTOFILL_DEFAULTS = {
    "weights": {"calf": 40, "female": 70, "male": 105},
    "spread_percent": 8,
    "calf_max_months": 7,
    "deviation_warn_percent": 10,
    "ranges": {"calf": {"lo": 35, "hi": 45}, "female": {"lo": 60, "hi": 80}, "male": {"lo": 90, "hi": 125}},
}


def _merge(base, over):
    out = deepcopy(base)
    if isinstance(over, dict):
        for key, val in over.items():
            if isinstance(val, dict) and isinstance(out.get(key), dict):
                out[key] = _merge(out[key], val)
            else:
                out[key] = deepcopy(val)
    return out


def vse_rules():
    """Правила ВСЭ: значения по умолчанию, перекрытые rules.json."""
    return _merge(VSE_DEFAULTS, rules.get("vse", {}))


def vse_for(key):
    """Правило ВСЭ для вида продукции (ключ из VSE_NAMES) или None."""
    return vse_rules().get(key)


def fact_text(key, norm_text=""):
    """Текст для поля «Фактическое значение»: из правила, а если там пусто, то «нормативные значения» формы."""
    rule = vse_for(key)
    if rule is None:
        return None
    return rule["fact"] or (norm_text or "").strip()


def autofill_params():
    """Параметры автозаполнения бирок и весов: значения по умолчанию, перекрытые rules.json."""
    return _merge(AUTOFILL_DEFAULTS, rules.get("autofill", {}))


EXTRA_JS = r"""const GVE_DEF=__DEF__;
const GVE_VSE=__NAMES__;
function gp(p){const v=getp(R,p);return v==null?getp(GVE_DEF,p):v}
function gtxt(p){return `<input data-path="${p}" data-type="text" value="${esc(gp(p))}">`}
function gnum(label,p){return `<label>${label}<input type="number" step="any" data-path="${p}" data-type="number" data-label="${esc(label)}" value="${esc(gp(p))}"></label>`}
function gveExtra(){
 const rows=GVE_VSE.map(([k,n])=>`<tr><td>${n}</td><td>${gtxt('vse.'+k+'.indicator')}</td><td>${gtxt('vse.'+k+'.fact')}</td><td>${gtxt('vse.'+k+'.result')}</td><td>${gtxt('vse.'+k+'.conclusion')}</td></tr>`).join('');
 const vse=gveSec0('vse','ВСЭ',tag(false,'будет применяться'),
  `<small>Что выбрать и вписать в форме «Добавление показателя». Если «Фактическое значение» пустое, берётся текст из поля «нормативные значения» этой формы.</small>
   <table class="dt"><thead><tr><th>Продукция</th><th>Показатель</th><th>Фактическое значение</th><th>Результат</th><th>Заключение</th></tr></thead><tbody>${rows}</tbody></table>`);
 const auto=gveSec0('auto','Автозаполнение бирок и весов',tag(false,'будет применяться'),
  `<small>Бирки, пол и возраст берутся из загруженной описи. Вес по описи не заполняется, он рассчитывается из веса по акту по этим параметрам.</small>
   <h4>Базовый вес, кг</h4><div class="row">${gnum('Телёнок','autofill.weights.calf')}${gnum('Самка','autofill.weights.female')}${gnum('Самец','autofill.weights.male')}</div>
   <h4>Расчёт</h4><div class="row">${gnum('Случайный разброс веса, ±%','autofill.spread_percent')}${gnum('Телёнок: возраст не более, месяцев','autofill.calf_max_months')}${gnum('Предупреждать при отклонении от веса по акту более, %','autofill.deviation_warn_percent')}</div>
   <h4>Ориентировочные диапазоны, кг (справочно)</h4><div class="row">${gnum('Телёнок от','autofill.ranges.calf.lo')}${gnum('Телёнок до','autofill.ranges.calf.hi')}${gnum('Самка от','autofill.ranges.female.lo')}${gnum('Самка до','autofill.ranges.female.hi')}${gnum('Самец от','autofill.ranges.male.lo')}${gnum('Самец до','autofill.ranges.male.hi')}</div>`);
 return vse+auto}
"""


def extra_js():
    """JS для страницы /admin в режиме ГВЭ: функции gveExtra() и gveSec0() с разделами «ВСЭ» и «Автозаполнение»."""
    defaults = {"vse": VSE_DEFAULTS, "autofill": AUTOFILL_DEFAULTS}
    return (EXTRA_JS.replace("__DEF__", json.dumps(defaults, ensure_ascii=False))
            .replace("__NAMES__", json.dumps([[k, v] for k, v in VSE_NAMES.items()], ensure_ascii=False)))


# Порядок проставления ВСЭ: строго по этому перечню, но только то, что есть в акте.
VSE_ORDER = ("carcass_free", "carcass_finnoz", "carcass_provarka", "carcass_util",
             "tongue", "heart", "liver", "kidney", "hide", "kamus")
# Названия строк акта (как в act_store.act_rows_for), на которые ставится ВСЭ. Только точные совпадения:
# «Язык финноз», «Печень финноз», «Шкуры подкожный овод» и т.п. сюда не входят.
_ROW_KEYS = {"оленина, овал": "carcass_free", "оленина, финноз": "carcass_finnoz",
             "оленина, проварка": "carcass_provarka", "оленина, утиль": "carcass_util",
             "язык": "tongue", "сердце": "heart", "печень": "liver", "почки": "kidney",
             "шкуры, овал «»": "hide", "камус": "kamus"}


def vse_key_for_row(name):
    """Вид продукции для ВСЭ (ключ из VSE_NAMES) по названию строки акта или None."""
    return _ROW_KEYS.get(" ".join(str(name or "").lower().split()))


def vse_queue(rows):
    """Очередь ВСЭ по строкам акта (парное: qty_d, w_d): только продукция с весом, в порядке VSE_ORDER, внутри вида - как в акте."""
    found = []
    for name, row in (rows or {}).items():
        key = vse_key_for_row(name)
        weight = (row or {}).get("w_d")
        if key and isinstance(weight, (int, float)) and weight > 0:
            found.append({"key": key, "title": VSE_NAMES[key], "row": name, "qty": row.get("qty_d"), "weight": weight})
    return sorted(found, key=lambda item: VSE_ORDER.index(item["key"]))
