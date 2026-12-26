import json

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
    assert code == 200 and data["home"] == "/admin" and gve.get_mode() == "gve"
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


def test_is_report_path():
    for p in ("/apk", "/apk.xlsx", "/sverka", "/sverka.xlsx", "/nauka"):
        assert gve.is_report_path(p)
    for p in ("/admin", "/api/home", "/acts", "/plan", "/api/mode"):
        assert not gve.is_report_path(p)


def test_strip_home_removes_only_reports():
    html = ("<div class='hm-bar'><a class='b' href='/apk'>Отчёт для АПК</a>"
            "<a class='b' href='/sverka'>Отчёт для сверки с бухгалтером</a>"
            "<a class='b' href='/nauka'>Отчёт для научной работы</a>"
            "<a class='b' href='/plan'>План дня</a><a class='b' href='/acts'>Все загруженные акты</a></div>")
    out = json.loads(gve.strip_home(json.dumps({"html": html}, ensure_ascii=False)))["html"]
    assert "/apk" not in out and "/sverka" not in out and "/nauka" not in out
    assert "План дня" in out and "Все загруженные акты" in out
    assert gve.strip_home("не json") == "не json"


def test_gve_admin_hides_sections_and_renames():
    page = ("<title>Меркурий-помощник</title><h1>Меркурий-помощник</h1>"
            "<script>function sec(id,title,tg,body){return `x`}</script>")
    out = gve.gve_admin(page)
    assert "Меркурий" not in out and "ГВЭ-помощник" in out
    for s in gve.HIDE_SECTIONS:
        assert f'"{s}"' in out
    wrapped = ("includes(id))return '';var h=gveSec0(id,title,tg,body);return id==='purp'?h+gveExtra():h}"
               "function gveSec0(id,title,tg,body){return `x`")
    assert out.count(wrapped) == 1
