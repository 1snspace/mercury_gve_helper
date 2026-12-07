from PIL import Image
from pathlib import Path

src = Path("mercury.png")
dst = Path("mercury.ico")

if not src.exists():
    raise SystemExit(f"е найден файл: {src.resolve()}")

img = Image.open(src).convert("RGBA")
img.save(
    dst,
    format="ICO",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
)

print("Создан файл:", dst.resolve())
