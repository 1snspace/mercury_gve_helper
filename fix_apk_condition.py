from pathlib import Path

p = Path("app/dashboard.py")
lines = p.read_text(encoding="utf-8").splitlines()
new_lines = []
changed = False

old = 'if not (i["slaughtered"] or i["frozen"]):'
new = 'if not i["slaughtered"]:'

for line in lines:
    if old in line and not changed:
        indent = line[:len(line) - len(line.lstrip())]
        new_lines.append(indent + new)
        changed = True
    else:
        new_lines.append(line)

if not changed:
    raise SystemExit("APK condition not found")

p.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
print("Fixed: APK report includes only slaughtered owners")
