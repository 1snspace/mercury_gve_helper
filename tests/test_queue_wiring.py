"""Очередь транзакций: расширение, «Весь день» и сервис связаны по одним и тем же именам и адресам."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"


def read(*parts):
    return Path(ROOT, *parts).read_text(encoding="utf-8")


def order():
    return json.loads(read("extension", "manifest.json"))["content_scripts"][-1]["js"]


def test_queue_files_are_connected_in_the_right_order():
    o = order()
    assert "queue_logic.js" in o and "queue_run.js" in o
    assert o.index("content.js") < o.index("queue_logic.js") < o.index("queue_run.js") < o.index("day_run.js")
    assert o.index("day_logic.js") < o.index("queue_run.js")


def test_every_logic_function_used_by_queue_run_exists_in_queue_logic():
    logic, run = read("extension", "queue_logic.js"), read("extension", "queue_run.js")
    defined = set(re.findall(r"function\s+(mhq\w+)\s*\(", logic))
    used = set(re.findall(r"\b(mhq[A-Z]\w*)\s*\(", run))
    assert used, "queue_run.js не использует queue_logic.js"
    assert used <= defined, f"в queue_run.js вызваны, но не объявлены: {sorted(used - defined)}"
    consts_defined = set(re.findall(r"const\s+(MHQ_\w+)\s*=", logic))
    consts_used = set(re.findall(r"\b(MHQ_[A-Z_]+)\b", run))
    assert consts_used <= consts_defined, f"константы не объявлены: {sorted(consts_used - consts_defined)}"


def test_queue_run_only_uses_helpers_from_content_js():
    content = read("extension", "content.js")
    for fn in ("q", "sleep", "waitFor", "ask", "runInPage", "mhPanel"):
        assert re.search(rf"(const\s+{fn}\s*=|function\s+{fn}\s*\()", content), f"{fn} не объявлена в content.js"
    run = read("extension", "queue_run.js")
    assert re.search(r"\bmhPanel\(", run) and 'ask("plan_queue"' in run and 'ask("sound"' in run


def test_day_run_reports_to_the_queue_at_every_exit():
    src = read("extension", "day_run.js")
    assert 'typeof mhQueue !== "undefined"' in src                      # без queue_run.js «Весь день» работает как раньше
    assert src.count("Q.onDayStop(") >= 6 and "Q.onDayDone(tx())" in src and "Q.takeAuto(tx())" in src
    assert "if (!auto && !confirm(" in src                              # человек по-прежнему подтверждает запуск сам


def test_the_queue_url_is_served():
    assert re.search(r'plan_queue:\s*async\s*\(\)\s*=>\s*unwrap\(await call\("/api/plan_queue"\)\)', read("extension", "background.js"))
    assert '"/api/plan_queue"' in read("app", "plan.py")
