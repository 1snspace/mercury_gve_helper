"""План дня: какие транзакции нужно оформить и какие уже готовы.

Транзакция = убойник + владелец + часть. Частей три (по шаблонам убойника):
  fresh   - «Парное»: переработка живых оленей в парное мясо, одна транзакция на владельца;
  food    - «Заморозка пищевая»;
  nonfood - «Заморозка непищевая» (деление на пищевую и непищевую часть есть только у замороженной продукции).
Порядок в очереди: акты по порядку загрузки, владельцы по порядку в акте, части: парное, пищевая, непищевая.

Что нужно оформить, берётся из актов: парное - если в акте есть парные веса владельца, заморозка - только когда в акте уже есть
замороженные веса (пока данные от убойного пункта не пришли, заморозка в плане не появляется).
Что готово, берётся из таблицы plan_done (отметка ставится автоматически после «Весь день» или вручную на странице /plan),
а для дней без такой записи - из прежних отметок «забиты» (парное) и «заморожены» (обе части заморозки).
Отметки «забиты» и «заморожены» этим модулем не меняются.
"""
import datetime
import html

from . import act_store, statuses
from .raw_freeze import _is_frozen
from .template_rules import EXPECTED, FOOD_KINDS, _parse

PARTS = (("fresh", "Парное"), ("food", "Заморозка пищевая"), ("nonfood", "Заморозка непищевая"))
PART_KEYS = tuple(k for k, _ in PARTS)
PART_TITLE = dict(PARTS)
FROZEN_PARTS = ("food", "nonfood")

SCHEMA = """CREATE TABLE IF NOT EXISTS plan_done(
    point TEXT NOT NULL, day TEXT NOT NULL, owner TEXT NOT NULL, part TEXT NOT NULL,
    done INTEGER NOT NULL, tx TEXT DEFAULT '', updated_at TEXT, PRIMARY KEY (point, day, owner, part))"""


def _conn():
    c = act_store._conn()
    c.execute(SCHEMA)
    c.commit()
    return c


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


def collect_acts(day=None, since=None):
    """Акты (по порядку загрузки) с владельцами и тем, что по ним нужно оформить. day - один день, since - начиная с даты."""
    out = []
    for a in sorted(act_store.list_acts(), key=lambda x: (x["date"], x["id"])):
        if (day and a["date"] != day) or (since and a["date"] < since):
            continue
        scopes = a["scopes"]
        real = [s for s in scopes if not statuses.is_total(s["key"])] or scopes
        owners = []
        for s in real:
            needs = owner_needs(act_store.get_act(a["id"], s["key"]))
            owners.append({"key": s["key"], "label": s["label"] or "Все владельцы", "owner_type": s["owner_type"], "needs": needs})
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


def build_plan(acts, marks, explicit):
    """Очередь транзакций: [{n, point, day, owner, label, part, part_title, positions, kg, pieces, done, source, updated_at, next}]; чистая функция."""
    items = []
    for a in acts:
        for o in a["owners"]:
            for part in PART_KEYS:
                need = o["needs"].get(part)
                if not need:
                    continue
                done, source, when = _resolve(a["point"], a["date"], o["key"], part, marks, explicit)
                items.append({"n": 0, "act_id": a["id"], "point": a["point"], "point_name": act_store.POINT_NAMES.get(a["point"], a["point"]),
                              "day": a["date"], "owner": o["key"], "label": o["label"], "owner_type": o["owner_type"],
                              "part": part, "part_title": PART_TITLE[part], "positions": need["positions"], "kg": need["kg"],
                              "pieces": need["pieces"], "done": done, "source": source, "updated_at": when, "next": False})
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
    return build_plan(collect_acts(day, since), old_marks(), explicit_marks())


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


def _action(it):
    fields = "".join(f"<input type='hidden' name='{k}' value='{_e(it[k])}'>" for k in ("point", "day", "owner", "part"))
    label, value = ("Снять отметку", "0") if it["done"] else ("Отметить готовой", "1")
    return (f"<form method='post' action='/plan/mark' style='margin:0'>{fields}<input type='hidden' name='done' value='{value}'>"
            f"<button>{label}</button></form>")


def page_html(items, summary, day, style=""):
    if not day:
        return (f"<!doctype html><meta charset='utf-8'><title>План дня</title>{style}<p><a href='/admin'>← на главную</a></p>"
                "<h1>План дня</h1><p class='err'>Загруженных актов нет.</p>")
    today_items = [it for it in items if it["day"] == day]
    done = sum(1 for it in today_items if it["done"])
    rows = "".join(
        f"<tr class='{'dn' if it['done'] else ('cur' if it['next'] else '')}'><td>{it['n']}</td><td>{_e(it['point_name'])}</td>"
        f"<td>{_e(it['label'])}</td><td>{_e(it['part_title'])}</td><td>{_need_text(it)}</td><td>{_status(it)}</td><td>{_action(it)}</td></tr>"
        for it in today_items)
    days = " · ".join(
        (f"<b>{_fdate(d['day'])}</b>" if d["day"] == day else f"<a href='/plan?day={d['day']}'>{_fdate(d['day'])}</a>")
        + f" ({d['done']}/{d['total']}{'' if not d['open'] else ', осталось ' + str(d['open'])})" for d in summary)
    css = ("<style>tr.dn td{color:#777;background:#f3faf3}tr.cur td{background:#fff3cd}.ok{color:#166534}.nx{color:#92400e}small{color:#777}</style>")
    return (f"<!doctype html><meta charset='utf-8'><title>План дня</title>{style}{css}<p><a href='/admin'>← на главную</a></p>"
            f"<h1>План дня {_fdate(day)}</h1>"
            f"<p>Готово <b>{done}</b> из <b>{len(today_items)}</b>, осталось <b>{len(today_items) - done}</b>. "
            "Очередь идёт по порядку загрузки актов и порядку владельцев в акте; у каждого владельца сначала парное, затем пищевая и непищевая заморозка. "
            "Отметка «готово» ставится сама после «Весь день» (если без пропусков и ошибок) или вручную кнопкой.</p>"
            f"<table><tr><th>№</th><th>Убойник</th><th>Владелец</th><th>Транзакция</th><th>По акту</th><th>Состояние</th><th></th></tr>{rows}</table>"
            f"<h3>Другие дни</h3><p>{days}</p>")
