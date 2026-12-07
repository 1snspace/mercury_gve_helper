from pathlib import Path

dashboard = Path("app/dashboard.py")
home = Path("app/home.py")
apk = Path("app/apk_report.py")

s = dashboard.read_text(encoding="utf-8")

old_stats = '''    frozen_kg = sum(free_val(i["rows"], "w_f") + proc_val(i["rows"], "w_f") for i in items)
    wd = wf = 0.0
    for i in items:
        rows = i["rows"]
        d, f = free_val(rows, "w_d"), free_val(rows, "w_f")
        if d and f:
            wd += d; wf += f
        for name, r in rows.items():
            if name in NOT_PRODUCT or name == FREE:
                continue
            d, f = r.get("w_d"), r.get("w_f")
            if d and f is not None:
                wd += d; wf += f
    return {"first_date": min((i["date"] for i in items), default=None), "days": days,
            "frozen_t": round(frozen_kg / 1000, 2), "freeze_pct": round((wd - wf) / wd * 100, 2) if wd else None,
            "acts": len({i["date"] for i in items})}'''

new_stats = '''    fresh_kg = sum(
        free_val(i["rows"], "w_d") + proc_val(i["rows"], "w_d")
        for i in items if i["slaughtered"]
    )
    frozen_kg = sum(
        free_val(i["rows"], "w_f") + proc_val(i["rows"], "w_f")
        for i in items if i["frozen"]
    )
    wd = wf = 0.0
    for i in items:
        if not i["frozen"]:
            continue
        rows = i["rows"]
        d, f = free_val(rows, "w_d"), free_val(rows, "w_f")
        if d and f:
            wd += d; wf += f
        for name, r in rows.items():
            if name in NOT_PRODUCT or name == FREE:
                continue
            d, f = r.get("w_d"), r.get("w_f")
            if d and f is not None:
                wd += d; wf += f
    return {"first_date": min((i["date"] for i in items), default=None), "days": days,
            "fresh_t": round(fresh_kg / 1000, 2),
            "frozen_t": round(frozen_kg / 1000, 2),
            "freeze_pct": round((wd - wf) / wd * 100, 2) if wd else None,
            "acts": len({i["date"] for i in items})}'''

if old_stats not in s:
    raise SystemExit("е найден блок расчёта в dashboard.py — изменения не внесены")

s = s.replace(old_stats, new_stats)
dashboard.write_text(s, encoding="utf-8")

h = home.read_text(encoding="utf-8")
old_card = '''f"<p>аморожено туш и полутуш:<br><span class='hm-big'>{fnum(s['frozen_t'])} т</span></p>"'''
new_card = '''f"<p>арное (свежее) мясо:<br><span class='hm-big'>{fnum(s['fresh_t'])} т</span></p>"
            f"<p>аморожено туш и полутуш:<br><span class='hm-big'>{fnum(s['frozen_t'])} т</span></p>"'''

if old_card not in h:
    raise SystemExit("е найдена карточка в home.py — изменения не внесены")

h = h.replace(old_card, new_card)
home.write_text(h, encoding="utf-8")

a = apk.read_text(encoding="utf-8")
old_apk = '''        if not (i["slaughtered"] or i["frozen"]):'''
new_apk = '''        if not i["slaughtered"]:'''

if old_apk not in a:
    raise SystemExit("е найдено условие в apk_report.py — изменения не внесены")

a = a.replace(old_apk, new_apk)
apk.write_text(a, encoding="utf-8")

print("справления внесены:")
print("- dashboard.py: парное и замороженное мясо разделены по отметкам")
print("- home.py: в карточке добавлено парное мясо")
print("- apk_report.py: в отчёт  входят только владельцы с отметкой «забиты»")
