"""Диагностика одной кнопкой: страница /admin получает кнопку «Диагностика» в шапке.

Подключение в ext_api.py (до admin_router, чтобы эта версия страницы /admin имела приоритет):
    from .diagnostics import router as diag_router
    app.include_router(diag_router)
    app.include_router(admin_router)
Проверки только читают: база и правила не меняются, отчёт собирается в памяти.
"""
import json
import os
import platform
import shutil
import sqlite3
import sys
from datetime import date
from importlib import metadata

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

router = APIRouter()
APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP_DIR)
OK, WARN, FAIL = "ok", "warn", "fail"

RULES_KEYS = ["tolerance_kg", "freeze_percent", "freeze_delay_days", "shelf_life", "purpose_by_kind",
              "purpose_carcass", "packaging", "sack_kg", "labels", "stamp_codes", "notice", "weights"]
REQUIRED_ROUTES = ["/api/ping", "/api/acts", "/api/check_card", "/api/check_template", "/api/template_extras",
                   "/api/expected", "/api/raw_plan", "/api/raw_freeze_plan", "/api/raw_freeze_match",
                   "/admin/api/mark-act", "/admin/api/days", "/admin/api/rules"]


def _r(name, status, detail="", hint=""):
    return {"name": name, "status": status, "detail": detail, "hint": hint}


def _guard(name, fn):
    """Любая ошибка внутри проверки становится строкой «Проблема», а не падением всей диагностики."""
    try:
        return fn()
    except Exception as ex:
        return [_r(name, FAIL, f"{type(ex).__name__}: {ex}", "Пришлите этот текст разработчику")]


def _service():
    out = []
    pk = []
    for p in ("fastapi", "uvicorn", "openpyxl"):
        try:
            pk.append(f"{p} {metadata.version(p)}")
        except Exception:
            pk.append(f"{p}: не найден")
    out.append(_r("Сервис", OK, f"Python {platform.python_version()}, {platform.system()} {platform.release()}; " + ", ".join(pk)))
    return out


def _database():
    from . import act_store
    out = []
    path = str(act_store.DB)
    folder = os.path.dirname(path)
    probe = os.path.join(folder, ".diag_probe")
    try:
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        out.append(_r("Папка data: запись", OK, folder))
    except Exception as ex:
        out.append(_r("Папка data: запись", FAIL, f"{type(ex).__name__}: {ex}",
                      "Нет прав на запись в папку data: акты не сохранятся"))
    try:
        free = shutil.disk_usage(folder).free / 1024 ** 2
        out.append(_r("Свободное место", OK if free > 500 else WARN, f"{free:,.0f} МБ".replace(",", " "),
                      "" if free > 500 else "Меньше 500 МБ: освободите место на диске"))
    except Exception:
        pass
    if not os.path.exists(path):
        out.append(_r("База актов", WARN, "файла mercury.db ещё нет", "Появится после загрузки первого акта"))
        return out
    size = os.path.getsize(path) / 1024
    c = sqlite3.connect(path)
    try:
        integrity = c.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        n = last = None
        if "acts_v3" in tables:
            n = c.execute("SELECT COUNT(*) FROM acts_v3").fetchone()[0]
            row = c.execute("SELECT act_date, uploaded_at FROM acts_v3 ORDER BY id DESC LIMIT 1").fetchone()
            last = row and f"акт за {row[0]}, загружен {row[1]}"
    finally:
        c.close()
    if integrity != "ok":
        out.append(_r("База актов", FAIL, f"проверка целостности: {integrity}",
                      "Остановите сервис и восстановите mercury.db из копии"))
    elif n is None:
        out.append(_r("База актов", WARN, f"{size:,.0f} КБ, таблицы актов нет".replace(",", " "), "Загрузите акт"))
    else:
        out.append(_r("База актов", OK if n else WARN, f"{size:,.0f} КБ; актов: {n}; последний: {last or '—'}".replace(",", " "),
                      "" if n else "В базе нет актов"))
    return out


def _rules():
    path = os.path.join(ROOT, "rules.json")
    if not os.path.exists(path):
        return [_r("Правила rules.json", FAIL, "файл не найден", "Без правил проверки не работают")]
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    miss = [k for k in RULES_KEYS if k not in data]
    out = []
    if miss:
        out.append(_r("Правила rules.json", WARN, "нет разделов: " + ", ".join(miss),
                      "Часть правил возьмётся по умолчанию; откройте вкладку «Правила» и сохраните разделы"))
    else:
        out.append(_r("Правила rules.json", OK, f"читаются, разделов: {len(data)}"))
    bad = []
    for sex in ("male", "female"):
        for row in (data.get("weights") or {}).get(sex, []):
            if len(row) != 4 or row[0] > row[1] or row[2] > row[3]:
                bad.append(f"{sex}: {row}")
    if bad:
        out.append(_r("Таблица весов", WARN, "некорректные строки: " + "; ".join(bad[:3]), "Исправьте во вкладке «Правила»"))
    return out


def _files():
    out = []
    tpl = os.path.join(ROOT, "templates", "otchet_apk_shablon.xlsx")
    out.append(_r("Шаблон отчёта для бухгалтера", OK if os.path.exists(tpl) else FAIL,
                  "templates/otchet_apk_shablon.xlsx " + ("на месте" if os.path.exists(tpl) else "не найден"),
                  "" if os.path.exists(tpl) else "Без шаблона отчёт не соберётся: верните файл в папку templates"))
    bl = os.path.join(ROOT, "data", "apk_baseline.json")
    if os.path.exists(bl):
        try:
            with open(bl, encoding="utf-8") as f:
                json.load(f)
            out.append(_r("Данные января (apk_baseline.json)", OK, "читаются"))
        except Exception as ex:
            out.append(_r("Данные января (apk_baseline.json)", FAIL, f"{type(ex).__name__}: {ex}", "Файл повреждён"))
    else:
        out.append(_r("Данные января (apk_baseline.json)", WARN, "файла нет", "Блок «С января по ноябрь» в отчёте будет пустым"))
    return out


def _extension():
    ext = os.path.join(ROOT, "extension")
    mp = os.path.join(ext, "manifest.json")
    if not os.path.exists(mp):
        return [_r("Расширение", FAIL, "extension/manifest.json не найден", "Папка расширения повреждена")]
    with open(mp, encoding="utf-8") as f:
        mf = json.load(f)
    need = set((mf.get("background") or {}).get("service_worker", "").split())
    for cs in mf.get("content_scripts", []):
        need.update(cs.get("js", []))
    need.add((mf.get("action") or {}).get("default_popup", ""))
    need.discard("")
    missing = sorted(p for p in need if not os.path.exists(os.path.join(ext, p)))
    ver = mf.get("version", "?")
    if missing:
        return [_r("Расширение", FAIL, f"версия {ver}; нет файлов: " + ", ".join(missing),
                   "Скопируйте папку extension из репозитория целиком")]
    bg = os.path.join(ext, "background.js")
    has_mark = os.path.exists(bg) and "mark_act" in open(bg, encoding="utf-8").read()
    return [_r("Расширение (файлы на диске)", OK if has_mark else WARN,
               f"версия {ver}, все файлы на месте" + ("" if has_mark else "; в background.js нет маршрута mark_act"),
               "После изменений откройте chrome://extensions → «Обновить» и перезагрузите страницу Меркурия. "
               "Версия в списке расширений должна совпасть с этой." if has_mark else
               "Автоотметка «забиты/заморожены» не заработает: обновите background.js")]


def _all_paths(app):
    """Все адреса сервиса. Новые версии FastAPI не раскладывают подключённые роутеры в app.routes,
    поэтому основной источник - схема OpenAPI, запасной - обход маршрутов с вложенными."""
    paths = set()
    try:
        paths |= set((app.openapi() or {}).get("paths", {}))
    except Exception:
        pass

    def walk(routes):
        for r in routes:
            p = getattr(r, "path", None)
            if p:
                paths.add(p)
            for attr in ("routes", "original_routes"):
                sub = getattr(r, attr, None)
                if sub:
                    walk(sub)
            sub_router = getattr(r, "router", None) or getattr(r, "original_router", None)
            if sub_router is not None and getattr(sub_router, "routes", None):
                walk(sub_router.routes)
    walk(app.routes)
    return paths


def _sounds():
    import time
    from . import settings
    folder = os.path.join(ROOT, "extension", "sounds")
    found = {}
    for kind in ("done", "error"):
        for ext in ("mp3", "wav", "ogg"):
            if os.path.exists(os.path.join(folder, f"{kind}.{ext}")):
                found[kind] = f"{kind}.{ext}"
                break
    names = {"done": "готово", "error": "ошибка"}
    detail = "; ".join(f"{names[k]}: {found.get(k, 'встроенный сигнал')}" for k in ("done", "error"))
    out = [_r("Звуковые сигналы", OK, detail,
              "Свои звуки: файлы done.mp3 и error.mp3 в extension/sounds/ (см. README в этой папке)" if not found else "")]
    cfg = settings.load()
    seen = settings.SEEN
    if seen["t"]:
        ago = int(time.time() - seen["t"])
        ago_s = f"{ago} с назад" if ago < 120 else f"{ago // 60} мин назад"
        out.append(_r("Звук: настройка", OK, f"на сервере звук {'включён' if cfg['sound'] else 'выключен'}; расширение читало её {ago_s}"))
    else:
        out.append(_r("Звук: настройка", WARN, f"на сервере звук {'включён' if cfg['sound'] else 'выключен'}; расширение её ещё не запрашивало",
                      "Расширение подаёт сигнал только после прогона. Если выключенный звук всё равно играет, в браузере старая версия расширения: обновите его"))
    return out


def _routes(app):
    if app is None:
        return []
    have = _all_paths(app)
    miss = [p for p in REQUIRED_ROUTES if p not in have]
    if miss:
        return [_r("Адреса сервиса", FAIL, "не найдены: " + ", ".join(miss), "Перезапустите сервис; если не помогло, проверьте ext_api.py")]
    return [_r("Адреса сервиса", OK, f"все {len(REQUIRED_ROUTES)} нужных адресов зарегистрированы")]


def _modules():
    bad = []
    for fn in sorted(os.listdir(APP_DIR)):
        if fn.endswith(".py"):
            p = os.path.join(APP_DIR, fn)
            try:
                with open(p, encoding="utf-8") as f:
                    compile(f.read(), p, "exec")
            except SyntaxError as ex:
                bad.append(f"{fn}: строка {ex.lineno}: {ex.msg}")
    if bad:
        return [_r("Файлы программы", FAIL, "; ".join(bad), "Эти файлы не запустятся после перезапуска сервиса")]
    return [_r("Файлы программы", OK, "синтаксических ошибок нет")]


def _report():
    from . import apk_report
    import io
    import openpyxl
    recs = [
        {"point": "tazovsky", "owner": "Иванов Иван Иванович", "kind": "private", "free_heads": 2, "free_kg": 150.5,
         "proc_heads": 1, "proc_kg": 70.0, "util_heads": 0, "util_kg": 0},
        {"point": "tazovsky", "owner": "Бригада № 5", "kind": "brigade", "free_heads": 3, "free_kg": 210.0,
         "proc_heads": 0, "proc_kg": 0, "util_heads": 1, "util_kg": 20.0},
        {"point": "antipauta", "owner": "Мохако", "kind": "spok", "free_heads": 1, "free_kg": 80.0,
         "proc_heads": 0, "proc_kg": 0, "util_heads": 0, "util_kg": 0},
    ]
    today = date.today()
    data = apk_report.build_xlsx_bytes(recs, today, apk_report.load_baseline(today.year))
    wb = openpyxl.load_workbook(io.BytesIO(data))
    return [_r("Отчёт для бухгалтера", OK, f"собирается на тестовых данных; листы: {', '.join(wb.sheetnames)}; {len(data) // 1024} КБ")]


def _backups():
    import datetime
    from . import backup
    st = backup.status()
    out = []
    if not st["items"]:
        out.append(_r("Копии базы", WARN, "копий ещё нет", "Нажмите «Копии» → «Копия сейчас»; при работе сервиса копия создаётся сама"))
    else:
        age = (datetime.datetime.now() - datetime.datetime.fromisoformat(st["newest"])).total_seconds() / 3600
        out.append(_r("Копии базы", OK if age < 48 else WARN,
                      f"копий: {len(st['items'])}; последняя {st['items'][0]['when']} ({st['items'][0]['reason']})",
                      "" if age < 48 else "Последней копии больше 2 суток: проверьте, что сервис работает постоянно"))
    if not st["extra_dir"]:
        out.append(_r("Копия на Google Диск", WARN, "вторая папка не задана", "Кнопка «Копии» → укажите папку Google Диска для компьютера"))
    elif not st["extra_ok"]:
        out.append(_r("Копия на Google Диск", FAIL, f"папка недоступна: {st['extra_dir']}", "Проверьте, что Google Диск запущен и диск подключён"))
    else:
        out.append(_r("Копия на Google Диск", WARN if st["last_error"] else OK,
                      f"{st['extra_dir']}; копий там: {st['extra_count']}" + (f"; {st['last_error']}" if st["last_error"] else "")))
    return out


def _hygiene():
    junk = [f"app/{f}" for f in os.listdir(APP_DIR) if f.endswith((".bak", ".orig", ".tmp"))]
    for f in ("diag2.py",):
        if os.path.exists(os.path.join(ROOT, f)):
            junk.append(f)
    if junk:
        return [_r("Лишние файлы в проекте", WARN, ", ".join(junk), "Резервные копии и старые скрипты лучше убрать из репозитория")]
    return [_r("Лишние файлы в проекте", OK, "нет")]


def run_checks(app=None):
    out = []
    for name, fn in (("Сервис", _service), ("База", _database), ("Правила", _rules), ("Файлы", _files),
                     ("Расширение", _extension), ("Звуки", _sounds), ("Адреса", lambda: _routes(app)), ("Программа", _modules),
                     ("Отчёт", _report), ("Копии", _backups), ("Порядок в проекте", _hygiene)):
        out += _guard(name, fn)
    return out


@router.get("/admin/api/diagnostics")
def api_diagnostics(request: Request):
    res = run_checks(request.app)
    summary = {s: sum(1 for r in res if r["status"] == s) for s in (OK, WARN, FAIL)}
    return JSONResponse({"summary": summary, "checks": res, "date": date.today().isoformat()})


BUTTON = '<button onclick="runDiag()">Диагностика</button>'
BOX = r"""
<div id="diagBox" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:50">
 <div style="background:#fff;max-width:860px;margin:5vh auto;border-radius:12px;padding:20px;max-height:88vh;overflow:auto">
  <div style="display:flex;align-items:center;gap:12px"><h3 style="margin:0">Диагностика</h3><span id="diagSum"></span>
   <span style="margin-left:auto"><button class="sec" onclick="copyDiag()">Скопировать</button>
   <button class="sec" onclick="document.getElementById('diagBox').style.display='none'">Закрыть</button></span></div>
  <div id="diagBody" style="margin-top:12px"></div></div></div>
<script>
let DIAG=null;
const DI={ok:'✔',warn:'⚠',fail:'✖'},DC={ok:'#166534',warn:'#b26a00',fail:'#c62828'};
async function runDiag(){
 const box=document.getElementById('diagBox'),b=document.getElementById('diagBody');
 box.style.display='block';b.innerHTML='<small>Проверяю…</small>';document.getElementById('diagSum').textContent='';
 try{DIAG=await (await fetch('/admin/api/diagnostics')).json()}catch(e){b.innerHTML='<span class="err">Сервис не ответил</span>';return}
 const s=DIAG.summary;
 document.getElementById('diagSum').innerHTML=`<span class="ok">ок: ${s.ok}</span> · <span class="warn">внимание: ${s.warn}</span> · <span class="err">проблемы: ${s.fail}</span>`;
 b.innerHTML='<table>'+DIAG.checks.map(c=>`<tr><td style="width:28px;color:${DC[c.status]};font-weight:bold">${DI[c.status]}</td>
  <td style="width:230px"><b>${esc(c.name)}</b></td><td>${esc(c.detail)}${c.hint?`<br><small style="color:${DC[c.status]}">${esc(c.hint)}</small>`:''}</td></tr>`).join('')+'</table>';
}
function copyDiag(){
 if(!DIAG)return;
 const t='Диагностика Меркурий-помощника '+DIAG.date+'\n'+DIAG.checks.map(c=>`[${c.status.toUpperCase()}] ${c.name}: ${c.detail}${c.hint?' | '+c.hint:''}`).join('\n');
 if(navigator.clipboard)navigator.clipboard.writeText(t);else{const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();document.execCommand('copy');a.remove()}
}
</script>
"""


def inject(page):
    """Добавляет на /admin кнопки «Копии» и «Диагностика», их окна и блок напоминаний."""
    try:
        from .backup import BUTTON as BK_BUTTON, BOX as BK_BOX
    except Exception:
        BK_BUTTON, BK_BOX = "", ""
    try:
        from .reminders import BOX as REM_BOX
    except Exception:
        REM_BOX = ""
    try:
        from .settings import BUTTON as SND_BUTTON, BOX as SND_BOX
    except Exception:
        SND_BUTTON, SND_BOX = "", ""
    page = page.replace('<span class="svc">', '<span class="svc">' + SND_BUTTON + BK_BUTTON + BUTTON, 1)
    page = page.replace("<main>", '<main><div id="remBox"></div>', 1)
    boxes = BK_BOX + BOX + REM_BOX + SND_BOX
    return page.replace("</body>", boxes + "</body>", 1) if "</body>" in page else page + boxes


@router.get("/admin", response_class=HTMLResponse)
def admin_page_with_diag():
    from .admin import PAGE
    return inject(PAGE)
