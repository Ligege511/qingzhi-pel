#!/usr/bin/env python3
"""自托管字体：把 Inter 与 Noto Sans SC 子集化到页面实际用到的字符。

为什么这样做：
  Google Fonts 的中文字体按 unicode-range 切成上百个分片，且在境内不可达。
  这里把两份字重下载一次、按实际字符子集化，产出 2~3 个小 woff2 放到 assets/fonts/，
  页面不再依赖任何外部域名。

用法：
    python tools/build_fonts.py

当 records.csv 新增了生僻字时重跑一次即可（csv_to_records.py 会自动调用）。
产物：
    assets/fonts/inter-{200,300,400,500}.woff2
    assets/fonts/noto-sans-sc-{200,300,400,500}.woff2
    assets/fonts.css
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".fontcache"
OUT_DIR = ROOT / "assets" / "fonts"
OUT_CSS = ROOT / "assets" / "fonts.css"
CHARSET_STAMP = OUT_DIR / ".charset"

# 200（展示）/ 300（正文与标题）/ 400（小标签）/ 500（仅金色强调）
WEIGHTS = (200, 300, 400, 500)
WEIGHT_STAMP = "/".join(str(w) for w in WEIGHTS)

UA = "Mozilla/5.0 (Windows NT 6.1; WOW64; rv:27.0) Gecko/20100101 Firefox/27.0"
CSS_API = (
    "https://fonts.googleapis.com/css2"
    f"?family=Inter:wght@{';'.join(map(str, WEIGHTS))}"
    f"&family=Noto+Sans+SC:wght@{';'.join(map(str, WEIGHTS))}"
    "&display=swap"
)

SOURCES = [  # 用来收集字符的文件
    ROOT / "index.html",
    ROOT / "assets" / "app.js",
    ROOT / "assets" / "site.js",
    ROOT / "data" / "records.js",
    ROOT / "data" / "player.json",
]

# 兜底字符：ASCII 可见字符 + 中英标点 + 常用符号
BASE_CHARS = (
    "".join(chr(c) for c in range(0x20, 0x7F))
    + "·—–…‰′″‹›«»"
    + "　、。〃々〈〉《》「」『』【】〔〕〖〗！＂＃＄％＆＇（）＊＋，－．／"
    + "０１２３４５６７８９：；＜＝＞？＠［＼］＾＿｀｛｜｝～"
    + "←↑→↓↔↕↖↗↘↙"
)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def collect_chars() -> str:
    chars: set[str] = set(BASE_CHARS)
    for path in SOURCES:
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        chars.update(ch for ch in text if ch.isprintable() or ch == "　")
    return "".join(sorted(chars))


def download_sources() -> list[tuple[str, int, Path]]:
    """返回 [(family, weight, woff 缓存路径)]。"""
    CACHE.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(CSS_API, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        css = resp.read().decode("utf-8")

    blocks = re.findall(r"@font-face\s*\{(.*?)\}", css, re.S)
    items: list[tuple[str, int, Path]] = []
    for block in blocks:
        family = re.search(r"font-family:\s*'([^']+)'", block)
        weight = re.search(r"font-weight:\s*(\d+)", block)
        url = re.search(r"url\((https://[^)]+)\)", block)
        if not (family and weight and url):
            continue
        fam = family.group(1)
        w = int(weight.group(1))
        slug = re.sub(r"[^a-z0-9]+", "-", fam.lower()).strip("-")
        target = CACHE / f"{slug}-{w}.woff"
        if not target.exists():
            target.write_bytes(fetch(url.group(1)))
        items.append((fam, w, target))
    return items


def build() -> int:
    chars = collect_chars()

    # 字符集与字重都没变就不必重新下载与子集化（csv_to_records 每次都会调用这里）
    signature = WEIGHT_STAMP + "\n" + chars
    if CHARSET_STAMP.exists() and OUT_CSS.exists():
        try:
            if CHARSET_STAMP.read_text(encoding="utf-8") == signature:
                print(f"字体子集无变化（{len(chars)} 字符 / 字重 {WEIGHT_STAMP}），跳过")
                return 0
        except OSError:
            pass

    if shutil.which("pyftsubset") is None:
        try:
            import fontTools  # noqa: F401
        except ImportError:
            print("缺少 fonttools：pip install fonttools brotli", file=sys.stderr)
            return 1

    CACHE.mkdir(parents=True, exist_ok=True)
    text_file = CACHE / "chars.txt"
    text_file.write_text(chars, encoding="utf-8")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sources = download_sources()
    if not sources:
        print("未能从 Google Fonts 取到字体文件（网络不可用？）", file=sys.stderr)
        return 1

    faces: list[str] = []
    total = 0
    for family, weight, src in sources:
        slug = re.sub(r"[^a-z0-9]+", "-", family.lower()).strip("-")
        out = OUT_DIR / f"{slug}-{weight}.woff2"
        cmd = [
            sys.executable, "-m", "fontTools.subset", str(src),
            f"--text-file={text_file}",
            f"--output-file={out}",
            "--flavor=woff2",
            "--layout-features=*",
            "--name-IDs=*",
            "--drop-tables+=DSIG",
            "--desubroutinize",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"子集化失败 {family} {weight}: {result.stderr.strip()[:400]}", file=sys.stderr)
            return 1
        size = out.stat().st_size
        total += size
        print(f"  {out.name}: {size / 1024:.1f} KB")
        faces.append(
            "@font-face {\n"
            f'  font-family: "{family}";\n'
            f"  font-style: normal;\n"
            f"  font-weight: {weight};\n"
            "  font-display: swap;\n"
            f'  src: url("fonts/{out.name}") format("woff2");\n'
            "}\n"
        )

    OUT_CSS.write_text(
        "/* 由 tools/build_fonts.py 生成，请勿手工编辑。\n"
        f"   子集字符数：{len(chars)}\n"
        "   新增记录后重跑 csv_to_records.py 会自动重建。 */\n\n"
        + "\n".join(faces),
        encoding="utf-8",
    )

    CHARSET_STAMP.write_text(signature, encoding="utf-8")

    print(f"字符数 {len(chars)}，字体合计 {total / 1024:.1f} KB")
    print(f"已写入 {OUT_CSS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
