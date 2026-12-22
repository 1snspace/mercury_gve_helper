"""Полностью убирает автокопии базы из Меркурия-помощника (копии вы кладёте на Google Диск вручную).

Запуск из корня проекта:  python remove_backups.py
Скрипт можно запускать повторно. Что делает:
  - удаляет app/backup.py и tests/test_backup.py;
  - убирает подключение копий из app/ext_api.py;
  - убирает кнопку и окно «Копии» и проверку копий из app/diagnostics.py;
  - убирает напоминания о копиях из app/reminders.py и их тесты из tests/test_reminders.py.
В конце показывает оставшиеся упоминания слова backup (кроме .git и .venv)."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8", newline="") as f:
        return f.read()


def write(rel, text):
    with open(os.path.join(ROOT, rel), "w", encoding="utf-8", newline="") as f:
        f.write(text)


def sub(text, pattern, repl, rel, flags=re.S, must=True):
    new, n = re.subn(pattern, repl, text, count=1, flags=flags)
    if n == 0 and must:
        print(f"  ! не нашёл фрагмент в {rel}: {pattern[:50]!r}")
    return new


def patch(rel, steps):
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        print(f"- {rel}: файла нет, пропускаю")
        return
    text = read(rel)
    before = text
    for pattern, repl in steps:
        text = sub(text, pattern, repl, rel, must=False)
    if text != before:
        write(rel, text)
        print(f"+ {rel}: изменён")
    else:
        print(f"= {rel}: уже без копий")


def remove(rel):
    path = os.path.join(ROOT, rel)
    if os.path.exists(path):
        os.remove(path)
        print(f"+ {rel}: удалён")
    else:
        print(f"= {rel}: уже удалён")


remove("app/backup.py")
remove("tests/test_backup.py")

patch("app/ext_api.py", [
    (r"from \.backup import router as backup_router, start_scheduler\r?\n", ""),
    (r"app\.include_router\(backup_router\)\r?\n", ""),
    (r"start_scheduler\(\)\r?\n(\r?\n)?", ""),
])

patch("app/diagnostics.py", [
    (r"def _backups\(\):.*?\n\n\ndef _hygiene", "def _hygiene"),
    (r'\(\"Копии\", _backups\), ', ""),
    (r"    try:\r?\n        from \.backup import BUTTON as BK_BUTTON, BOX as BK_BOX\r?\n    except Exception:\r?\n        BK_BUTTON, BK_BOX = \"\", \"\"\r?\n", ""),
    (r"SND_BUTTON \+ BK_BUTTON \+ BUTTON", "SND_BUTTON + BUTTON"),
    (r"boxes = BK_BOX \+ BOX", "boxes = BOX"),
    (r"кнопки «Копии» и «Диагностика», их окна", "кнопку «Диагностика», её окно"),
])

patch("app/reminders.py", [
    (r"незакрытые дни, копии базы, версия расширения", "незакрытые дни, версия расширения"),
    (r"from \. import backup, statuses", "from . import statuses"),
    (r"BACKUP_MAX_HOURS = 26\r?\n", ""),
    (r"    st = backup\.status\(\)\r?\n.*?(?=    disk = disk_extension_version\(\))", ""),
])

patch("tests/test_reminders.py", [
    (r"from app import backup, reminders, statuses", "from app import reminders, statuses"),
    (r"def _backup\(monkeypatch.*?\n\n\ndef _ids", "def _ids"),
    (r"    _backup\(monkeypatch[^\n]*\)\r?\n", ""),
    (r"def test_backup_reminders\(monkeypatch\):.*?\n\n\ndef test_extension_version_reminder", "def test_extension_version_reminder"),
])
# после удаления вызовов _backup(...) повторяем: в тексте их несколько
for _ in range(10):
    p = "tests/test_reminders.py"
    if os.path.exists(os.path.join(ROOT, p)):
        t = read(p)
        n = re.sub(r"    _backup\(monkeypatch[^\n]*\)\r?\n", "", t)
        if n == t:
            break
        write(p, n)

print("\nОставшиеся упоминания backup:")
found = False
for base, dirs, files in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in (".git", ".venv", "__pycache__", ".idea", ".pytest_cache", "backups", "mercury_helper_copy")]
    for fn in files:
        if fn == os.path.basename(__file__) or not fn.endswith((".py", ".js", ".md", ".bat", ".yml", ".command", ".html")):
            continue
        p = os.path.join(base, fn)
        try:
            with open(p, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    if re.search(r"backup|Копии|копи[ия] базы", line, re.I):
                        print(f"  {os.path.relpath(p, ROOT)}:{i}: {line.strip()[:110]}")
                        found = True
        except Exception:
            pass
if not found:
    print("  нет")
