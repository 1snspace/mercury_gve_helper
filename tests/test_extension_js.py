"""Запуск тестов скриптов расширения (tests_js/*.test.js) вместе с остальными: пропускается, если на компьютере нет Node.js.
В GitHub Actions Node.js есть, поэтому там эти проверки выполняются всегда."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FILES = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests_js").glob("*.test.js"))


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js не установлен: тесты скриптов расширения пропущены")
def test_extension_scripts():
    assert FILES, "в tests_js/ нет файлов *.test.js"
    r = subprocess.run(["node", "--test", *FILES], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (r.stdout[-3000:] + r.stderr[-1000:])
