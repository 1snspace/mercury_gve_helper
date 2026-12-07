from pathlib import Path

p = Path("app/home.py")
lines = p.read_text(encoding="utf-8").splitlines()
new_lines = []
changed = False

old = "\u0430\u0440\u043d\u043e\u0435 (\u0441\u0432\u0435\u0436\u0435\u0435) \u043c\u044f\u0441\u043e"
new = "\u041f\u0430\u0440\u043d\u043e\u0435 (\u0441\u0432\u0435\u0436\u0435\u0435) \u043c\u044f\u0441\u043e"

for line in lines:
    if old in line:
        line = line.replace(old, new)
        changed = True
    new_lines.append(line)

if not changed:
    raise SystemExit("Label not found")

p.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
print("Fixed: fresh meat label")
