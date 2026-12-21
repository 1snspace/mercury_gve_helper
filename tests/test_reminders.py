import datetime
from types import SimpleNamespace

from app import backup, reminders, statuses

TODAY = datetime.date(2026, 12, 21)
NOW = datetime.datetime(2026, 12, 21, 12, 0)


def _day(day, point="tazovsky", slaughtered=True, frozen=True, label="Иванов"):
    state = "closed" if slaughtered and frozen else "half" if slaughtered or frozen else "open"
    return {"point": point, "point_name": "Тазовский", "day": day, "state": state,
            "owners": [{"owner": "o", "label": label, "slaughtered": slaughtered, "frozen": frozen}]}


def _backup(monkeypatch, newest="2026-12-21T08:00:00", extra_dir="", extra_ok=True, err="", items=True):
    st = {"items": [{"when": "21.12.2026 08:00", "reason": "x"}] if items else [], "newest": newest if items else None,
          "extra_dir": extra_dir, "extra_ok": extra_ok, "extra_count": 1, "last_error": err}
    monkeypatch.setattr(backup, "status", lambda: st)


def _ids(items):
    return {i["id"]: i for i in items}


def test_unclosed_past_days_are_listed_oldest_first(monkeypatch):
    monkeypatch.setattr(statuses, "days", lambda: [
        _day("2026-12-20", slaughtered=True, frozen=False), _day("2026-12-10", slaughtered=False, frozen=False),
        _day("2026-12-19"), _day("2026-12-21", slaughtered=False, frozen=False)])
    _backup(monkeypatch)
    it = _ids(reminders.collect(TODAY, NOW))
    assert it["days"]["title"].startswith("Незакрытых дней: 2")
    assert it["days"]["lines"][0].startswith("Тазовский 10.12.2026")
    assert "нет «заморожены»" in it["days"]["lines"][1]
    assert it["days"]["level"] == "bad"               # самому старому больше недели
    assert it["today"]["level"] == "info"


def test_no_reminders_when_everything_is_fine(monkeypatch):
    monkeypatch.setattr(statuses, "days", lambda: [_day("2026-12-20"), _day("2026-12-21")])
    _backup(monkeypatch)
    assert reminders.collect(TODAY, NOW) == []


def test_many_days_are_truncated(monkeypatch):
    monkeypatch.setattr(statuses, "days", lambda: [_day(f"2026-12-{d:02d}", slaughtered=False, frozen=False) for d in range(1, 15)])
    _backup(monkeypatch)
    it = _ids(reminders.collect(TODAY, NOW))["days"]
    assert len(it["lines"]) == reminders.MAX_DAYS and it["more"] == 14 - reminders.MAX_DAYS


def test_backup_reminders(monkeypatch):
    monkeypatch.setattr(statuses, "days", lambda: [])
    _backup(monkeypatch, items=False)
    assert "backup" in _ids(reminders.collect(TODAY, NOW))
    _backup(monkeypatch, newest="2026-12-19T08:00:00")
    assert "backup" in _ids(reminders.collect(TODAY, NOW))
    _backup(monkeypatch, extra_dir="G:/x", extra_ok=False)
    assert _ids(reminders.collect(TODAY, NOW))["extra"]["level"] == "bad"


def test_extension_version_reminder(monkeypatch):
    monkeypatch.setattr(statuses, "days", lambda: [])
    _backup(monkeypatch)
    monkeypatch.setattr(reminders, "disk_extension_version", lambda: "1.5.0")
    reminders.EXT["version"] = ""
    assert reminders.collect(TODAY, NOW) == []        # расширение ещё не выходило на связь
    reminders.EXT["version"] = "1.3.0"
    assert "ext" in _ids(reminders.collect(TODAY, NOW))
    reminders.EXT["version"] = "1.5.0"
    assert reminders.collect(TODAY, NOW) == []
