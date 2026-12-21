import datetime
import sqlite3
from types import SimpleNamespace

import pytest

from app import act_store, backup


@pytest.fixture
def env(tmp_path, monkeypatch):
    db = tmp_path / "data" / "mercury.db"
    db.parent.mkdir()
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE t(x)")
    c.execute("INSERT INTO t VALUES (1)")
    c.commit()
    c.close()
    monkeypatch.setattr(act_store, "DB", db)
    backup.STATE["last_safety"].clear()
    backup.STATE["last_error"] = ""
    return db


def _rows(path):
    c = sqlite3.connect(path)
    try:
        return [r[0] for r in c.execute("SELECT x FROM t ORDER BY x")]
    finally:
        c.close()


def test_backup_is_complete_and_readable(env):
    name = backup.make_backup("manual")
    assert name and _rows(env.parent / "backups" / name) == [1]


def test_copy_goes_to_second_folder(env, tmp_path):
    drive = tmp_path / "drive"
    backup.save_config({"extra_dir": str(drive)})
    name = backup.make_backup("daily")
    assert (drive / name).is_file()
    assert backup.status()["extra_ok"] is True


def test_broken_second_folder_does_not_fail_backup(env, tmp_path):
    blocker = tmp_path / "file.txt"
    blocker.write_text("x")
    backup.save_config({"extra_dir": str(blocker / "sub")})
    assert backup.make_backup("daily")
    assert "Вторая папка недоступна" in backup.STATE["last_error"]


def test_retention_keeps_one_per_day_and_month(tmp_path):
    folder = tmp_path / "b"
    folder.mkdir()
    today = datetime.date(2026, 12, 21)

    def put(dt, reason):
        (folder / f"mercury_{dt:%Y-%m-%d_%H%M%S}_{reason}.db").write_bytes(b"x")
    for h in (8, 12, 20):
        put(datetime.datetime(2026, 12, 20, h), "daily")
    put(datetime.datetime(2026, 11, 3, 9), "daily")
    put(datetime.datetime(2026, 11, 25, 9), "daily")
    for h in range(12):
        put(datetime.datetime(2026, 12, 21, h), "before-upload")
    backup.prune(folder, today)
    names = [i["name"] for i in backup.list_backups(folder)]
    assert sum("_daily" in n and "2026-12-20" in n for n in names) == 1
    assert sum("2026-11" in n for n in names) == 1
    assert sum("before-upload" in n for n in names) == 10


def test_restore_returns_old_data_and_saves_current(env):
    name = backup.make_backup("manual")
    c = sqlite3.connect(env)
    c.execute("INSERT INTO t VALUES (2)")
    c.commit()
    c.close()
    backup.restore(name)
    assert _rows(env) == [1]
    safety = [i for i in backup.list_backups() if i["reason"] == "before-restore"]
    assert safety and _rows(env.parent / "backups" / safety[0]["name"]) == [1, 2]


def test_restore_rejects_bad_names(env):
    for bad in ("../x.db", "mercury.db", "", None):
        with pytest.raises(ValueError):
            backup.restore(bad)


def test_wrapper_makes_safety_copy_and_never_blocks(env, monkeypatch):
    calls = []
    mod = SimpleNamespace(delete=lambda i: calls.append(i) or "done")
    backup._wrap(mod, "delete", "before-delete-act")
    assert mod.delete(5) == "done" and calls == [5]
    assert any(i["reason"] == "before-delete-act" for i in backup.list_backups())
    monkeypatch.setattr(backup, "make_backup", lambda r: (_ for _ in ()).throw(OSError("диск полон")))
    backup.STATE["last_safety"].clear()
    assert mod.delete(6) == "done"
    assert "Копия не сделана" in backup.STATE["last_error"]
