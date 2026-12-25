"""Оформление: настройки, CSS, свои звуки, ссылка на тему на всех страницах, связка с расширением."""
import asyncio
import json
import re
from pathlib import Path

import pytest

from app import appearance as ap, chrome

ROOT = Path(__file__).resolve().parent.parent
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 20
MP3 = b"ID3\x03\x00" + b"\x00" * 30
OGG = b"OggS\x00\x02" + b"\x00" * 30
M4A = b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 20


class Req:
    def __init__(self, body=None, helper="1"):
        self._b, self.headers = body, ({"x-helper": helper} if helper else {})

    async def json(self):
        if self._b is None:
            raise ValueError("нет JSON")
        return self._b


class Up:
    def __init__(self, data, filename="звук.mp3"):
        self._d, self.filename = data, filename

    async def read(self):
        return self._d


def run(coro):
    return asyncio.run(coro)


def body(resp):
    return json.loads(resp.body)


# ---------- настройки ----------

def test_defaults_when_there_is_no_file(db):
    assert ap.load() == {"theme": "light", "accent": "#4338ca", "buttons": "classic", "background": "default"}


def test_save_and_load_round_trip(db):
    cfg = ap.save(theme="dark", accent="#0F766E", buttons="pill", background="moss")
    assert cfg == {"theme": "dark", "accent": "#0f766e", "buttons": "pill", "background": "moss"} == ap.load()
    assert ap.save(theme="system")["accent"] == "#0f766e"                       # остальное не трогается


def test_unknown_values_in_the_file_fall_back_to_defaults(db, tmp_path):
    (tmp_path / "appearance.json").write_text(json.dumps({"theme": "neon", "accent": "red;}body{display:none", "buttons": 5, "background": "x"}), encoding="utf-8")
    assert ap.load() == ap.DEFAULTS
    (tmp_path / "appearance.json").write_text("не json", encoding="utf-8")
    assert ap.load() == ap.DEFAULTS


@pytest.mark.parametrize("change", [{"theme": "neon"}, {"accent": "red"}, {"accent": "#12345"}, {"accent": "#12345g"}, {"accent": "#fff;}body{x:y"},
                                    {"buttons": "huge"}, {"background": "url(http://evil)"}, {}, [], "тема"])
def test_bad_changes_are_refused(change):
    values, err = ap.clean(change)
    assert values is None and err


def test_clean_keeps_only_known_fields():
    assert ap.clean({"theme": "dark", "accent": "#ABCDEF", "лишнее": 1}) == ({"theme": "dark", "accent": "#abcdef"}, None)


# ---------- CSS ----------

def test_default_css_changes_nothing_visible():
    css = ap.css(ap.DEFAULTS)
    assert css.startswith(":root{--mh-accent:#4338ca") and "!important" not in css and "invert" not in css


def test_accent_buttons_background_and_theme_rules():
    css = ap.css({"theme": "dark", "accent": "#7a2a1d", "buttons": "outline", "background": "tundra"})
    assert "--mh-accent:#7a2a1d" in css and "button.primary" in css and "border:2px solid var(--mh-accent)" in css
    assert "linear-gradient(180deg,#e3eef7" in css and "html{filter:invert(1) hue-rotate(180deg)" in css and ".xlw{filter:invert(1)" in css
    assert "prefers-color-scheme" not in css


def test_system_theme_dark_rules_only_inside_the_media_query():
    css = ap.css({**ap.DEFAULTS, "theme": "system"})
    assert css.count("prefers-color-scheme:dark") == 1 and css.index("invert(1)") > css.index("prefers-color-scheme")
    assert "invert" not in ap.css({**ap.DEFAULTS, "theme": "light"})


@pytest.mark.parametrize("key", list(ap.BUTTONS))
@pytest.mark.parametrize("bg", list(ap.BACKGROUNDS))
def test_every_choice_gives_balanced_css(key, bg):
    css = ap.css({**ap.DEFAULTS, "accent": "#be185d", "buttons": key, "background": bg, "theme": "system"})
    assert css.count("{") == css.count("}") and "</" not in css


# ---------- звуки ----------

@pytest.mark.parametrize("data,ext", [(WAV, "wav"), (MP3, "mp3"), (b"\xff\xfb\x90\x00" + b"\x00" * 20, "mp3"), (OGG, "ogg"), (M4A, "m4a"), (b"MZ\x90", None), (b"", None)])
def test_sniff_detects_the_type_by_content(data, ext):
    assert ap.sniff(data) == ext


def test_save_sound_stores_file_and_name_and_replaces_the_old_one(db):
    info, err = ap.save_sound("done", "Колокол.mp3", MP3)
    assert err is None and info["ext"] == "mp3" and info["name"] == "Колокол.mp3" and info["v"] > 0
    assert (db.DB.parent / "sounds" / "done.mp3").read_bytes() == MP3
    info, err = ap.save_sound("done", "сигнал.wav", WAV)
    assert err is None and info["ext"] == "wav" and not (db.DB.parent / "sounds" / "done.mp3").exists()          # старый файл убран
    assert set(ap.sounds_info()) == {"done"} and ap.sounds_info()["done"]["name"] == "сигнал.wav"


def test_sound_type_comes_from_the_content_not_the_file_name(db):
    info, err = ap.save_sound("error", "это.mp3", OGG)
    assert err is None and info["ext"] == "ogg"


@pytest.mark.parametrize("kind,data,message", [("done", b"", "Файл пустой"), ("done", b"MZ" + b"\x00" * 50, "Нужен звуковой файл"),
                                              ("done", WAV + b"\x00" * ap.SOUND_MAX, "больше"), ("alarm", WAV, "Неизвестный сигнал")])
def test_bad_sound_files_are_refused_and_nothing_is_saved(db, kind, data, message):
    info, err = ap.save_sound(kind, "x", data)
    assert info is None and message in err and ap.sounds_info() == {}


def test_delete_sound_returns_the_built_in_one(db):
    ap.save_sound("error", "e.ogg", OGG)
    ap.delete_sound("error")
    assert ap.sounds_info() == {} and not list((db.DB.parent / "sounds").glob("error.*"))
    ap.delete_sound("done")                                       # нечего удалять - не ошибка


# ---------- адреса ----------

def test_the_only_source_of_sounds_is_the_settings_folder(db):
    """Файлы из папки расширения больше не учитываются: звуки берутся только из data/sounds (то, что загружено в настройках)."""
    assert ap.sounds_info() == {} and ap.api_sound("done").status_code == 404
    ap.save_sound("done", "а.mp3", MP3)
    assert set(ap.sounds_info()) == {"done"} and "source" not in ap.sounds_info()["done"]
    assert not hasattr(ap, "_ext_dir")


def test_routes_need_the_helper_header(db):
    assert run(ap.api_save_appearance(Req({"theme": "dark"}, helper=""))).status_code == 403
    assert run(ap.api_upload_sound("done", Req(helper=""), Up(WAV))).status_code == 403
    assert run(ap.api_delete_sound("done", Req(helper=""))).status_code == 403
    assert ap.load() == ap.DEFAULTS


def test_save_route_returns_the_new_state(db):
    r = run(ap.api_save_appearance(Req({"theme": "dark", "buttons": "soft"})))
    out = body(r)
    assert r.status_code == 200 and out["ok"] and out["theme"] == "dark" and out["buttons"] == "soft" and ap.load()["theme"] == "dark"
    assert {o["key"] for o in out["options"]["buttons"]} == set(ap.BUTTONS) and out["options"]["accents"][0]["color"] == "#4338ca"
    bad = run(ap.api_save_appearance(Req({"accent": "красный"})))
    assert bad.status_code == 400 and not body(bad)["ok"]
    assert run(ap.api_save_appearance(Req(None))).status_code == 400


def test_upload_play_and_delete_routes(db):
    r = run(ap.api_upload_sound("done", Req(), Up(MP3, "мелодия.mp3")))
    assert r.status_code == 200 and body(r)["sounds"]["done"]["name"] == "мелодия.mp3"
    got = ap.api_sound("done")
    assert got.status_code == 200 and got.body == MP3 and got.media_type == "audio/mpeg"
    assert ap.api_sound("error").status_code == 404 and ap.api_sound("../etc/passwd").status_code == 404
    assert json.loads(ap.api_appearance().body)["sounds"]["done"]["ext"] == "mp3"
    bad = run(ap.api_upload_sound("done", Req(), Up("текст".encode("utf-8"))))
    assert bad.status_code == 400 and ap.sounds_info()["done"]["ext"] == "mp3"          # прежний звук цел
    r = run(ap.api_delete_sound("done", Req()))
    assert r.status_code == 200 and body(r)["sounds"] == {} and ap.api_sound("done").status_code == 404
    assert run(ap.api_delete_sound("alarm", Req())).status_code == 404


def test_theme_css_route(db):
    ap.save(theme="dark")
    r = ap.theme_css()
    assert r.media_type.startswith("text/css") and b"invert(1)" in r.body


# ---------- подключение к страницам ----------

def test_theme_link_goes_to_every_page_once():
    for page in ("<html><head><title>x</title></head><body>a</body></html>", "<!doctype html><meta charset='utf-8'><h1>акты</h1>", "<h1>без всего</h1>"):
        out = chrome.decorate("/plan", page)
        assert out.count('id="mh-theme"') == 1 and out.count('id="mh-gear"') == 1
        assert chrome.decorate("/plan", out) == out
    out = chrome.decorate("/plan", "<html><head><title>x</title></head><body></body></html>")
    assert out.index("mh-theme") < out.index("<title>")                                       # в начале, до стилей страницы
    start = chrome.decorate("/x", "<!doctype html><meta charset='utf-8'>")
    assert start.startswith("<!doctype html><script>document.documentElement.setAttribute('data-mh','page')</script><link id=\"mh-theme\"")


def test_page_kind_marker_tells_admin_from_report_pages():
    assert "setAttribute('data-mh','page')" in chrome.decorate("/apk", "<!doctype html><h1>АПК</h1>")
    admin = ('<html><head></head><body><header><nav><button data-tab="rules">Правила</button></nav><span class="svc"></span></header>'
             '<section id="tab-rules" class="hidden"></section></body></html>')
    assert "setAttribute('data-mh','admin')" in chrome.decorate("/admin", admin)
    assert "setAttribute('data-mh','page')" in chrome.decorate("/admin", "<html><body>другая</body></html>")      # нужных мест нет: обычная страница


@pytest.mark.parametrize("style,needle", [("outline", "border:2px solid var(--mh-accent)"), ("soft", "var(--mh-accent-line)"), ("raised", "var(--mh-accent-dark)")])
def test_button_styles_reach_the_plain_buttons_of_report_pages(style, needle):
    css = ap.css({**ap.DEFAULTS, "buttons": style})
    rule = next(x for x in css.split("}") if needle in x)
    assert 'html[data-mh="page"] button:not(.sec):not(.danger)' in rule and "button.primary" in rule          # и вкладки /admin, и кнопки /apk, /plan, /acts


def test_accent_reaches_report_pages_buttons_and_table_heads_but_not_the_default():
    css = ap.css({**ap.DEFAULTS, "accent": "#0f766e"})
    assert 'html[data-mh="page"] button:not(.sec):not(.danger)' in css and 'html[data-mh="page"] th{background:var(--mh-accent-soft)' in css
    assert "data-mh" not in ap.css(ap.DEFAULTS)                                    # без выбора страницы выглядят как раньше


def test_pill_and_raised_shape_every_button():
    assert "button,.hm-bar a.b{border-radius:999px" in ap.css({**ap.DEFAULTS, "buttons": "pill"})
    assert "button,.hm-bar a.b{box-shadow" in ap.css({**ap.DEFAULTS, "buttons": "raised"})


def test_admin_header_is_sticky_and_never_wraps():
    admin = ('<html><head></head><body><header><nav><button data-tab="rules">Правила</button></nav><span class="svc"></span></header>'
             '<section id="tab-rules" class="hidden"></section></body></html>')
    out = chrome.decorate("/admin", admin)
    assert "header{position:sticky;top:0" in out and "flex-wrap:nowrap!important" in out and "white-space:nowrap" in out
    assert "font-size:clamp(9px,1vw,14px)" in out                              # размеры от ширины окна: кнопки уменьшаются вместе
    assert "#sndBtn{min-width:11.8em" in out                                   # подпись «Звук включён/выключен» не двигает соседей


def test_admin_page_has_the_appearance_form_before_the_settings_script():
    admin = ('<html><head></head><body><header><nav><button data-tab="rules">Правила</button></nav><span class="svc"></span></header>'
             '<section id="tab-rules" class="hidden"></section></body></html>')
    out = chrome.decorate("/admin", admin)
    assert out.count('id="mh-theme"') == 1 and out.index("window.mhLookInit=") < out.index("openSettings=function") and "mhLookInit(look)" in out
    assert "/admin/api/appearance" in out and "/admin/api/sounds/" in out and 'data-sub="look">Оформление<' in out


# ---------- связка с расширением ----------

def read(*parts):
    return Path(ROOT, *parts).read_text(encoding="utf-8")


def test_extension_asks_the_service_for_the_custom_sound():
    bg, off = read("extension", "background.js"), read("extension", "offscreen.js")
    assert '"/api/appearance"' in bg and '"/api/sound/" + kind + "?v=" + own.v' in bg and 'target: "offscreen", kind, src: own.src || ""' in bg
    assert "play(m.kind, m.src)" in off and "async function play(kind, src)" in off
    assert '"/api/sound/{kind}"' in read("app", "appearance.py") and "/api/appearance" in read("app", "appearance.py")


def test_appearance_is_connected_to_the_service():
    src = read("app", "ext_api.py")
    assert "appearance_router" in src and re.search(r"app\.include_router\(appearance_router\)", src)
