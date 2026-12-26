import json
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"


def _read(name):
    return (EXT / name).read_text(encoding="utf-8")


def test_manifest_loads_gve_fill_after_content():
    manifest = json.loads(_read("manifest.json"))
    scripts = next(s["js"] for s in manifest["content_scripts"] if "content.js" in s["js"])
    assert "gve_fill.js" in scripts and scripts.index("gve_fill.js") > scripts.index("content.js")
    assert (EXT / "gve_fill.js").exists()
    assert manifest["version"] == "1.10.0"


def test_manifest_scripts_all_exist():
    manifest = json.loads(_read("manifest.json"))
    for block in manifest["content_scripts"]:
        for name in block["js"]:
            assert (EXT / name).exists(), name


def test_background_routes_and_helper_header():
    bg = _read("background.js")
    for route, url in (("gve_groups", "/api/gve/groups"), ("gve_animals", "/api/gve/animals/"),
                       ("gve_calc", "/api/gve/calculate-weights"), ("gve_status", "/api/gve/status")):
        assert route + ":" in bg and url in bg
    assert 'postHelper(msg.data)' in bg and '"X-Helper": "1"' in bg
    assert "chrome.runtime.onMessage.addListener" in bg and "routes[msg.type]" in bg and "playSound" in bg


def test_gve_fill_keeps_original_selectors_and_fields():
    js = _read("gve_fill.js")
    for part in ("#tbodyAnimalList tr.animal-list-row", "a.manual-add.animal-list-action-link", "animalmarkingnumber",
                 "animalsex", "animalage", "animalweight", "await sleep(900)", "await sleep(120)"):
        assert part in js
    assert 'a.sex === "м" ? "1" : "2"' in js


def test_gve_fill_uses_helpers_defined_in_content_js():
    js, content = _read("gve_fill.js"), _read("content.js")
    for name in ("mhPanel", "ask", "waitFor", "sleep", "q"):
        assert name in js
    assert "function mhPanel(" in content and "const ask =" in content and "async function waitFor(" in content
    assert "const sleep =" in content and "const q =" in content


def test_gve_fill_does_not_queue_pages():
    js = _read("gve_fill.js")
    assert "location.href" not in js and "window.location" not in js
