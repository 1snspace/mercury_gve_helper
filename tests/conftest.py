"""Общие настройки тестов. Рабочая база data/mercury.db никогда не открывается: каждый тест получает пустую временную."""
import pytest

from app import act_store


@pytest.fixture
def db(tmp_path, monkeypatch):
    """Пустая база во временной папке; act_store и все модули, которые через него работают, видят только её."""
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")
    return act_store
