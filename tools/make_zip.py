"""Create StockVision_AI_Project.zip (inside the project root) for distribution.

The archive contains one top-level folder ``StockVision_AI/`` with everything except
venv/, .git/, caches and the zip itself.  Usage: python tools/make_zip.py
"""
from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "StockVision_AI_Project.zip"
EXCLUDE_DIRS = {"venv", ".venv", ".git", "__pycache__", ".pytest_cache"}
EXCLUDE_FILES = {ZIP.name}


def main() -> None:
    n = 0
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT)
            if any(part in EXCLUDE_DIRS for part in rel.parts) or p.name in EXCLUDE_FILES or p.is_dir():
                continue
            info = zipfile.ZipInfo.from_file(p, arcname=f"StockVision_AI/{rel.as_posix()}")
            if p.name == "run.sh":
                info.external_attr = (0o100755 << 16)  # keep run.sh executable on macOS/Linux
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, p.read_bytes())
            n += 1
    print(f"wrote {ZIP.name}: {n} files, {ZIP.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
