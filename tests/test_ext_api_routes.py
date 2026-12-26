"""Сервис в режиме ГВЭ: удалённые маршруты ХС не регистрируются, нужные адреса на месте."""
from app.ext_api import app

REMOVED = ("/api/check_card", "/api/check_template", "/api/template_extras", "/api/expected",
           "/api/raw_plan", "/api/raw_freeze_plan", "/api/raw_freeze_match")
KEPT = ("/api/ping", "/api/acts", "/api/upload_act", "/api/gve/groups", "/api/gve/calculate-weights", "/api/gve/status")


def test_hs_routes_are_gone():
    paths = set(app.openapi()["paths"])
    assert not [p for p in REMOVED if p in paths]


def test_gve_and_base_routes_remain():
    paths = set(app.openapi()["paths"])
    assert not [p for p in KEPT if p not in paths]
