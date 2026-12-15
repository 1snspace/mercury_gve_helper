from pathlib import Path
import re

p = Path("app/ext_api.py")
s = p.read_text(encoding="utf-8")

if "/favicon.ico" in s:
    print("аршрут favicon уже есть")
else:
    m = re.search(r"app\s*=\s*FastAPI\([^)]*\)", s)
    if not m:
        raise SystemExit("е найдено создание FastAPI app")

    route = '''

@app.get("/favicon.ico")
async def favicon():
    from fastapi.responses import FileResponse
    from pathlib import Path
    icon = Path(__file__).resolve().parent / "static" / "mercury.png"
    return FileResponse(icon, media_type="image/png")
'''

    s = s[:m.end()] + route + s[m.end():]
    p.write_text(s, encoding="utf-8")
    print("аршрут favicon добавлен")
