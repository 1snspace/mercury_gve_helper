"""Обвязка страниц (шестерёнка, «Настройки» на /admin) и выгрузка базы актов."""
import asyncio
import json
import sqlite3
from types import SimpleNamespace

from app import backup, chrome
from tests.helpers import make_act, owner

# Те места страницы /admin, за которые цепляется обвязка (как в admin.py после вкладки «Редактор актов»)
ADMIN = ('<!DOCTYPE html><html><head><title>Меркурий-помощник</title></head><body>'
         '<header><h1>Меркурий-помощник</h1><nav><button data-tab="days" class="active">Дни</button>'
         '<button data-tab="editor">Редактор актов</button><button data-tab="rules">Правила</button></nav>'
         '<span class="svc"><button onclick="svc(\'restart\')">Перезапустить сервис</button></span></header><main>'
         '<section id="tab-rules" class="hidden"><div class="card">правила</div></section></main><script>var x=1;</script></body></html>')


def hdr(resp, name):
    return next((v for k, v in resp.headers.items() if k.lower() == name.lower()), None)


def run(method, path, body, ctype="text/html; charset=utf-8", status=200, headers=None):
    """Прогоняет ответ через chrome.process с имитацией запроса и потокового ответа Starlette."""
    async def chunks():
        for i in range(0, len(body), 7):                       # ответ приходит кусками
            yield body[i:i + 7]
    resp = SimpleNamespace(headers={"content-type": ctype, "content-length": str(len(body)), **(headers or {})},
                           body_iterator=chunks(), status_code=status)
    req = SimpleNamespace(method=method, url=SimpleNamespace(path=path))
    return resp, asyncio.run(chrome.process(req, resp))


def html_of(resp):
    return resp.body.decode("utf-8")


# ---------- обвязка ----------

def test_admin_gets_the_gear_in_the_header_and_settings_sections():
    _, out = run("GET", "/admin", ADMIN.encode("utf-8"))
    page = html_of(out)
    assert out.status_code == 200 and "text/html" in out.media_type
    assert 'id="gearBtn"' in page and page.index('id="gearBtn"') < page.index("</header>")
    assert page.index('id="gearBtn"') > page.index('class="svc"')                  # справа от кнопок сервиса
    assert 'nav button[data-tab="rules"]{display:none}' in page                    # вкладка «Правила» переехала в «Настройки»
    assert 'data-sub="rules">Правила<' in page and 'data-sub="look">Оформление<' in page
    assert "/admin/api/export/db" in page and "/admin/api/export/acts.json" in page
    assert page.rindex("openSettings") < page.rindex("</body>") and page.count('id="mh-gear"') == 0
    assert "location.hash==='#settings'" in page


def test_other_pages_get_a_fixed_gear_linking_to_settings():
    for path, src in (("/plan", "<html><body><h1>План</h1></body></html>"), ("/bare", "<h1>без тела</h1>")):
        page = html_of(run("GET", path, src.encode("utf-8"))[1])
        assert page.count('id="mh-gear"') == 1 and 'href="/admin#settings"' in page
    page = html_of(run("GET", "/plan", b"<html><body><h1>x</h1></body></html>")[1])
    assert page.index('id="mh-gear"') < page.index("</body>")


def test_admin_without_the_expected_places_falls_back_to_the_fixed_gear():
    page = html_of(run("GET", "/admin", "<html><body>другая страница</body></html>".encode("utf-8"))[1])
    assert page.count('id="mh-gear"') == 1 and 'id="gearBtn"' not in page


def test_the_gear_is_added_only_once():
    once = chrome.decorate("/plan", "<body>x</body>")
    assert chrome.decorate("/plan", once) == once
    admin = chrome.decorate("/admin", ADMIN)
    assert chrome.decorate("/admin", admin) == admin


def test_json_and_non_get_responses_are_returned_as_they_are():
    resp, out = run("GET", "/api/home", b'{"html": "<body></body>"}', ctype="application/json")
    assert out is resp
    resp, out = run("POST", "/upload", b"<body>form</body>")
    assert out is resp


def test_status_other_headers_and_broken_bytes_are_kept():
    _, out = run("GET", "/x", "<body>нет</body>".encode("utf-8"), status=404, headers={"x-test": "1"})
    assert out.status_code == 404 and hdr(out, "x-test") == "1" and 'id="mh-gear"' in html_of(out)
    _, bad = run("GET", "/x", b"<body>\xff\xfe</body>")
    assert bad.body == b"<body>\xff\xfe</body>"                                    # не текст в UTF-8: отдаём как есть


def test_the_new_content_length_is_not_the_old_one():
    resp, out = run("GET", "/plan", b"<body>x</body>")
    assert hdr(out, "content-length") in (None, str(len(out.body)))


# ---------- выгрузка базы ----------

def test_db_export_is_a_real_sqlite_copy(db, tmp_path):
    db.save_act(make_act(point="tazovsky", date="2026-12-10", fingerprint="t", scopes={"br": owner("Бригада № 5", "spk", {"Оленина, овал": {"qty_d": 10, "w_d": 500.0}})}), "t.xlsx")
    data = backup.db_bytes()
    assert data.startswith(b"SQLite format 3")
    out = tmp_path / "copy.db"
    out.write_bytes(data)
    assert sqlite3.connect(out).execute("SELECT COUNT(*) FROM acts_v3").fetchone()[0] == 1


def test_db_export_without_a_database_is_a_clear_404(db):
    assert backup.db_bytes() is None
    r = backup.export_db()
    assert r.status_code == 404 and "акт" in json.loads(r.body)["error"]


def test_routes_return_both_files_with_names(db):
    db.save_act(make_act(point="gyda", date="2026-12-09", fingerprint="g", scopes={"__total__": owner("Все", "", {})}), "g.xlsx")
    r = backup.export_db()
    assert r.status_code == 200 and r.body.startswith(b"SQLite format 3")
    assert "attachment" in hdr(r, "content-disposition") and ".db" in hdr(r, "content-disposition")
    j = backup.export_acts()
    assert j.status_code == 200 and "attachment" in hdr(j, "content-disposition") and ".json" in hdr(j, "content-disposition")


def test_acts_json_contains_every_act_in_readable_form(db):
    db.save_act(make_act(point="tazovsky", date="2026-12-10", fingerprint="a", scopes={"br": owner("Бригада № 5", "spk", {"Камус": {"qty_d": 40}})}), "кириллица.xlsx")
    db.save_act(make_act(point="antipauta", date="2026-12-09", fingerprint="b", scopes={"iv": owner("Иванов")}), "b.xlsx")
    raw = backup.export_acts().body.decode("utf-8")
    payload = json.loads(raw)
    assert payload["count"] == 2 and payload["version"] == 1 and len(payload["acts"]) == 2
    first, second = payload["acts"]
    assert (first["point"], first["date"]) == ("antipauta", "2026-12-09")          # по дате
    assert second["filename"] == "кириллица.xlsx" and second["data"]["scopes"]["br"]["rows"]["Камус"]["qty_d"] == 40
    assert "кириллица" in raw and "\\u" not in raw                                  # не экранируется в \uXXXX


def test_acts_json_of_an_empty_base(db):
    payload = backup.acts_payload()
    assert payload["count"] == 0 and payload["acts"] == []
