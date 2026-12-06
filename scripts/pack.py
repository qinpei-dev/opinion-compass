"""把 build/opinion-compass 打成 AiWorks 上传用的 zip（含 .env，zip 不入库）。

ZIP 内是单一项目目录前缀 opinion-compass/，scf_bootstrap 带 0755 权限。
"""
import zipfile
from pathlib import Path

src = Path(__file__).resolve().parent.parent / "build" / "opinion-compass"
out = src.parent / "opinion-compass.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        info = zipfile.ZipInfo.from_file(f, f"{src.name}/{f.relative_to(src).as_posix()}")
        info.compress_type = zipfile.ZIP_DEFLATED
        info.create_system = 3  # Unix，否则解压时忽略权限位
        info.external_attr = ((0o100755 if f.name == "scf_bootstrap" else 0o100644) << 16)
        z.writestr(info, f.read_bytes())
names = zipfile.ZipFile(out).namelist()
print(out, out.stat().st_size // 1024, "KB", len(names), "files", "含 .env" if f"{src.name}/.env" in names else "缺 .env")
