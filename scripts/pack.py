"""把 build/opinion-compass 打成 AiWorks 上传用的 zip（含 .env，zip 不入库）。"""
import zipfile
from pathlib import Path

src = Path(__file__).resolve().parent.parent / "build" / "opinion-compass"
out = src.parent / "opinion-compass.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in src.rglob("*"):
        if f.is_file() and "cache" not in f.parts:
            z.write(f, f.relative_to(src).as_posix())
print(out, out.stat().st_size // 1024, "KB", "含 .env" if (src / ".env").exists() else "缺 .env")
