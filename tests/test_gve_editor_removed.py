from app import gve


def _page():
    return ("<html><body><nav><button data-tab=\"rules\">Правила</button></nav>"
            '<section id="tab-rules" class="hidden"></section>'
            "<script>" + gve.SEC_OLD + "`x`}</script></body></html>")


def test_rules_check_filter_hides_freeze_and_removed_sections():
    out = gve.gve_admin(_page())
    assert "/admin/api/rules/check" in out
    for key in ("freeze", "act_editor", "tolerance_kg", "shelf_life", "packaging", "notice"):
        assert key in gve.RULES_CHECK_FILTER
    assert out.count(gve.RULES_CHECK_FILTER) == 1


def test_rules_tab_stays_in_gve():
    out = gve.gve_admin(_page())
    assert 'data-tab="rules"' in out and 'id="tab-rules"' in out
