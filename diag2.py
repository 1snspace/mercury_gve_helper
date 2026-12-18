from collections import Counter
from app import act_editor as ae, editor_api as ea

drafts = ae.list_drafts()
did = max(d["id"] for d in drafts)
act = ea._load(did)
print("точка:", act["point"], "| вариант:", ae.variant_of(act["point"]))
print("общие замороженные:", act.get("totals_f"))
issues = ae.validate(act)
print("замечаний:", len(issues))
print(dict(Counter((i["level"], i["code"]) for i in issues)))
for i in issues:
    if i["level"] == "error":
        print(i["owner"], "|", i["row"], "|", i["code"], "|", i["message"])