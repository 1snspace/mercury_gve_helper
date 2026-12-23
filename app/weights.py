"""Распределение веса оленей по биркам: пол и возраст из описи.

Правила по умолчанию (кг), целыми числами, границы диапазона включены:
  самцы 7 мес.          35–45
  самцы 8–12 мес.       45–70
  самцы 1–2 года        70–90
  самцы 3–6 лет         90–115
  самцы 7 лет и старше  100–125
  самки 7 мес.          35–45
  самки 8–12 мес.       45–55
  самки 1–2 года        55–65
  самки 3–6 лет         55–70
  самки 7 лет и старше  60–80

Правила читаются из rules.json (раздел "weights"), поэтому меняются без правки кода.
Общий вес партии вводится вручную: отдельно для частников и для бригад, если они в одной описи.
"""
import json
import os
import random
import re

RULES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rules.json")

DEFAULT_WEIGHTS = {
    "male": [[0, 7, 35, 45], [8, 12, 45, 70], [13, 24, 70, 90], [25, 84, 90, 115], [85, 300, 100, 125]],
    "female": [[0, 7, 35, 45], [8, 12, 45, 55], [13, 24, 55, 65], [25, 84, 55, 70], [85, 300, 60, 80]],
}


def load_bands():
    """Диапазоны веса из rules.json, иначе значения по умолчанию."""
    bands = json.loads(json.dumps(DEFAULT_WEIGHTS))
    try:
        with open(RULES_PATH, encoding="utf-8") as f:
            cfg = json.load(f).get("weights") or {}
        for key in ("male", "female"):
            if key in cfg and cfg[key]:
                bands[key] = [[int(x) for x in row] for row in cfg[key]]
    except (OSError, ValueError, TypeError):
        pass
    return bands


def is_female(sex):
    s = str(sex or "").strip().lower()
    return s.startswith("самк") or s in ("f", "female", "ж", "важенка")


def weight_range(sex, age_months, bands=None):
    """Диапазон веса (мин, макс) для пола и возраста в месяцах."""
    bands = bands or load_bands()
    rows = bands["female" if is_female(sex) else "male"]
    age = int(age_months or 0)
    for lo, hi, mn, mx in rows:
        if lo <= age <= hi:
            return int(mn), int(mx)
    lo, hi, mn, mx = rows[-1]
    return int(mn), int(mx)


def limits(rows):
    """Минимальная и максимальная сумма весов, возможная по диапазонам (кг)."""
    bands = load_bands()
    lo = hi = 0
    for x in rows:
        mn, mx = weight_range(x.get("sex"), x.get("age_months") or 0, bands)
        lo += mn
        hi += mx
    return lo, hi


def check_total(rows, total_kg):
    """Предупреждение, если введённый общий вес не укладывается в диапазоны."""
    lo, hi = limits(rows)
    total = int(round(float(total_kg)))
    if total < lo:
        return (f"введённый вес {total} кг меньше минимально возможного {lo} кг "
                f"для {len(rows)} голов: часть весов окажется ниже нормы для возраста и пола")
    if total > hi:
        return (f"введённый вес {total} кг больше максимально возможного {hi} кг "
                f"для {len(rows)} голов: часть весов окажется выше нормы для возраста и пола")
    return ""


def base_weights(rows, rng=None):
    """Базовые случайные веса по полу и возрасту (до подгонки под общий вес)."""
    r = rng or random
    bands = load_bands()
    out = []
    for x in rows:
        mn, mx = weight_range(x.get("sex"), x.get("age_months") or 0, bands)
        out.append(r.randint(mn, mx))
    return out


def distribute(rows, total_kg, rng=None):
    """Веса так, чтобы сумма точно равнялась введённому общему весу (кг).

    Веса целые, распределение пропорционально базовым весам по возрасту и полу.
    """
    if not rows:
        return []
    total = int(round(float(total_kg)))
    base = base_weights(rows, rng)
    s = sum(base) or 1
    exact = [b * total / s for b in base]
    weights = [int(v // 1) for v in exact]
    rest = total - sum(weights)
    order = sorted(range(len(exact)), key=lambda i: exact[i] - weights[i], reverse=True)
    for i in order[:max(rest, 0)]:
        weights[i] += 1
    return weights


GROUP_NAMES = {"spk": "бригады", "private": "частники", "all": "вся партия"}


def distribute_groups(rows, totals, rng=None):
    """Веса отдельно по группам, если в описи смешаны частники и бригады.

    rows: [{"sex": ..., "age_months": ..., "group": "spk" | "private"}]
    totals: {"spk": 1500, "private": 480} — общий вес каждой группы, кг.
    Возвращает (weights, warnings): веса по порядку строк и предупреждения.
    """
    r = rng or random
    groups = {}
    for i, x in enumerate(rows):
        groups.setdefault(x.get("group") or "all", []).append(i)
    weights = [0] * len(rows)
    warnings = []
    for g, idx in groups.items():
        sub = [rows[i] for i in idx]
        total = totals.get(g)
        if total in (None, ""):
            warnings.append(f"не указан общий вес для группы «{GROUP_NAMES.get(g, g)}» — "
                            f"веса этой группы рассчитаны только по возрасту и полу")
            for i, w in zip(idx, base_weights(sub, r)):
                weights[i] = w
            continue
        warn = check_total(sub, total)
        if warn:
            warnings.append(f"{GROUP_NAMES.get(g, g)}: {warn}")
        for i, w in zip(idx, distribute(sub, total, r)):
            weights[i] = w
    return weights, warnings


def parse_age(text):
    """Возраст из описи: «5 лет», «7 мес», «1,5 года», «18 мес» → месяцы."""
    t = str(text or "").lower().replace(",", ".")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(год|года|лет|мес|месяц|месяцев)", t)
    if not m:
        n = re.search(r"\d+", t)
        return int(n.group()) if n else 0
    val = float(m.group(1))
    return int(round(val * 12)) if m.group(2).startswith(("год", "лет")) else int(round(val))


def assign_weights(rows, total_kg=None, totals=None, rng=None):
    """Веса для строк описи. Если заданы totals по группам — сумма совпадёт с каждой группой."""
    if totals:
        return distribute_groups(rows, totals, rng)
    if total_kg:
        return distribute(rows, total_kg, rng), []
    return base_weights(rows, rng), []
