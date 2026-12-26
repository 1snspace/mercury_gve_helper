from app import editor_api, gve


def _page():
    return ("<html><body><nav>" + editor_api.NAV_BTN + '<button data-tab="rules">Правила</button></nav>'
            + editor_api.SECTION + '<section id="tab-rules" class="hidden"></section>'
            + "<script>" + gve.SEC_OLD + "`x`}</script>" + editor_api.SCRIPT + "</body></html>")


def test_editor_tab_removed_in_gve():
    out = gve.gve_admin(_page())
    assert "Редактор актов" not in out
    assert 'data-tab="editor"' not in out and 'id="tab-editor"' not in out
    assert "edRulesCard" not in out and "edLoadList" not in out
    assert 'data-tab="rules"' in out and 'id="tab-rules"' in out


def test_editor_tab_still_present_in_source_page():
    page = _page()
    assert 'data-tab="editor"' in page and "edRulesCard" in page


def test_rules_check_filter_hides_freeze_and_removed_sections():
    out = gve.gve_admin(_page())
    assert "/admin/api/rules/check" in out
    for key in ("freeze", "act_editor", "tolerance_kg", "shelf_life", "packaging", "notice"):
        assert key in gve.RULES_CHECK_FILTER
    assert out.count(gve.RULES_CHECK_FILTER) == 1
