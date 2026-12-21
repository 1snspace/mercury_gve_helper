from app import act_store, settings


def _env(tmp_path, monkeypatch):
    db = tmp_path / "data" / "mercury.db"
    db.parent.mkdir()
    monkeypatch.setattr(act_store, "DB", db)


def test_default_is_sound_on(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    assert settings.load() == {"sound": True}


def test_toggle_is_saved(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    settings.save(sound=False)
    assert settings.load()["sound"] is False
    settings.save(sound=True)
    assert settings.load()["sound"] is True


def test_broken_file_falls_back_to_default(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    (tmp_path / "data" / "settings.json").write_text("{не json", encoding="utf-8")
    assert settings.load() == {"sound": True}
    (tmp_path / "data" / "settings.json").write_text('{"sound": "no"}', encoding="utf-8")
    assert settings.load() == {"sound": True}


def test_unknown_keys_are_ignored(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    settings.save(sound=False, other=1)
    assert settings.load() == {"sound": False}
