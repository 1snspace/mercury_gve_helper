import pytest

from app import act_store, gve


@pytest.fixture(autouse=True)
def _tmp_db(monkeypatch, tmp_path):
    monkeypatch.setattr(act_store, "DB", tmp_path / "mercury.db")


def test_default_is_hs():
    assert gve.get_mode() == "hs"


def test_set_and_get():
    assert gve.set_mode("gve") == "gve"
    assert gve.get_mode() == "gve"
    gve.set_mode("hs")
    assert gve.get_mode() == "hs"


@pytest.mark.parametrize("text", ["[1, 2]", "не json", '{"mode": "xx"}', ""])
def test_broken_file_gives_hs(text):
    (act_store.DB.parent / "mode.json").write_text(text, encoding="utf-8")
    assert gve.get_mode() == "hs"


def test_set_bad_mode_raises():
    with pytest.raises(ValueError):
        gve.set_mode("xx")


def test_apply_mode():
    code, data = gve.apply_mode({"mode": "gve"})
    assert code == 200 and data["home"] == "/gve" and gve.get_mode() == "gve"
    for bad in ({"mode": "xx"}, {}, None, ["gve"]):
        assert gve.apply_mode(bad)[0] == 400
    assert gve.get_mode() == "gve"


def test_inject_once_before_body_end():
    page = "<html><body>x</body></html>"
    out = gve.inject(page)
    assert out.count('id="mh-mode"') == 1
    assert out.index('id="mh-mode"') < out.index("</body>")
    assert gve.inject(out) == out
    assert 'id="mh-mode"' in gve.inject("без тега")
