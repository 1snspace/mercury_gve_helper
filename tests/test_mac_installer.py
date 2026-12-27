"""Установщик для macOS (install_mac.sh) и запуск (scripts/mac_launch.sh): синтаксис, шаги, безопасность."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FILES = ("install_mac.sh", "scripts/mac_launch.sh")


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_installer_files_exist():
    for name in FILES:
        assert (ROOT / name).is_file(), name
    assert (ROOT / "requirements.txt").is_file() and (ROOT / "mercury.png").is_file()


@pytest.mark.skipif(shutil.which("bash") is None, reason="нет bash")
def test_scripts_have_valid_bash_syntax():
    for name in FILES:
        subprocess.run(["bash", "-n", str(ROOT / name)], check=True)


def test_installer_does_all_the_steps():
    src = _read("install_mac.sh")
    for part in ("python3", "-m venv", ".venv", "requirements.txt", "osacompile", "scripts/mac_launch.sh", "$HOME/Desktop",
                 "chrome://extensions", "--restart", "iconutil"):
        assert part in src, part


def test_installer_is_safe():
    src = _read("install_mac.sh")
    assert "sudo" not in src and "rm -rf /" not in src and "rm -rf ~" not in src
    for line in src.splitlines():
        if "rm -rf" in line:
            assert '"$app"' in line or '"$tmp"' in line, line
    for name in ("data", "rules.json"):
        assert f"rm -rf \"$DIR/{name}" not in src


def test_launcher_uses_the_venv_and_can_restart():
    src = _read("scripts/mac_launch.sh")
    for part in (".venv/bin/python", "run.py", "curl", "--restart", "127.0.0.1:8000/admin", "lsof"):
        assert part in src, part
    assert "grep -q -E" in src and "kill" in src
    assert "sudo" not in src and "kill -9" not in src
