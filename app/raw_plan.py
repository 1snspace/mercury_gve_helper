"""План добавления сырья (живые животные) по выбранному акту и владельцу."""
from . import act_store, day_plan


def raw_plan(data):
    if not data.get("actId"):
        return {"error": "Выберите акт: нажмите значок расширения вверху браузера"}
    act = act_store.get_act(int(data["actId"]), data.get("actScope"))
    if not act:
        return {"error": "Акт не найден"}
    rows = act["rows"]
    heads = day_plan.act_heads(rows)
    label = act["label"]
    owner = label.split(" · ", 1)[1].strip() if " · " in label else ""
    # живой вес, введённый на странице /plan по владельцу и дню (None - не введён, вписать вручную)
    weight = day_plan.live_weight(act["point"], act["date"], data.get("actScope") or "")
    return {"label": label, "owner": owner, "heads": heads, "weight": weight,
            "point": act["point"], "date": act["date"]}
