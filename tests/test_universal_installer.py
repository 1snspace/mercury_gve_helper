import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "install.sh"


def test_universal_installer_dispatches_to_both_systems():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "Darwin" in text and "install_mac.sh" in text
    assert "Linux" in text and "install_linux.sh" in text
    assert (ROOT / "install_mac.sh").exists()
    assert (ROOT / "install_linux.sh").exists()


@pytest.mark.skipif(shutil.which("bash") is None, reason="нет bash")
def test_universal_installer_has_valid_bash_syntax():
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
