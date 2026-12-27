"""Установщик для Linux/РЕД ОС (install_linux.sh) и запуск (scripts/linux_launch.sh): синтаксис, шаги, безопасность."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FILES = ("install_linux.sh", "scripts/linux_launch.sh")


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_installer_files_exist():
    for name in FILES + ("INSTALL_LINUX.md",):
        assert (ROOT / name).is_file(), name
    assert (ROOT / "requirements.txt").is_file() and (ROOT / "mercury.png").is_file()


@pytest.mark.skipif(shutil.which("bash") is None, reason="нет bash")
def test_scripts_have_valid_bash_syntax():
    for name in FILES:
        subprocess.run(["bash", "-n", str(ROOT / name)], check=True)


def test_installer_does_all_the_steps():
    src = _read("install_linux.sh")
    for part in ("python3", "-m venv", ".venv", "requirements.txt", "wheels", "--no-index", "scripts/linux_launch.sh",
                 "xdg-user-dir", ".local/share/applications", "[Desktop Entry]", "Icon=%s/mercury.png", "Terminal=false",
                 "mercury-helper.desktop", "--restart", "extensions"):
        assert part in src, part


def test_installer_never_runs_sudo_or_deletes_data():
    src = _read("install_linux.sh")
    for line in src.splitlines():
        if "sudo" in line:
            assert line.lstrip().startswith("#") or "fail " in line, line
        assert "rm -rf" not in line and "rm -r " not in line, line
    assert "data" not in [p for p in src.split() if p.startswith("rm")]


def test_launcher_uses_the_venv_pidfile_and_python_check():
    src = _read("scripts/linux_launch.sh")
    for part in (".venv/bin/python", "run.py", "PIDFILE", "--restart", "127.0.0.1:8000/admin", "xdg-open", "urllib.request"):
        assert part in src, part
    assert "sudo" not in src and "kill -9" not in src and "curl" not in src and "lsof" not in src
    assert 'grep -q "run.py"' in src
