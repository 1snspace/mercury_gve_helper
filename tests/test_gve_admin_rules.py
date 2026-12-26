from app import gve


def _page():
    return ("<html><body><script>" + gve.SEC_OLD
            + "`<div id=\"sec-${id}\"><h3>${title}</h3></div>`}</script></body></html>")


def test_gve_admin_adds_vse_and_autofill_sections():
    out = gve.gve_admin(_page())
    assert "function gveExtra()" in out
    assert "id==='purp'?h+gveExtra():h" in out
    assert "function gveSec0(id,title,tg,body){return `<div" in out


def test_gve_admin_still_hides_removed_sections_and_keeps_purposes():
    out = gve.gve_admin(_page())
    for sec in ("tol", "shelf", "pack", "labels", "notice", "acted"):
        assert '"%s"' % sec in out
    assert '"purp"' not in out
