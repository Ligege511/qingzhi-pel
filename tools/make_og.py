"""生成社交分享图 assets/og.png（1200×630）。

用站点自托管的 woff2 子集转成 TTF 渲染，保证与页面视觉一致。
选手名或简介改动后重新运行本脚本即可。
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"
OUT = ROOT / "assets" / "og.png"

W, H = 1200, 630
INK = (61, 61, 61)          # --color-charcoal
WOOD = (125, 104, 81)       # --color-wood-ink（AA 安全版木色）
MOSS = (90, 122, 107)       # --color-moss
HAIRLINE = (220, 213, 205)  # rgba(212,205,197,.8) 叠在暖白上的实色近似
BG = (245, 240, 235)        # --color-warm-white
PAD = 96

# 纵向节奏（8pt 体系）
NAME_Y = 196
META_Y = 400
BIO_Y = 458
RULE_Y = 512
FOOT_Y = 528


def woff2_to_ttf(src: Path, dst: Path) -> Path:
    font = TTFont(src)
    font.flavor = None
    font.save(dst)
    return dst


def load_font(name: str, size: int, tmp: Path) -> ImageFont.FreeTypeFont:
    ttf = tmp / (Path(name).stem + ".ttf")
    if not ttf.exists():
        woff2_to_ttf(FONT_DIR / name, ttf)
    return ImageFont.truetype(str(ttf), size)


def tracked(draw: ImageDraw.ImageDraw, xy, text, font, fill, tracking: float):
    """逐字绘制以模拟 letter-spacing（PIL 不直接支持）。"""
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + tracking
    return x


def main() -> int:
    player = json.loads((ROOT / "data" / "player.json").read_text(encoding="utf-8"))
    name = player.get("name") or "选手"
    team = player.get("team") or ""
    role = player.get("role") or ""
    bio = player.get("bio") or ""

    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        noto300 = load_font("noto-sans-sc-300.woff2", 124, tmp)
        noto300b = load_font("noto-sans-sc-300.woff2", 30, tmp)
        noto400 = load_font("noto-sans-sc-400.woff2", 34, tmp)
        noto400s = load_font("noto-sans-sc-400.woff2", 28, tmp)
        inter300 = load_font("inter-300.woff2", 26, tmp)

        # 顶部：苔绿短线 + 标签
        draw.rectangle([PAD, PAD, PAD + 40, PAD + 2], fill=MOSS)
        tracked(draw, (PAD, PAD + 24), "PEL 选手档案", noto300b, WOOD, 3)

        # 姓名（display 34px 风格 → 大字仍用 300 字重）
        draw.text((PAD - 4, NAME_Y), name, font=noto300, fill=INK)

        # 战队 · 位置
        meta = " · ".join(p for p in (team, role) if p)
        if meta:
            draw.text((PAD, META_Y), meta, font=noto400, fill=INK)

        # 简介
        if bio:
            draw.text((PAD, BIO_Y), bio, font=noto400s, fill=WOOD)

        # 底部发丝线 + 域名
        draw.rectangle([PAD, RULE_Y, W - PAD, RULE_Y + 1], fill=HAIRLINE)
        draw.text(
            (PAD, FOOT_Y),
            "ligege511.github.io/qingzhi-pel",
            font=inter300,
            fill=WOOD,
        )

        # 右下角：三类内容来源
        tags = "赛事   直播   社媒"
        tw = draw.textlength(tags, font=noto400s)
        draw.text((W - PAD - tw, FOOT_Y + 2), tags, font=noto400s, fill=WOOD)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    size = OUT.stat().st_size
    print(f"已生成 {OUT.relative_to(ROOT)}  {size:,} B  ({size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
