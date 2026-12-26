"""Локальный сервис: хранилище актов + проверка карточек и шаблонов для расширения.
Запуск: python run.py   Главная: http://localhost:8000/"""
import html, os, shutil, tempfile
from urllib.parse import quote
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from .card_rules import check_card, FREEZE_MIN, FREEZE_MAX
from .act_parser import parse_act
from .template_rules import check_template
from .template_extras import find_extras
from .autofill import build_expected, notice_issues
from . import act_store
from .acts_page import router as acts_router
from .admin import router as admin_router
from .diagnostics import router as diag_router
from .home import router as home_router
from .science import router as science_router
from .plan import router as plan_router
from .raw_plan import raw_plan
from .raw_freeze import raw_freeze_plan, raw_freeze_match
from .reminders import router as reminders_router
from .settings import router as settings_router
from .backup import router as backup_router
from .appearance import router as appearance_router
from .rules_check import router as rules_check_router
from .chrome import process as chrome_process
from .gve import router as gve_router, mode_middleware

app = FastAPI(title="Меркурий-помощник")


@app.middleware("http")
async def _chrome(request, call_next):
    return await chrome_process(request, await call_next(request))

app.middleware("http")(mode_middleware)

@app.post("/api/raw_freeze_plan")
def api_raw_freeze_plan(data: dict):
    try:
        return raw_freeze_plan(data)
    except Exception as ex:
        return {"error": f"Ошибка плана сырья: {type(ex).__name__}: {ex}"}

@app.post("/api/raw_freeze_match")
def api_raw_freeze_match(data: dict):
    try:
        return raw_freeze_match(data)
    except Exception as ex:
        return {"error": f"Ошибка подбора записи: {type(ex).__name__}: {ex}"}

@app.post("/api/raw_plan")
def api_raw_plan(data: dict):
    try:
        return raw_plan(data)
    except Exception as ex:
        return {"error": f"Ошибка плана сырья: {type(ex).__name__}: {ex}"}

@app.get("/favicon.ico")
async def favicon():
    from fastapi.responses import FileResponse
    from pathlib import Path
    icon = Path(__file__).resolve().parent / "static" / "mercury.png"
    return FileResponse(icon, media_type="image/png")

e = html.escape
STYLE = ("<style>body{font:15px Arial;margin:24px;max-width:1000px}table{border-collapse:collapse}"
         "td,th{border:1px solid #bbb;padding:4px 8px}th{background:#f1e6e2}.n{color:#b26a00}"
         ".err{color:#c62828}button{cursor:pointer}fieldset{margin:12px 0;max-width:640px}</style>")

app.include_router(acts_router)
app.include_router(diag_router)
app.include_router(admin_router)
app.include_router(home_router)
app.include_router(science_router)
app.include_router(plan_router)
app.include_router(reminders_router)
app.include_router(settings_router)
app.include_router(backup_router)
app.include_router(appearance_router)
app.include_router(rules_check_router)
app.include_router(gve_router)


def _save_upload(file, act_date, point):
    """Разбирает загруженный xlsx и сохраняет акт. Возвращает (id, parsed) или бросает ValueError."""
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "act.xlsx")
    try:
        with open(path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        parsed = parse_act(path, file.filename or "", act_date or None, point or None)
        if not parsed["point"]:
            raise ValueError("Не удалось определить убойник — укажите его вручную")
        return act_store.save_act(parsed, file.filename), parsed
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.get("/api/ping")
def ping():
    return {"ok": True}


@app.get("/api/acts")
def api_acts():
    return act_store.list_acts()


@app.post("/api/upload_act")
async def api_upload_act(file: UploadFile = File(...), act_date: str = Form(""), point: str = Form("")):
    try:
        act_id, parsed = _save_upload(file, act_date, point)
    except Exception as ex:
        return {"error": f"Ошибка чтения файла: {ex}"}
    act = act_store.get_act(act_id)
    return {"ok": True, "id": act_id, "label": act["label"], "owners": len(parsed["scopes"]), "notes": parsed["notes"]}


@app.post("/api/check_card")
def api_check_card(card: dict):
    try:
        card = act_store.attach_act(card)
    except Exception as ex:
        return {"point": None, "frozen": None, "issues": [
            {"level": "error", "field": "act", "message": f"Ошибка чтения акта: {type(ex).__name__}: {ex}"}]}
    result = check_card(card)
    try:
        result["issues"] += notice_issues(card)
    except Exception:
        pass
    return result


@app.post("/api/check_template")
def api_check_template(data: dict):
    try:
        return check_template(data)
    except Exception as ex:
        return {"point": None, "frozen": None, "issues": [
            {"level": "error", "message": f"Внутренняя ошибка проверки шаблона: {type(ex).__name__}: {ex}"}]}


@app.post("/api/template_extras")
def api_template_extras(data: dict):
    try:
        return find_extras(data)
    except Exception as ex:
        return {"error": f"Ошибка поиска лишних строк: {type(ex).__name__}: {ex}"}


@app.post("/api/expected")
def api_expected(card: dict):
    try:
        return build_expected(card)
    except Exception as ex:
        return {"error": f"Ошибка расчёта: {type(ex).__name__}: {ex}"}


@app.post("/upload")
async def upload(file: UploadFile = File(...), act_date: str = Form(""), point: str = Form("")):
    try:
        act_id, _ = _save_upload(file, act_date, point)
    except Exception as ex:
        return RedirectResponse("/admin?msg=" + quote(f"Ошибка чтения файла: {ex}"), status_code=303)
    return RedirectResponse(f"/act/{act_id}", status_code=303)


@app.post("/acts/{act_id}/delete")
def delete(act_id: int):
    act_store.delete_act(act_id)
    return RedirectResponse("/acts", status_code=303)


@app.get("/act/{act_id}", response_class=HTMLResponse)
def view(act_id: int, scope: str = ""):
    a = act_store.get_act(act_id, scope or None)
    if not a:
        return RedirectResponse("/admin?msg=" + quote("Акт не найден"), status_code=303)
    f = lambda v: "" if v is None else f"{v:g}"
    body = ""
    for name, r in a["rows"].items():
        wd, wf = r.get("w_d"), r.get("w_f")
        pct = f"{(wd - wf) / wd * 100:.2f}%" if wd and wf is not None else ""
        bad = pct and not (FREEZE_MIN <= (wd - wf) / wd * 100 <= FREEZE_MAX)
        body += (f"<tr><td>{e(name)}</td><td>{f(r.get('qty_d'))}</td><td>{f(wd)}</td><td>{f(r.get('qty_f'))}</td>"
                 f"<td>{f(wf)}</td><td class='{'err' if bad else ''}'>{pct}</td></tr>")
    tabs = " · ".join(
        (f"<b>{e(s['title'])}</b>" if s["key"] == a["scope"] else f"<a href='/act/{act_id}?scope={quote(s['key'])}'>{e(s['title'])}</a>")
        for s in a["scopes_list"])
    notes = "".join(f"<li class='n'>{e(n)}</li>" for n in a["notes"]) or "<li>Замечаний к акту нет</li>"
    return (f"<!doctype html><meta charset='utf-8'><title>{e(a['label'])}</title>{STYLE}<p><a href='/acts'>← к списку актов</a> · <a href='/'>на главную</a></p>"
            f"<h1>Акт {e(a['label'])}</h1><p>Вариант данных: {tabs}</p>"
            "<table><tr><th>Строка акта</th><th>Кол-во парн.</th><th>Вес парной</th><th>Кол-во замор.</th>"
            f"<th>Вес замороженный</th><th>Выморозка</th></tr>{body}</table>"
            f"<h3>Что заметил при загрузке</h3><ul>{notes}</ul>")
