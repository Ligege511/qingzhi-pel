#!/usr/bin/env python3
"""把仓库组装成可直接托管/部署的发布目录 _site/。

用法：
    python tools/build_site.py

数据流（与 .github/workflows/deploy.yml 保持一致）：
    data/records.csv -> data/records.js -> _site/
"""

from __future__ import annotations

import shutil
import os
import subprocess
import sys
from pathlib import Path

# 统一 stdout/stderr 为 UTF-8，避免 Windows GBK 控制台打印中文报错
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"


def run(*args: str) -> None:
    print("▸", " ".join(args), flush=True)
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run([sys.executable, *args], cwd=ROOT, env=env)
    if result.returncode != 0:
        sys.exit(result.returncode)


def main() -> None:
    run("tools/csv_to_records.py", "--no-fonts")

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)

    shutil.copy2(ROOT / "index.html", SITE / "index.html")
    shutil.copytree(ROOT / "assets", SITE / "assets")

    data_dir = SITE / "data"
    data_dir.mkdir()
    shutil.copy2(ROOT / "data" / "records.js", data_dir / "records.js")
    shutil.copy2(ROOT / "data" / "player.json", data_dir / "player.json")

    (SITE / ".nojekyll").touch()
    run("tools/stamp_assets.py", str(SITE))

    print("\n发布目录已生成：", SITE)


if __name__ == "__main__":
    main()
