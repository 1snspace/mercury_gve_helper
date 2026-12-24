"""Связка расширения со службой плана дня: расширение шлёт «транзакция оформлена», служба принимает это по тому же адресу."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_background_forwards_plan_done_to_the_service_address():
    assert re.search(r'plan_done:\s*async\s*\(\)\s*=>\s*unwrap\(await call\("/api/plan_done", post\(msg\.data\)\)\)', read("extension", "background.js"))


def test_day_run_reports_after_a_successful_mark():
    src = read("extension", "day_run.js")
    mark = src[src.index("const mark = async () => {"):]
    mark = mark[:mark.index("};")]
    assert 'ask("mark_act"' in mark and 'ask("plan_done"' in mark
    assert mark.index('ask("mark_act"') < mark.index('ask("plan_done"')              # сначала отметка дня, потом план
    assert "lines: readSection(" in mark and "frozen: isFrozenPage()" in mark          # часть определяется так же, как отметка «заморожены»


def test_service_serves_the_address_the_extension_uses():
    assert '"/api/plan_done"' in read("app", "plan.py")
    assert "plan_router" in read("app", "ext_api.py")
