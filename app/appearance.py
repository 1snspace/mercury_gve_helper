"""Оформление сервиса: тема, акцентный цвет, стиль кнопок, фон и свои звуки сигналов.

Настройки лежат в data/appearance.json, свои звуки - в data/sounds/done.* и error.*. Стиль применяется ко всем страницам сервиса одним файлом
/theme.css (ссылку на него добавляет chrome.py), а звуки забирает расширение через /api/appearance и /api/sound/{done|error}.
Выбор делается в «Настройки → Оформление» на странице /admin; значения проверяются по белому списку, поэтому в CSS попадает только то, что выбрано из списка.
"""
import json
import re
import threading

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from . import act_store

router = APIRouter()
_lock = threading.Lock()

DEFAULTS = {"theme": "light", "accent": "#4338ca", "buttons": "classic", "background": "default"}
THEMES = {"light": "Светлая", "dark": "Тёмная", "system": "Как в системе"}
ACCENTS = [("#4338ca", "Индиго"), ("#1d4ed8", "Синий"), ("#0f766e", "Бирюзовый"), ("#15803d", "Зелёный"),
           ("#7a2a1d", "Бордовый"), ("#c2410c", "Оранжевый"), ("#be185d", "Малиновый"), ("#3f3f46", "Графит")]
BUTTONS = {
    "classic": ("Классические", ""),
    "outline": ("Контурные", "@MAIN@{background:transparent!important;color:var(--mh-accent)!important;border:2px solid var(--mh-accent)!important}"),
    "soft": ("Мягкие", "@MAIN@{background:var(--mh-accent-soft)!important;color:var(--mh-accent)!important;border:1px solid var(--mh-accent-line)!important}"),
    "pill": ("Круглые", "button,.hm-bar a.b{border-radius:999px!important}"),
    "raised": ("Объёмные", "button,.hm-bar a.b{box-shadow:0 2px 0 #0003,0 4px 8px #0002!important}button:active{transform:translateY(2px);box-shadow:none!important}"
                           "@MAIN@{box-shadow:0 3px 0 var(--mh-accent-dark),0 6px 10px #0003!important}"),
}
BACKGROUNDS = {
    "default": ("Как было", None),
    "white": ("Белый", "#ffffff"),
    "warm": ("Тёплый", "#f7f1e8"),
    "mist": ("Туман", "linear-gradient(160deg,#e6eefc,#f8fbff)"),
    "moss": ("Мох", "#eef3ea"),
    "tundra": ("Тундра", "linear-gradient(180deg,#e3eef7 0%,#f6f9fb 55%,#ecf1e6 100%)"),
    "dusk": ("Сумерки", "linear-gradient(160deg,#ece8f7,#f9f6fb)"),
}
PRIMARY = "button.primary,.hm-bar a.b,.subtabs button.on"
# Остальные страницы (/apk, /sverka, /nauka, /plan, /acts) рисуют кнопки без классов: главными считаем все, кроме .sec и .danger
PAGE_PRIMARY = 'html[data-mh="page"] button:not(.sec):not(.danger)'
MAIN = f"{PRIMARY},{PAGE_PRIMARY}"
DARK = ("html{filter:invert(1) hue-rotate(180deg)!important;background:#fff}"
        "img,video,canvas,iframe,.xlw{filter:invert(1) hue-rotate(180deg)}")        # таблицы актов и картинки остаются в своих цветах
SOUND_KINDS = {"done": "Успешное автозаполнение", "error": "Ошибка"}
SOUND_MAX = 3_000_000
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _dir():
    return act_store.DB.parent


def _path():
    return _dir() / "appearance.json"


def _sound_path(kind, ext):
    return _dir() / "sounds" / f"{kind}.{ext}"



def _read():
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load():
    """Настройки с подстановкой значений по умолчанию; всё непонятное в файле заменяется значением по умолчанию."""
    raw, out = _read(), dict(DEFAULTS)
    if raw.get("theme") in THEMES:
        out["theme"] = raw["theme"]
    if isinstance(raw.get("accent"), str) and HEX.match(raw["accent"]):
        out["accent"] = raw["accent"].lower()
    if raw.get("buttons") in BUTTONS:
        out["buttons"] = raw["buttons"]
    if raw.get("background") in BACKGROUNDS:
        out["background"] = raw["background"]
    return out


def clean(change):
    """-> (значения, ошибка). Принимает только известные поля и значения из списков."""
    if not isinstance(change, dict):
        return None, "Ожидается объект"
    out = {}
    for key, ok in (("theme", lambda v: v in THEMES), ("buttons", lambda v: v in BUTTONS), ("background", lambda v: v in BACKGROUNDS),
                    ("accent", lambda v: isinstance(v, str) and bool(HEX.match(v)))):
        if key in change:
            if not ok(change[key]):
                return None, f"Недопустимое значение: {key}"
            out[key] = change[key].lower() if key == "accent" else change[key]
    if not out:
        return None, "Нет настроек для сохранения"
    return out, None


def _write(data):
    _path().parent.mkdir(parents=True, exist_ok=True)
    tmp = _path().with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(_path())


def save(**changes):
    with _lock:
        raw = _read()
        raw.update(changes)
        _write(raw)
        return load()


# ------------------------------------------------------------------ звуки
def sniff(data):
    """Тип звукового файла по началу содержимого: wav, ogg, mp3, m4a или None."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return "mp3"
    if data[4:8] == b"ftyp":
        return "m4a"
    return None


MIME = {"wav": "audio/wav", "ogg": "audio/ogg", "mp3": "audio/mpeg", "m4a": "audio/mp4"}


def _find_sound(kind):
    """(тип, путь) загруженного в настройках звука; единственный источник звуков - data/sounds."""
    for ext in MIME:
        p = _sound_path(kind, ext)
        if p.exists():
            return ext, p
    return None


def sounds_info():
    """{kind: {name, ext, v}} только для сигналов со своим файлом; v меняется при замене файла (против кэша)."""
    names = _read().get("sound_names") or {}
    out = {}
    for kind in SOUND_KINDS:
        found = _find_sound(kind)
        if found:
            ext, p = found
            out[kind] = {"name": str(names.get(kind) or p.name), "ext": ext, "v": int(p.stat().st_mtime * 1000)}
    return out


def save_sound(kind, filename, data):
    """-> (info, ошибка)."""
    if kind not in SOUND_KINDS:
        return None, "Неизвестный сигнал"
    if not data:
        return None, "Файл пустой"
    if len(data) > SOUND_MAX:
        return None, f"Файл больше {SOUND_MAX // 1_000_000} МБ"
    ext = sniff(data)
    if not ext:
        return None, "Нужен звуковой файл: mp3, wav, ogg или m4a"
    with _lock:
        for e2 in MIME:
            _sound_path(kind, e2).unlink(missing_ok=True)
        p = _sound_path(kind, ext)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        raw = _read()
        raw.setdefault("sound_names", {})[kind] = (filename or p.name)[:120]
        _write(raw)
    return sounds_info()[kind], None


def delete_sound(kind):
    with _lock:
        for ext in MIME:
            _sound_path(kind, ext).unlink(missing_ok=True)
        raw = _read()
        (raw.get("sound_names") or {}).pop(kind, None)
        if raw:
            _write(raw)


# ------------------------------------------------------------------ CSS
def css(cfg=None):
    cfg = cfg or load()
    acc = cfg["accent"]
    out = [f":root{{--mh-accent:{acc};--mh-accent-soft:color-mix(in srgb,{acc} 12%,#fff);--mh-accent-line:color-mix(in srgb,{acc} 35%,#fff);"
           f"--mh-accent-dark:color-mix(in srgb,{acc} 65%,#000)}}"]
    if acc != DEFAULTS["accent"]:
        out.append(MAIN + "{background:var(--mh-accent)!important;border-color:var(--mh-accent)!important;color:#fff!important}"
                   'html[data-mh="page"] th{background:var(--mh-accent-soft)!important}'
                   "nav button.active{background:var(--mh-accent-soft)!important;color:var(--mh-accent)!important}"
                   "a{color:var(--mh-accent)}.hm-bar a.b{color:#fff}"
                   "#gearBtn:hover,#gearBtn.on,#mh-gear:hover{color:var(--mh-accent)!important;background:var(--mh-accent-soft)!important}"
                   ".hm-c{border-top-color:var(--mh-accent)!important}.hm-c h2{color:var(--mh-accent-dark)!important}")
    out.append(BUTTONS[cfg["buttons"]][1].replace("@MAIN@", MAIN))
    bg = BACKGROUNDS[cfg["background"]][1]
    if bg:
        out.append(f"html,body{{background:{bg}!important;background-attachment:fixed!important;min-height:100%}}")
    if cfg["theme"] == "dark":
        out.append(DARK)
    elif cfg["theme"] == "system":
        out.append(f"@media (prefers-color-scheme:dark){{{DARK}}}")
    return "\n".join(x for x in out if x)


THEME_LINK = '<link id="mh-theme" rel="stylesheet" href="/theme.css">'


def payload():
    cfg = load()
    return {**cfg, "sounds": sounds_info(),
            "options": {"themes": [{"key": k, "label": v} for k, v in THEMES.items()],
                        "accents": [{"color": c, "label": n} for c, n in ACCENTS],
                        "buttons": [{"key": k, "label": v[0]} for k, v in BUTTONS.items()],
                        "backgrounds": [{"key": k, "label": v[0], "css": v[1] or ""} for k, v in BACKGROUNDS.items()],
                        "sound_kinds": [{"key": k, "label": v} for k, v in SOUND_KINDS.items()]}}


# ------------------------------------------------------------------ адреса
def _guard(request: Request):
    return request.headers.get("x-helper") == "1"


@router.get("/theme.css")
def theme_css():
    return Response(css().encode("utf-8"), media_type="text/css; charset=utf-8", headers={"Cache-Control": "no-cache"})


@router.get("/api/appearance")
def api_appearance():
    return JSONResponse(payload())


@router.post("/admin/api/appearance")
async def api_save_appearance(request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False, "error": "Запрос не принят"}, status_code=403)
    try:
        change = await request.json()
    except ValueError:
        return JSONResponse({"ok": False, "error": "Ожидается JSON"}, status_code=400)
    values, err = clean(change)
    if err:
        return JSONResponse({"ok": False, "error": err}, status_code=400)
    save(**values)
    return JSONResponse({"ok": True, **payload()})


@router.get("/api/sound/{kind}")
def api_sound(kind: str):
    found = _find_sound(kind) if kind in SOUND_KINDS else None
    if not found:
        return JSONResponse({"error": "Свой звук не загружен"}, status_code=404)
    ext, p = found
    return Response(p.read_bytes(), media_type=MIME[ext], headers={"Cache-Control": "no-cache"})


@router.post("/admin/api/sounds/{kind}")
async def api_upload_sound(kind: str, request: Request, file: UploadFile = File(...)):
    if not _guard(request):
        return JSONResponse({"ok": False, "error": "Запрос не принят"}, status_code=403)
    info, err = save_sound(kind, getattr(file, "filename", "") or "", await file.read())
    if err:
        return JSONResponse({"ok": False, "error": err}, status_code=400)
    return JSONResponse({"ok": True, **payload()})


@router.post("/admin/api/sounds/{kind}/delete")
async def api_delete_sound(kind: str, request: Request):
    if not _guard(request):
        return JSONResponse({"ok": False, "error": "Запрос не принят"}, status_code=403)
    if kind not in SOUND_KINDS:
        return JSONResponse({"ok": False, "error": "Неизвестный сигнал"}, status_code=404)
    delete_sound(kind)
    return JSONResponse({"ok": True, **payload()})


# ------------------------------------------------------------------ интерфейс «Настройки → Оформление» (подключается из chrome.py)
LOOK_SCRIPT = r"""<style>
 .lk h4{margin:0 0 8px}.lk .tiles{display:flex;gap:10px;flex-wrap:wrap}
 .lk label.t{display:flex;flex-direction:column;gap:6px;align-items:center;border:2px solid #e4e4e7;border-radius:10px;padding:8px 12px;cursor:pointer;min-width:104px;background:#fff;color:#18181b}
 .lk label.t.on{border-color:var(--mh-accent,#4338ca);box-shadow:0 0 0 2px var(--mh-accent-soft,#eef2ff)}
 .lk label.t input{display:none}.lk .sw{width:30px;height:30px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 0 1px #d4d4d8}
 .lk .bg{width:84px;height:46px;border-radius:8px;border:1px solid #d4d4d8}.lk .smp{display:inline-block;padding:6px 14px;font-size:13px}
 .lk .snd{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:8px 0}.lk .snd b{min-width:230px}
</style><script>
window.mhLookInit=async function(root){
 const H={'Content-Type':'application/json','X-Helper':'1'},HF={'X-Helper':'1'};
 const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
 let S=null,MSG='',BAD=false;
 const TONES={done:{type:'sine',notes:[[523.25,.12],[659.25,.12],[783.99,.12],[1046.5,.35]],gap:0},
              error:{type:'square',notes:[[220,.28],[220,.28],[165,.5]],gap:.12}};
 function tone(kind){try{const c=new (window.AudioContext||window.webkitAudioContext)(),T=TONES[kind];let t=c.currentTime;
  T.notes.forEach(([f,d])=>{const o=c.createOscillator(),g=c.createGain();o.type=T.type;o.frequency.value=f;o.connect(g);g.connect(c.destination);
   g.gain.setValueAtTime(0.15,t);g.gain.exponentialRampToValueAtTime(0.001,t+d);o.start(t);o.stop(t+d+0.02);t+=d+T.gap})}catch(e){}}
 function play(kind){const s=S.sounds[kind];if(s){new Audio('/api/sound/'+kind+'?v='+s.v).play().catch(()=>tone(kind))}else tone(kind)}
 const say=(t,bad)=>{MSG=t;BAD=!!bad;const m=document.getElementById('lkMsg');if(m){m.textContent=t;m.className=bad?'err':'ok'}};
 function reloadCss(){const l=document.getElementById('mh-theme');if(l)l.href='/theme.css?v='+Date.now()}
 async function save(ch){
  try{const r=await fetch('/admin/api/appearance',{method:'POST',headers:H,body:JSON.stringify(ch)}),j=await r.json();
   if(!r.ok){say(j.error||'Не сохранилось',true);return}S=j;reloadCss();draw();say('Сохранено')}catch(e){say('Сервис недоступен',true)}
 }
 async function upload(kind,file){
  if(!file)return;const fd=new FormData();fd.append('file',file);
  try{const r=await fetch('/admin/api/sounds/'+kind,{method:'POST',headers:HF,body:fd}),j=await r.json();
   if(!r.ok){say(j.error||'Не загрузилось',true);return}S=j;draw();say('Звук загружен')}catch(e){say('Сервис недоступен',true)}
 }
 async function drop(kind){
  try{const r=await fetch('/admin/api/sounds/'+kind+'/delete',{method:'POST',headers:HF}),j=await r.json();
   if(!r.ok){say(j.error||'Не получилось',true);return}S=j;draw();say('Возвращён встроенный сигнал')}catch(e){say('Сервис недоступен',true)}
 }
 function smp(key){const a=S.accent,m={classic:`background:${a};color:#fff;border-radius:8px`,outline:`background:transparent;color:${a};border:2px solid ${a};border-radius:8px`,
  soft:`background:color-mix(in srgb,${a} 12%,#fff);color:${a};border:1px solid color-mix(in srgb,${a} 35%,#fff);border-radius:8px`,
  pill:`background:${a};color:#fff;border-radius:999px`,raised:`background:${a};color:#fff;border-radius:8px;box-shadow:0 3px 0 color-mix(in srgb,${a} 65%,#000)`};return m[key]||m.classic}
 function tile(name,val,on,inner){return `<label class="t ${on?'on':''}"><input type="radio" name="${name}" value="${esc(val)}" ${on?'checked':''}>${inner}</label>`}
 function draw(){
  const o=S.options;
  root.innerHTML=`<div class="lk">
   <div class="card"><h4>Тема</h4><div class="tiles">${o.themes.map(t=>tile('theme',t.key,S.theme===t.key,`<span>${esc(t.label)}</span>`)).join('')}</div></div>
   <div class="card"><h4>Акцентный цвет</h4><div class="tiles">${o.accents.map(a=>tile('accent',a.color,S.accent===a.color,`<span class="sw" style="background:${a.color}"></span><span>${esc(a.label)}</span>`)).join('')}
    <label class="t"><input type="color" id="lkColor" value="${esc(S.accent)}" style="display:block;width:40px;height:30px;padding:0;border:none;background:none"><span>Свой цвет</span></label></div></div>
   <div class="card"><h4>Стиль кнопок</h4><div class="tiles">${o.buttons.map(b=>tile('buttons',b.key,S.buttons===b.key,`<span class="smp" style="${smp(b.key)}">Кнопка</span><span>${esc(b.label)}</span>`)).join('')}</div></div>
   <div class="card"><h4>Фон</h4><div class="tiles">${o.backgrounds.map(b=>tile('background',b.key,S.background===b.key,`<span class="bg" style="background:${b.css||'#f6f7f9'}"></span><span>${esc(b.label)}</span>`)).join('')}</div></div>
   <div class="card"><h4>Звуки расширения</h4><small>Играют в Меркурии при успешном автозаполнении и при ошибке. Подойдёт mp3, wav, ogg или m4a до 3 МБ. Включить и выключить звук можно кнопкой «Звук» на главной.</small>
    ${o.sound_kinds.map(k=>{const s=S.sounds[k.key];return `<div class="snd"><b>${esc(k.label)}</b><span>${s?'Свой файл: '+esc(s.name):'Встроенный сигнал'}</span>
     <button class="sec" data-play="${k.key}">▶ Прослушать</button>
     <label class="sec" style="cursor:pointer;border:1px solid #d4d4d8;border-radius:8px;padding:7px 14px;background:#fff;color:#18181b">Загрузить свой звук…<input type="file" data-up="${k.key}" accept=".mp3,.wav,.ogg,.m4a,audio/*" style="display:none"></label>
     ${s?`<button class="sec" data-drop="${k.key}">Вернуть встроенный</button>`:''}</div>`}).join('')}</div>
   <p id="lkMsg" class="${BAD?'err':'ok'}">${esc(MSG)}</p></div>`;
  root.querySelectorAll('input[type=radio]').forEach(r=>r.onchange=()=>save({[r.name]:r.value}));
  const c=document.getElementById('lkColor');if(c)c.onchange=()=>save({accent:c.value});
  root.querySelectorAll('[data-play]').forEach(b=>b.onclick=()=>play(b.dataset.play));
  root.querySelectorAll('[data-drop]').forEach(b=>b.onclick=()=>drop(b.dataset.drop));
  root.querySelectorAll('[data-up]').forEach(i=>i.onchange=()=>upload(i.dataset.up,i.files[0]));
 }
 try{S=await (await fetch('/api/appearance')).json();draw()}catch(e){root.innerHTML='<div class="card err">Сервис недоступен</div>'}
};
</script>"""
