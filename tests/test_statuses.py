"""Отметки «забиты» и «заморожены»: от них зависит, какие дни считаются закрытыми и что напоминает сервис."""
from tests.helpers import make_act, owner
from app import statuses


def _save(db, **kw):
    return db.save_act(make_act(**kw), "act.xlsx")


def _two_owners(**kw):
    return {"ivanov": owner("Иванов"), "petrov": owner("Петров"), **kw}


def test_is_total():
    assert statuses.is_total("__total__") and statuses.is_total("__total__2")
    assert not statuses.is_total("ivanov") and not statuses.is_total(None) and not statuses.is_total("")


def test_no_acts_no_days(db):
    assert statuses.days() == []
    assert statuses.unclosed() == []


def test_day_is_open_then_half_then_closed(db):
    _save(db)
    state = lambda: statuses.days()[0]["state"]
    assert state() == "open"
    statuses.mark("tazovsky", "2026-12-10", "ivanov", slaughtered=True)
    assert state() == "half"
    statuses.mark("tazovsky", "2026-12-10", "ivanov", frozen=True)
    assert state() == "closed"


def test_day_closes_only_when_every_owner_is_done(db):
    _save(db, scopes=_two_owners())
    statuses.mark("tazovsky", "2026-12-10", "ivanov", slaughtered=True, frozen=True)
    assert statuses.days()[0]["state"] == "half"
    statuses.mark("tazovsky", "2026-12-10", "petrov", slaughtered=True, frozen=True)
    assert statuses.days()[0]["state"] == "closed"


def test_mark_can_be_removed_and_none_keeps_the_other_flag(db):
    _save(db)
    statuses.mark("tazovsky", "2026-12-10", "ivanov", slaughtered=True, frozen=True)
    statuses.mark("tazovsky", "2026-12-10", "ivanov", slaughtered=False)       # frozen=None: не трогаем
    o = statuses.days()[0]["owners"][0]
    assert o["slaughtered"] is False and o["frozen"] is True


def test_total_row_is_ignored_when_real_owners_exist(db):
    _save(db, scopes={"__total__": owner("Все владельцы"), "ivanov": owner("Иванов")})
    owners = statuses.days()[0]["owners"]
    assert [o["owner"] for o in owners] == ["ivanov"]


def test_old_act_with_only_total_still_works(db):
    _save(db, scopes={"__total__": owner("Все владельцы")})
    d = statuses.days()[0]
    assert [o["owner"] for o in d["owners"]] == ["__total__"] and d["state"] == "open"
    statuses.mark("tazovsky", "2026-12-10", "__total__", slaughtered=True, frozen=True)
    assert statuses.days()[0]["state"] == "closed"


def test_mark_on_total_applies_to_all_real_owners(db):
    _save(db, scopes=_two_owners(__total__=owner("Все владельцы")))
    statuses.mark("tazovsky", "2026-12-10", "__total__", slaughtered=True)
    owners = statuses.days()[0]["owners"]
    assert len(owners) == 2 and all(o["slaughtered"] for o in owners)


def test_owner_state(db):
    _save(db, scopes=_two_owners())
    statuses.mark("tazovsky", "2026-12-10", "ivanov", slaughtered=True)
    assert statuses.owner_state("tazovsky", "2026-12-10", "ivanov") == (True, False, "half")
    assert statuses.owner_state("tazovsky", "2026-12-10", "petrov") == (False, False, "half")
    assert statuses.owner_state("tazovsky", "2026-12-10", "__total__") == (False, False, "half")   # не все забиты
    assert statuses.owner_state("tazovsky", "2020-01-01", "ivanov") == (False, False, "open")      # дня нет


def test_marks_are_separate_per_point_and_day(db):
    _save(db, point="tazovsky", date="2026-12-10", fingerprint="a")
    _save(db, point="antipauta", date="2026-12-10", fingerprint="b")
    _save(db, point="tazovsky", date="2026-12-11", fingerprint="c")
    statuses.mark("tazovsky", "2026-12-10", "ivanov", slaughtered=True, frozen=True)
    states = {(d["point"], d["day"]): d["state"] for d in statuses.days()}
    assert states == {("tazovsky", "2026-12-10"): "closed", ("antipauta", "2026-12-10"): "open",
                      ("tazovsky", "2026-12-11"): "open"}


def test_days_are_sorted_newest_first(db):
    for i, day in enumerate(("2026-12-08", "2026-12-12", "2026-12-10")):
        _save(db, date=day, fingerprint=str(i))
    assert [d["day"] for d in statuses.days()] == ["2026-12-12", "2026-12-10", "2026-12-08"]


def test_unclosed_filters_closed_and_later_days(db):
    for i, day in enumerate(("2026-12-08", "2026-12-10", "2026-12-12")):
        _save(db, date=day, fingerprint=str(i))
    statuses.mark("tazovsky", "2026-12-08", "ivanov", slaughtered=True, frozen=True)
    assert [d["day"] for d in statuses.unclosed("2026-12-11")] == ["2026-12-10"]
    assert [d["day"] for d in statuses.unclosed("2026-12-12")] == ["2026-12-12", "2026-12-10"]


def test_mark_range_respects_dates_and_point(db):
    _save(db, point="tazovsky", date="2026-12-08", fingerprint="a", scopes=_two_owners())
    _save(db, point="tazovsky", date="2026-12-10", fingerprint="b")
    _save(db, point="antipauta", date="2026-12-10", fingerprint="c")
    _save(db, point="tazovsky", date="2026-12-12", fingerprint="d")
    n = statuses.mark_range("2026-12-10", since="2026-12-09", point="tazovsky")
    assert n == 1                                                  # только Тазовский 10.12 с одним владельцем
    closed = {(d["point"], d["day"]) for d in statuses.days() if d["state"] == "closed"}
    assert closed == {("tazovsky", "2026-12-10")}
    assert statuses.mark_range("2026-12-31") == 5                  # всех владельцев всех дней: 2 + 1 + 1 + 1
    assert all(d["state"] == "closed" for d in statuses.days())
