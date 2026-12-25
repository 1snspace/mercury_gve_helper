"""План дня: какие транзакции нужно оформить и какие уже готовы.

Транзакция = убойник + владелец + часть. Частей три (по шаблонам убойника):
  fresh   - «Парное»: переработка живых оленей в парное мясо, одна транзакция на владельца;
  food    - «Заморозка пищевая»;
  nonfood - «Заморозка непищевая» (деление на пищевую и непищевую часть есть только у замороженной продукции).
Порядок в очереди внутри дня: убойники в фиксированном порядке (Антипаюта, Гыда, Тазовский), в убойнике акты по порядку загрузки,
владельцы по порядку в акте, части: парное, пищевая, непищевая. Страница /plan показывает дерево «убойник - день - хозяйство»:
у Тазовского владельцы делятся на ООО «Тазовские олени» (частники) и СПК «Тазовский» (бригады), у Антипаюты и Гыды хозяйство одно.

Что нужно оформить, берётся из актов: парное - если в акте есть парные веса владельца, заморозка - только когда в акте уже есть
замороженные веса (пока данные от убойного пункта не пришли, заморозка в плане не появляется).
Что готово, берётся из таблицы plan_done (отметка ставится автоматически после «Автозаполнение» или вручную на странице /plan),
а для дней без такой записи - из прежних отметок «забиты» (парное) и «заморожены» (обе части заморозки).
Отметки «забиты» и «заморожены» этим модулем не меняются.
"""
import datetime
import html
import re

from . import act_store, statuses
from .raw_freeze import _is_frozen
from .template_rules import EXPECTED, FOOD_KINDS, _parse

PARTS = (("fresh", "Парное"), ("food", "Заморозка пищевая"), ("nonfood", "Заморозка непищевая"))
PART_KEYS = tuple(k for k, _ in PARTS)
PART_TITLE = dict(PARTS)
FROZEN_PARTS = ("food", "nonfood")
POINT_ORDER = ("antipauta", "gyda", "tazovsky")
COMPANY_OOO, COMPANY_SPK = "ООО «Тазовские олени»", "СПК «Тазовский»"
COMPANIES = (("ooo", COMPANY_OOO), ("spk", COMPANY_SPK))
COMPANY_CODES = tuple(c for c, _ in COMPANIES)


# Названия шаблонов Меркурия: убойник + хозяйство + часть. Значения ниже - по умолчанию (на 24.12.2026); менять их можно на странице /plan,
# изменённые названия хранятся в таблице plan_templates и важнее значений по умолчанию.
TEMPLATE_GROUPS = (("antipauta", "ooo"), ("gyda", "ooo"), ("tazovsky", "ooo"), ("tazovsky", "spk"))
TEMPLATE_ROWS_PER_PAGE = 20          # сколько шаблонов показывать на странице списка Меркурия при поиске нужного
TEMPLATE_NAME_MAX = 200
DEFAULT_TEMPLATES = {
    ("antipauta", "ooo", "fresh"): "правильное пример",
    ("antipauta", "ooo", "food"): "для семы новый заморозка пищ ноя дек 2026",
    ("antipauta", "ooo", "nonfood"): "для семы заморозка непищ ноя дек 2026",
    ("gyda", "ooo", "fresh"): "9.12 свежее",
    ("gyda", "ooo", "food"): "пищ за 08.12",
    ("gyda", "ooo", "nonfood"): "непищ за 08.12",
    ("tazovsky", "ooo", "fresh"): "Семен всех зарезать",
    ("tazovsky", "ooo", "food"): "заморозка пищ за 2026год",
    ("tazovsky", "ooo", "nonfood"): "заморозка непищ за 2026",
    ("tazovsky", "spk", "fresh"): "свежее за 2026 год",
    ("tazovsky", "spk", "food"): "заморозка пищ 2026 год",
    ("tazovsky", "spk", "nonfood"): "заморозка непищ за 2026 год",
}


def point_rank(point):
    return POINT_ORDER.index(point) if point in POINT_ORDER else len(POINT_ORDER)


def company_of(point, owner_type):
    """Как в отчёте для сверки с бухгалтером: СПК - только бригады Тазовского, всё остальное - ООО."""
    return COMPANY_SPK if point == "tazovsky" and owner_type == "spk" else COMPANY_OOO

SCHEMA = """CREATE TABLE IF NOT EXISTS plan_done(
    point TEXT NOT NULL, day TEXT NOT NULL, owner TEXT NOT NULL, part TEXT NOT NULL,
    done INTEGER NOT NULL, tx TEXT DEFAULT '', updated_at TEXT, PRIMARY KEY (point, day, owner, part))"""


def _conn():
    c = act_store._conn()
    c.execute(SCHEMA)
    c.commit()
    return c


TEMPLATE_SCHEMA = """CREATE TABLE IF NOT EXISTS plan_templates(
    point TEXT NOT NULL, company TEXT NOT NULL, part TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY (point, company, part))"""


def _tconn():
    c = act_store._conn()
    c.execute(TEMPLATE_SCHEMA)
    c.commit()
    return c


def clean_template_name(value):
    """Название для точного поиска в Меркурии: без переводов строки и пробелов по краям, не длиннее TEMPLATE_NAME_MAX."""
    return str(value or "").replace("\r", " ").replace("\n", " ").strip()[:TEMPLATE_NAME_MAX]


def template_names():
    """{(убойник, хозяйство, часть): название}: значения по умолчанию, поверх них - сохранённые."""
    out = dict(DEFAULT_TEMPLATES)
    with _tconn() as c:
        for r in c.execute("SELECT point, company, part, name FROM plan_templates").fetchall():
            if (r["point"], r["company"], r["part"]) in out and r["name"]:
                out[(r["point"], r["company"], r["part"])] = r["name"]
    return out


def set_template_names(updates):
    """updates: {(убойник, хозяйство, часть): название}. Пустое название возвращает значение по умолчанию. Неизвестные ключи пропускаются.
    -> число принятых изменений."""
    n = 0
    with _tconn() as c:
        for key, value in updates.items():
            if key not in DEFAULT_TEMPLATES:
                continue
            name = clean_template_name(value)
            if not name or name == DEFAULT_TEMPLATES[key]:
                c.execute("DELETE FROM plan_templates WHERE point=? AND company=? AND part=?", key)
            else:
                c.execute("INSERT INTO plan_templates(point, company, part, name) VALUES(?,?,?,?) "
                          "ON CONFLICT(point, company, part) DO UPDATE SET name=excluded.name", (*key, name))
            n += 1
    return n


def template_for(point, company_code, part, templates=None):
    return (templates or DEFAULT_TEMPLATES).get((point, company_code, part), "")


def group_title(point, code):
    name = act_store.POINT_NAMES.get(point, point)
    return name if point != "tazovsky" else f"{name} · {dict(COMPANIES)[code]}"


# ------------------------------------------------------------------ живой вес животных (для зарезки)
# Суммарный вес животных по ВСД на входную партию в актах не указан: его вводят на странице /plan по владельцу и дню.
# При добавлении сырья («живые животные») расширение вписывает его само; пустой вес - ввод вручную, как раньше.
WEIGHT_MAX = 100000.0
WEIGHTS_SCHEMA = """CREATE TABLE IF NOT EXISTS plan_weights(
    point TEXT NOT NULL, day TEXT NOT NULL, owner TEXT NOT NULL, weight REAL NOT NULL, PRIMARY KEY (point, day, owner))"""


def _wconn():
    c = act_store._conn()
    c.execute(WEIGHTS_SCHEMA)
    c.commit()
    return c


def parse_weight(text):
    """'3 333,5 кг' -> (3333.5, None); пусто -> (None, None); непонятно или вне пределов -> (None, 'причина')."""
    s = str(text if text is not None else "").replace("\u00a0", " ").strip().lower()
    if s.endswith("кг"):
        s = s[:-2]
    s = s.replace(" ", "").replace(",", ".")
    if not s:
        return None, None
    try:
        v = float(s)
    except ValueError:
        return None, "не число"
    if v != v or v <= 0 or v > WEIGHT_MAX:
        return None, f"вес должен быть больше 0 и не больше {int(WEIGHT_MAX)} кг"
    return round(v, 3), None


def fmt_weight(v):
    """3333.0 -> '3333', 3333.5 -> '3333,5'"""
    if v is None:
        return ""
    return (f"{v:.3f}".rstrip("0").rstrip(".")).replace(".", ",")


def live_weights():
    with _wconn() as c:
        return {(r["point"], r["day"], r["owner"]): r["weight"] for r in c.execute("SELECT point, day, owner, weight FROM plan_weights")}


def live_weight(point, day, owner):
    return live_weights().get((point, day, owner))


def parse_weight_form(keys, values):
    """Параллельные списки полей формы: wk = 'убойник|день|владелец', wv = введённый вес -> {(убойник, день, владелец): текст}."""
    out = {}
    for k, v in zip(keys or [], values or []):
        parts = str(k).split("|", 2)
        if len(parts) != 3:
            continue
        point, day, owner = parts
        if point in POINT_ORDER and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and 0 < len(owner) <= 200:
            out[(point, day, owner)] = v
    return out


def set_live_weights(updates):
    """{(убойник, день, владелец): текст}: число сохраняется, пусто стирает, непонятное пропускается и попадает в bad.
    -> {'saved': n, 'cleared': n, 'bad': [(ключ, причина)]}"""
    res = {"saved": 0, "cleared": 0, "bad": []}
    with _wconn() as c:
        for key, text in updates.items():
            v, err = parse_weight(text)
            if err:
                res["bad"].append((key, err))
            elif v is None:
                if c.execute("DELETE FROM plan_weights WHERE point=? AND day=? AND owner=?", key).rowcount:
                    res["cleared"] += 1
            else:
                c.execute("INSERT INTO plan_weights(point, day, owner, weight) VALUES(?,?,?,?) "
                          "ON CONFLICT(point, day, owner) DO UPDATE SET weight=excluded.weight", (*key, v))
                res["saved"] += 1
    return res


def missing_weights(items, point, day, company=""):
    """Владельцы, у которых парное ещё не оформлено, а живой вес не введён (company - только это хозяйство)."""
    return [it for it in items if it["point"] == point and it["day"] == day and it["part"] == "fresh" and not it["done"] and it["live_weight"] is None
            and (not company or it["company_code"] == company)]


# ------------------------------------------------------------------ запуск очереди в Меркурии
# Режимы: «зарезка» - только парное, «заморозка» - пищевая и непищевая часть. Очередь - то, что выбрано в дереве страницы /plan:
# убойник и день, а если выбрано хозяйство (ООО «Тазовские олени» или СПК «Тазовский») - только оно, то есть один акт целиком.
# Запрос хранится в таблице plan_run (одна строка), расширение забирает его на странице Меркурия и начинает по кнопке.
MODES = {"fresh": ("Зарезка", ("fresh",)), "frozen": ("Заморозка", ("food", "nonfood"))}
RUN_SCHEMA = """CREATE TABLE IF NOT EXISTS plan_run(
    id INTEGER PRIMARY KEY CHECK (id = 1), point TEXT NOT NULL, day TEXT NOT NULL, mode TEXT NOT NULL, created_at TEXT,
    company TEXT NOT NULL DEFAULT '')"""


def _rconn():
    c = act_store._conn()
    c.execute(RUN_SCHEMA)
    if "company" not in {r["name"] for r in c.execute("PRAGMA table_info(plan_run)").fetchall()}:      # таблица создана до выбора хозяйства
        c.execute("ALTER TABLE plan_run ADD COLUMN company TEXT NOT NULL DEFAULT ''")
    c.commit()
    return c


def run_items(point, day, mode, items=None, company=""):
    """Неоформленные транзакции запуска в порядке очереди: у каждого владельца пищевая часть раньше непищевой.
    company - код хозяйства (ooo или spk): только оно; пусто - все хозяйства убойника за день."""
    parts = MODES[mode][1]
    items = plan(day) if items is None else items
    return [it for it in items if it["point"] == point and it["day"] == day and it["part"] in parts and not it["done"]
            and (not company or it["company_code"] == company)]


def mode_counts(items, point, day, company=""):
    """{режим: сколько ещё не оформлено} по убойнику, дню и (если задано) хозяйству."""
    return {m: len(run_items(point, day, m, items, company)) for m in MODES}


def set_run(point, day, mode, company=""):
    """Запомнить запрос на запуск. False, если нечего запускать (нет такого режима или все транзакции уже готовы).
    company - код хозяйства, выбранного в дереве: очередь берёт только его; неизвестный код значит «все хозяйства»."""
    company = company if company in COMPANY_CODES else ""
    if point not in POINT_ORDER or mode not in MODES or not run_items(point, day, mode, None, company):
        return False
    now = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    with _rconn() as c:
        c.execute("""INSERT INTO plan_run(id, point, day, mode, created_at, company) VALUES(1,?,?,?,?,?)
                     ON CONFLICT(id) DO UPDATE SET point=excluded.point, day=excluded.day, mode=excluded.mode, created_at=excluded.created_at,
                                                   company=excluded.company""",
                  (point, day, mode, now, company))
    return True


def get_run():
    with _rconn() as c:
        r = c.execute("SELECT point, day, mode, created_at, company FROM plan_run WHERE id=1").fetchone()
    if not r:
        return None
    company = r["company"] if r["company"] in COMPANY_CODES else ""
    point_name = act_store.POINT_NAMES.get(r["point"], r["point"])
    company_title = dict(COMPANIES).get(company, "")
    return {"point": r["point"], "point_name": point_name, "day": r["day"], "mode": r["mode"], "mode_title": MODES[r["mode"]][0],
            "created_at": r["created_at"], "company": company, "company_title": company_title,
            "scope_name": f"{point_name} · {company_title}" if company_title else point_name}


def clear_run():
    with _rconn() as c:
        c.execute("DELETE FROM plan_run")


def queue_payload(items=None):
    """Что получает расширение: запрос и транзакции, которые ещё не оформлены (на момент запроса)."""
    run = get_run()
    if not run:
        return {"run": None, "items": [], "rows_per_page": TEMPLATE_ROWS_PER_PAGE}
    its = run_items(run["point"], run["day"], run["mode"], items, run["company"])
    run = dict(run, total=len(its))
    return {"run": run, "items": [{k: it[k] for k in ("n", "point", "point_name", "day", "owner", "label", "company", "part", "part_title",
                                                       "template", "act_id", "act_scope", "act_label", "heads", "live_weight")} for it in its],
            "rows_per_page": TEMPLATE_ROWS_PER_PAGE}


def set_done(point, day, owner, part, done=True, tx=""):
    """Поставить или снять отметку «транзакция оформлена»."""
    if part not in PART_KEYS:
        raise ValueError(f"неизвестная часть: {part!r}")
    now = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    with _conn() as c:
        c.execute("""INSERT INTO plan_done(point, day, owner, part, done, tx, updated_at) VALUES(?,?,?,?,?,?,?)
                     ON CONFLICT(point, day, owner, part) DO UPDATE SET done=excluded.done, tx=excluded.tx, updated_at=excluded.updated_at""",
                  (point, day, owner, part, int(bool(done)), str(tx or ""), now))


def explicit_marks():
    with _conn() as c:
        rows = c.execute("SELECT point, day, owner, part, done, tx, updated_at FROM plan_done").fetchall()
    return {(r["point"], r["day"], r["owner"], r["part"]): {"done": bool(r["done"]), "tx": r["tx"], "updated_at": r["updated_at"]} for r in rows}


def old_marks():
    """Прежние отметки: {(убойник, день, владелец): (забиты, заморожены)}."""
    return {(d["point"], d["day"], o["owner"]): (o["slaughtered"], o["frozen"]) for d in statuses.days() for o in d["owners"]}


# ------------------------------------------------------------------ что нужно оформить
def classify_lines(lines, frozen=None):
    """Какая это транзакция по строкам вырабатываемой продукции. frozen - решение расширения (как для отметки «Заморожены»);
    без него определяется по названиям строк. -> {frozen: bool, parts: [...]}"""
    parsed = _parse(lines or [])
    kinds = {p["kind"] for p in parsed if p["kind"]}
    if not kinds:
        return {"frozen": bool(frozen), "parts": []}
    if frozen is None:
        frozen = _is_frozen(parsed)
    if not frozen:
        return {"frozen": False, "parts": ["fresh"]}
    parts = []
    if kinds & FOOD_KINDS:
        parts.append("food")
    if kinds - FOOD_KINDS:
        parts.append("nonfood")
    return {"frozen": True, "parts": parts}


def owner_needs(act):
    """Что нужно оформить по акту одного владельца: {часть: {positions, kg, pieces}}."""
    fresh = {k: act_store.act_item(act, k[0], k[1], False) for k in EXPECTED}
    frozen = {k: act_store.act_item(act, k[0], k[1], True) for k in EXPECTED}
    needs = {}

    def add(part, k, item):
        n = needs.setdefault(part, {"positions": 0, "kg": 0.0, "pieces": 0})
        n["positions"] += 1
        if k[0] == "kamus":
            n["pieces"] += int(round(item["volume"]))
        else:
            n["kg"] = round(n["kg"] + item["volume"], 2)

    for k in EXPECTED:
        if (fresh[k] or {}).get("volume"):
            add("fresh", k, fresh[k])
    if any((frozen[k] or {}).get("w_f") for k in EXPECTED):          # замороженные веса в акте уже есть
        for k in EXPECTED:
            if (frozen[k] or {}).get("volume"):
                add("food" if k[0] in FOOD_KINDS else "nonfood", k, frozen[k])
    return needs


def act_heads(rows):
    """Число голов владельца по акту (так же его берёт «Добавить сырьё»); None, если в акте нет."""
    v = (rows.get("Северный олень (всего)") or {}).get("qty_d") or (rows.get("Головы") or {}).get("qty_d")
    return int(v) if v else None


def collect_acts(day=None, since=None):
    """Акты (по порядку загрузки) с владельцами и тем, что по ним нужно оформить. day - один день, since - начиная с даты."""
    out = []
    for a in sorted(act_store.list_acts(), key=lambda x: (x["date"], point_rank(x["point"]), x["id"])):
        if (day and a["date"] != day) or (since and a["date"] < since):
            continue
        scopes = a["scopes"]
        real = [s for s in scopes if not statuses.is_total(s["key"])] or scopes
        owners = []
        for s in real:
            act = act_store.get_act(a["id"], s["key"])
            needs = owner_needs(act)
            act_label = a["label"] + (f" · {s['label']}" if s["label"] and not statuses.is_total(s["key"]) else "")   # как подпись акта в окне расширения
            owners.append({"key": s["key"], "label": s["label"] or "Все владельцы", "owner_type": s["owner_type"], "needs": needs, "act_label": act_label,
                           "heads": act_heads((act or {}).get("rows") or {})})
        out.append({"id": a["id"], "point": a["point"], "date": a["date"], "label": a["label"], "owners": owners})
    return out


# ------------------------------------------------------------------ что уже готово
def _resolve(point, day, owner, part, marks, explicit):
    e = explicit.get((point, day, owner, part))
    if e is not None:
        return e["done"], "plan", e["updated_at"] or ""
    slaughtered, frozen = marks.get((point, day, owner), (False, False))
    if part == "fresh":
        return (True, "mark", "") if slaughtered else (False, "", "")
    # отметка «заморожены» одна на обе части: верим ей, только пока по этому владельцу нет собственных записей о частях заморозки
    if frozen and not any((point, day, owner, p) in explicit for p in FROZEN_PARTS):
        return True, "mark", ""
    return False, "", ""


def build_plan(acts, marks, explicit, templates=None, weights=None):
    """Очередь транзакций: [{n, point, day, owner, label, part, part_title, positions, kg, pieces, done, source, updated_at, next}]; чистая функция."""
    items = []
    for a in acts:
        for o in a["owners"]:
            for part in PART_KEYS:
                need = o["needs"].get(part)
                if not need:
                    continue
                done, source, when = _resolve(a["point"], a["date"], o["key"], part, marks, explicit)
                company = company_of(a["point"], o["owner_type"])
                items.append({"n": 0, "act_id": a["id"], "act_scope": o["key"], "act_label": o["act_label"], "point": a["point"], "point_name": act_store.POINT_NAMES.get(a["point"], a["point"]),
                              "day": a["date"], "owner": o["key"], "label": o["label"], "owner_type": o["owner_type"],
                              "company": company, "company_code": dict((v, k) for k, v in COMPANIES)[company],
                              "template": template_for(a["point"], dict((v, k) for k, v in COMPANIES)[company], part, templates),
                              "part": part, "part_title": PART_TITLE[part], "positions": need["positions"], "kg": need["kg"],
                              "pieces": need["pieces"], "done": done, "source": source, "updated_at": when, "next": False,
                              "heads": o.get("heads") if part == "fresh" else None,
                              "live_weight": (weights or {}).get((a["point"], a["date"], o["key"])) if part == "fresh" else None})
    seen_days = {}
    for it in items:
        seen_days[it["day"]] = seen_days.get(it["day"], 0) + 1
        it["n"] = seen_days[it["day"]]
    for day in seen_days:
        first = next((it for it in items if it["day"] == day and not it["done"]), None)
        if first:
            first["next"] = True
    return items


def plan(day=None, since=None):
    return build_plan(collect_acts(day, since), old_marks(), explicit_marks(), template_names(), live_weights())


def days_summary(items):
    """[{day, total, done, open}] - новые сверху."""
    days = {}
    for it in items:
        d = days.setdefault(it["day"], {"day": it["day"], "total": 0, "done": 0})
        d["total"] += 1
        d["done"] += int(it["done"])
    out = [{**d, "open": d["total"] - d["done"]} for d in days.values()]
    return sorted(out, key=lambda d: d["day"], reverse=True)


def default_day(summary):
    """Ближайший к сегодняшнему день с неоформленными транзакциями, иначе последний день с актами."""
    open_days = [d["day"] for d in summary if d["open"]]
    if open_days:
        return open_days[0]
    return summary[0]["day"] if summary else None


def record_done(data):
    """Расширение сообщает, что транзакция оформлена: {actId, actScope, lines, frozen, tx}. -> {ok, label, parts} или {error}."""
    act = act_store.get_act(int(data["actId"]), data.get("actScope") or None) if data.get("actId") else None
    if not act:
        return {"error": "Акт не найден"}
    cls = classify_lines(data.get("lines"), data.get("frozen"))
    if not cls["parts"]:
        return {"error": "Не удалось определить часть транзакции (нет распознанных строк продукции)"}
    for part in cls["parts"]:
        set_done(act["point"], act["date"], act["scope"], part, True, data.get("tx") or "")
    return {"ok": True, "label": act["label"], "parts": cls["parts"]}


def mark_item(point, day, owner, part, done):
    """Ручная отметка со страницы /plan: работает только для транзакций, которые есть в плане дня."""
    if not any(it["point"] == point and it["owner"] == owner and it["part"] == part for it in plan(day)):
        return False
    set_done(point, day, owner, part, done)
    return True


# ------------------------------------------------------------------ дерево «убойник - день - хозяйство»
def _count(items):
    done = sum(1 for it in items if it["done"])
    return {"total": len(items), "done": done, "open": len(items) - done}


def build_tree(items):
    """[{point, point_name, total, done, open, days: [{day, ..., companies: [{code, company, ...}]}]}]; убойники в фиксированном порядке, дни новые сверху."""
    tree = []
    for p in sorted({it["point"] for it in items}, key=point_rank):
        p_items = [it for it in items if it["point"] == p]
        days = []
        for d in sorted({it["day"] for it in p_items}, reverse=True):
            d_items = [it for it in p_items if it["day"] == d]
            comps = [{"code": code, "company": name, **_count(c)}
                     for code, name in COMPANIES for c in [[it for it in d_items if it["company_code"] == code]] if c]
            days.append({"day": d, **_count(d_items), "companies": comps})
        tree.append({"point": p, "point_name": act_store.POINT_NAMES.get(p, p), **_count(p_items), "days": days})
    return tree


def filter_items(items, point="", day="", company=""):
    return [it for it in items if (not point or it["point"] == point) and (not day or it["day"] == day)
            and (not company or it["company_code"] == company)]


def resolve_selection(items, point="", day="", company=""):
    """Приводит выбор в дереве к допустимому: неизвестный убойник, день или хозяйство заменяются значениями по умолчанию."""
    if not any(it["point"] == point for it in items):
        point = ""
    scope = filter_items(items, point)
    days = days_summary(scope)
    if day not in {d["day"] for d in days}:
        day = default_day(days) or ""
    if not any(it["day"] == day and it["company_code"] == company for it in scope):
        company = ""
    return {"point": point, "day": day, "company": company}


# ------------------------------------------------------------------ страница
def _e(s):
    return html.escape(str(s), quote=True)


def _fdate(iso):
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def _need_text(it):
    parts = [f"позиций: {it['positions']}"]
    if it["kg"]:
        parts.append(f"{it['kg']:,.2f} кг".replace(",", " "))
    if it["pieces"]:
        parts.append(f"{it['pieces']} шт")
    return " · ".join(parts)


def _status(it):
    if it["done"]:
        note = " (по прежней отметке)" if it["source"] == "mark" else (f" {_e(it['updated_at'])}" if it["updated_at"] else "")
        return f"<span class='ok'>✔ готово</span><small>{note}</small>"
    return "<b class='nx'>▶ следующая</b>" if it["next"] else "в очереди"


def _action(it, sel):
    fields = "".join(f"<input type='hidden' name='{k}' value='{_e(it[k])}'>" for k in ("point", "day", "owner", "part"))
    fields += f"<input type='hidden' name='vp' value='{_e(sel['point'])}'><input type='hidden' name='vc' value='{_e(sel['company'])}'>"
    label, value = ("Снять отметку", "0") if it["done"] else ("Отметить готовой", "1")
    return (f"<form method='post' action='/plan/mark' style='margin:0'>{fields}<input type='hidden' name='done' value='{value}'>"
            f"<button>{label}</button></form>")


def plan_link(point="", day="", company=""):
    q = "&".join(f"{k}={v}" for k, v in (("point", point), ("day", day), ("company", company)) if v)
    return "/plan" + (f"?{q}" if q else "")


def _progress(n):
    return f"<small>{n['done']}/{n['total']}</small>"


def _tree_html(tree, sel):
    out = []
    for p in tree:
        p_open = " open" if p["point"] == sel["point"] or (not sel["point"] and any(d["day"] == sel["day"] for d in p["days"])) else ""
        days = []
        for d in p["days"]:
            is_sel = d["day"] == sel["day"] and sel["point"] == p["point"]
            comps = "".join(
                f"<li class='{'sel' if is_sel and sel['company'] == c['code'] else ''}'>"
                f"<a href='{plan_link(p['point'], d['day'], c['code'])}'>{_e(c['company'])}</a> {_progress(c)}</li>"
                for c in d["companies"])
            days.append(f"<li><details{' open' if is_sel else ''}><summary class='{'sel' if is_sel and not sel['company'] else ''}'>"
                        f"<a href='{plan_link(p['point'], d['day'])}'>{_fdate(d['day'])}</a> {_progress(d)}"
                        f"{'' if d['open'] else ' <span class=ok>✔</span>'}</summary><ul>{comps}</ul></details></li>")
        out.append(f"<li><details{p_open}><summary><b>{_e(p['point_name'])}</b> {_progress(p)}</summary><ul>{''.join(days)}</ul></details></li>")
    return f"<ul class='tree'>{''.join(out)}</ul>"


def field_name(point, code, part):
    return f"t_{point}_{code}_{part}"


def parse_template_form(form):
    """Поля формы t_<убойник>_<хозяйство>_<часть> -> {(убойник, хозяйство, часть): название}; чужие поля пропускаются."""
    out = {}
    for point, code in TEMPLATE_GROUPS:
        for part in PART_KEYS:
            name = field_name(point, code, part)
            if name in form:
                out[(point, code, part)] = form[name]
    return out


def _templates_html(templates, sel):
    head = "".join(f"<th>{_e(t)}</th>" for _, t in PARTS)
    rows = ""
    for point, code in TEMPLATE_GROUPS:
        cells = "".join(
            f"<td><input name='{field_name(point, code, part)}' value='{_e(template_for(point, code, part, templates))}' "
            f"maxlength='{TEMPLATE_NAME_MAX}' style='width:100%;box-sizing:border-box'></td>" for part in PART_KEYS)
        rows += f"<tr><th style='text-align:left'>{_e(group_title(point, code))}</th>{cells}</tr>"
    return ("<details id='templates' style='margin-top:20px'><summary><b>Шаблоны в Меркурии</b> "
            "<small>(как называются шаблоны, из которых создаются транзакции)</small></summary>"
            "<form method='post' action='/plan/templates'>"
            f"<input type='hidden' name='day' value='{_e(sel['day'])}'><input type='hidden' name='vp' value='{_e(sel['point'])}'>"
            f"<input type='hidden' name='vc' value='{_e(sel['company'])}'>"
            "<p>Название должно совпадать с названием шаблона в Меркурии: по нему шаблон ищется на странице «Шаблоны» "
            f"(на странице показывается по {TEMPLATE_ROWS_PER_PAGE} шаблонов). Пустое поле возвращает название по умолчанию.</p>"
            f"<table style='width:100%'><tr><th></th>{head}</tr>{rows}</table><p><button>Сохранить названия</button></p></form></details>")


def _runbar_html(items, sel, run):
    pending = ""
    if run:
        pending = (f"<p class='runpending'>⏳ Ждёт запуска в Меркурии: <b>{_e(run.get('scope_name') or run['point_name'])} · {_fdate(run['day'])} · {_e(run['mode_title'].lower())}</b> "
                   f"(осталось {_e(run.get('total', ''))}). Откройте в Меркурии список шаблонов: в окне расширения появится кнопка начала. "
                   "<form method='post' action='/plan/run/clear' style='display:inline'>"
                   f"<input type='hidden' name='day' value='{_e(sel['day'])}'><input type='hidden' name='vp' value='{_e(sel['point'])}'>"
                   f"<input type='hidden' name='vc' value='{_e(sel['company'])}'><button>Отменить</button></form></p>")
    if not sel["point"]:
        return pending + "<p><small>Чтобы запустить очередь, выберите в дереве убойника и день.</small></p>"
    counts = mode_counts(items, sel["point"], sel["day"], sel["company"])
    company_title = dict(COMPANIES).get(sel["company"], "")
    scope = f"только {company_title}" if company_title else "все владельцы дня"
    buttons = ""
    for mode, (title, _) in MODES.items():
        n = counts[mode]
        buttons += (f"<form method='post' action='/plan/run' style='display:inline'><input type='hidden' name='point' value='{_e(sel['point'])}'>"
                    f"<input type='hidden' name='day' value='{_e(sel['day'])}'><input type='hidden' name='mode' value='{mode}'>"
                    f"<input type='hidden' name='vp' value='{_e(sel['point'])}'><input type='hidden' name='vc' value='{_e(sel['company'])}'>"
                    f"<button{'' if n else ' disabled'}>▶ {title}: осталось {n}</button></form> ")
    return (pending + f"<p class='runbar'><b>Запуск в Меркурии</b> ({_e(act_store.POINT_NAMES.get(sel['point'], sel['point']))} · {_fdate(sel['day'])}, "
            f"{scope}): {buttons}</p>")


def _weights_html(items, sel, saved_weights):
    """Таблица ввода живого веса: парное по убойнику и дню, оба хозяйства вместе (веса вводят сразу на день, очередь берёт выбранное хозяйство)."""
    if not sel["point"]:
        return ""
    rows = [it for it in items if it["point"] == sel["point"] and it["day"] == sel["day"] and it["part"] == "fresh"]
    if not rows:
        return ""
    body = ""
    for it in rows:
        key = f"{it['point']}|{it['day']}|{it['owner']}"
        mark = " <small>✔ оформлено</small>" if it["done"] else ""
        body += (f"<tr><td>{_e(it['label'])}</td><td>{_e(it['company'])}</td><td>{'' if it['heads'] is None else it['heads']}</td>"
                 f"<td><input type='hidden' name='wk' value='{_e(key)}'><input name='wv' value='{_e(fmt_weight(it['live_weight']))}' size='10' "
                 f"inputmode='decimal' placeholder='вручную'>{mark}</td></tr>")
    miss = missing_weights(items, sel["point"], sel["day"])
    note = (f"<p class='warnline'>⚠ Не введён вес: {_e(', '.join(i['label'] for i in miss))}. На шаге «Добавить сырьё» скрипт остановится и будет ждать ввода вручную.</p>"
            if miss else "")
    return (f"<details id='weights' open style='margin:10px 0'><summary><b>Живой вес животных (для парного)</b> "
            f"<small>({_e(act_store.POINT_NAMES.get(sel['point'], sel['point']))} · {_fdate(sel['day'])})</small></summary>"
            f"{'<p class=ok>✔ Веса сохранены.</p>' if saved_weights else ''}"
            "<form method='post' action='/plan/weights'>"
            f"<input type='hidden' name='day' value='{_e(sel['day'])}'><input type='hidden' name='vp' value='{_e(sel['point'])}'>"
            f"<input type='hidden' name='vc' value='{_e(sel['company'])}'>"
            "<p><small>Суммарный вес животных из входного ВСД (в акте его нет). Скрипт впишет его при добавлении сырья; пустое поле - ввод вручную.</small></p>"
            f"<table><tr><th>Владелец</th><th>Хозяйство</th><th>Голов по акту</th><th>Живой вес, кг</th></tr>{body}</table>{note}"
            "<p><button>Сохранить веса</button></p></form></details>")


def page_html(items, tree, sel, style="", templates=None, saved=False, run=None, saved_weights=False):
    head = f"<!doctype html><meta charset='utf-8'><title>План дня</title>{style}<p><a href='/admin'>← на главную</a></p>"
    if not sel.get("day"):
        return head + "<h1>План дня</h1><p class='err'>Загруженных актов нет.</p>"
    shown = filter_items(items, sel["point"], sel["day"], sel["company"])
    day_items = [it for it in items if it["day"] == sel["day"]]            # номер в очереди и «следующая» считаются по всему дню
    cnt = _count(shown)
    where = " · ".join(x for x in (
        next((p["point_name"] for p in tree if p["point"] == sel["point"]), "все убойники"),
        dict(COMPANIES).get(sel["company"], "")) if x)
    rows = "".join(
        f"<tr class='{'dn' if it['done'] else ('cur' if it['next'] else '')}'><td>{it['n']}</td><td>{_e(it['point_name'])}</td>"
        f"<td>{_e(it['company'])}</td><td>{_e(it['label'])}</td><td>{_e(it['part_title'])}</td><td><small>{_e(it['template'])}</small></td>"
        f"<td>{_need_text(it)}</td><td>{_status(it)}</td><td>{_action(it, sel)}</td></tr>" for it in shown)
    css = ("<style>.pl{display:flex;gap:28px;align-items:flex-start}.pl nav{min-width:300px;max-width:340px}ul.tree,ul.tree ul{list-style:none;padding-left:16px;margin:2px 0}"
           "ul.tree{padding-left:0}summary{cursor:pointer;padding:2px 4px}.sel{background:#e0e7ff;border-radius:6px}"
           "tr.dn td{color:#777;background:#f3faf3}tr.cur td{background:#fff3cd}.ok{color:#166534}.nx{color:#92400e}small{color:#777}</style>")
    return (head + css + f"<h1>План дня {_fdate(sel['day'])}</h1><div class='pl'><nav><b>Хронология убоя</b>{_tree_html(tree, sel)}</nav><div>"
            f"<h3>{_e(where)}</h3>"
            f"<p>Готово <b>{cnt['done']}</b> из <b>{cnt['total']}</b>, осталось <b>{cnt['open']}</b> (весь день: {len(day_items)}). "
            "Кнопки запуска берут то, что выбрано в дереве: убойник и день, а если выбрано хозяйство (например, СПК «Тазовский») - только его акт целиком. "
            "Внутри очереди у каждого владельца сначала парное, затем пищевая и непищевая заморозка. "
            "Отметка «готово» ставится сама после «Автозаполнение» (если без пропусков и ошибок) или вручную кнопкой.</p>"
            f"{_runbar_html(items, sel, run)}{_weights_html(items, sel, saved_weights)}"
            f"<table><tr><th>№</th><th>Убойник</th><th>Хозяйство</th><th>Владелец</th><th>Транзакция</th><th>Шаблон Меркурия</th><th>По акту</th><th>Состояние</th><th></th></tr>{rows}</table>"
            f"{'<p class=ok>✔ Названия шаблонов сохранены.</p>' if saved else ''}{_templates_html(templates or DEFAULT_TEMPLATES, sel)}"
            "</div></div>")
