"""Живой вес животных: расширение связано по тем же именам, что объявлены в файлах, и подключено в правильном порядке."""
import json
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"


def read(name):
    return (EXT / name).read_text(encoding="utf-8")


def declared(text, name):
    return re.search(rf"(const\s+{name}\s*=|function\s+{name}\s*\(|async\s+function\s+{name}\s*\()", text) is not None


def test_weight_files_are_connected_in_the_right_order():
    order = json.loads(read("manifest.json"))["content_scripts"][-1]["js"]
    assert "weight_logic.js" in order and "live_weight.js" in order
    assert order.index("template_cleanup.js") < order.index("weight_logic.js") < order.index("live_weight.js") < order.index("day_run.js")
    assert order.index("content.js") < order.index("weight_logic.js")


def test_live_weight_uses_only_declared_names():
    live, logic = read("live_weight.js"), read("weight_logic.js")
    used = set(re.findall(r"\b(mhw[A-Za-z]+)\s*\(", live)) | {"mhwFmt"}
    missing = sorted(n for n in used if not declared(logic, n))
    assert not missing, f"в live_weight.js вызваны, но не объявлены в weight_logic.js: {missing}"
    content, cleanup = read("content.js"), read("template_cleanup.js")
    for name in ("q", "setVal", "sleep", "ask", "mhPanel"):
        assert declared(content, name), f"{name} не объявлена в content.js"
    for name in ("mhLoad", "MH_RAW_KEY", "mhEsc"):
        assert declared(cleanup, name), f"{name} не объявлена в template_cleanup.js"


def test_the_weight_is_passed_from_the_plan_to_the_add_page():
    cleanup = read("template_cleanup.js")
    assert "weight: res.weight == null ? null : res.weight" in cleanup          # «Открыть добавление сырья» запоминает вес из плана
    assert "живой вес по плану" in cleanup
