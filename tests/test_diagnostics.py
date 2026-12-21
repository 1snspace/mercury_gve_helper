from app import diagnostics as d


def test_diagnostics_runs_and_has_valid_format():
    res = d.run_checks()
    assert res
    for r in res:
        assert set(r) == {"name", "status", "detail", "hint"}
        assert r["status"] in (d.OK, d.WARN, d.FAIL)


def test_failing_check_does_not_break_the_rest():
    def boom():
        raise RuntimeError("тест")
    out = d._guard("Проверка", boom)
    assert out[0]["status"] == d.FAIL and "тест" in out[0]["detail"]


def test_button_is_injected_once():
    page = '<span class="svc"><button>x</button></span></body>'
    html = d.inject(page)
    assert html.count("runDiag()\">Диагностика") == 1 and "diagBox" in html
