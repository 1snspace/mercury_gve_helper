from pathlib import Path

home = Path("app/home.py")
apk = Path("app/apk_report.py")

h = home.read_text(encoding="utf-8").splitlines()
new_h = []

added = False
for line in h:
    if "аморожено туш и полутуш" in line and not added:
        indent = line[:len(line) - len(line.lstrip())]
        new_h.append(f"{indent}f\"<p>арное (свежее) мясо:<br><span class='hm-big'>{{fnum(s['fresh_t'])}} т</span></p>\"")
        added = True
    new_h.append(line)

if not added:
    raise SystemExit("е найдена строка «аморожено туш и полутуш» в home.py")

home.write_text("\n".join(new_h) + "\n", encoding="utf-8")

a = apk.read_text(encoding="utf-8").splitlines()
new_a = []
changed = False

for line in a:
    if 'if not (i["slaughtered"] or i["frozen"]):' in line:
        indent = line[:len(line) - len(line.lstrip())]
        new_a.append(f'{indent}if not i["slaughtered"]:')
        changed = True
    else:
        new_a.append(line)

if not changed:
    raise SystemExit("е найдено условие отчёта  в apk_report.py")

apk.write_text("\n".join(new_a) + "\n", encoding="utf-8")

print("отово:")
print("- home.py: добавлен показатель «арное (свежее) мясо»")
print("- apk_report.py: в отчёт  входят только владельцы с отметкой «забиты»")
