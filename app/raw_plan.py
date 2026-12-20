"""План добавления сырья (живые животные) по выбранному акту и владельцу."""
from . import act_store


def raw_plan(data):
    if not data.get("actId"):
        return {"error": "Выберите акт: нажмите значок расширения вверху браузера"}
    act = act_store.get_act(int(data["actId"]), data.get("actScope"))
    if not act:
        return {"error": "Акт не найден"}
    rows = act["rows"]
    heads = (rows.get("Северный олень (всего)") or {}).get("qty_d") or (rows.get("Головы") or {}).get("qty_d")
    label = act["label"]
    owner = label.split(" · ", 1)[1].strip() if " · " in label else ""
    return {"label": label, "owner": owner, "heads": int(heads) if heads else None,
            "point": act["point"], "date": act["date"]}
