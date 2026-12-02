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
INK = (17, 17, 17)
GRAY = (102, 102, 102)
HAIRLINE = (229, 229, 229)
ACCENT = (51, 78, 104)
WHITE = (255, 255, 255)
PAD = 96

# 纵向节奏（8pt 体系）：姓名 → 战队/位置 → 简介 → 发丝线 → 域名
NAME_Y = 196
META_Y = 398
BIO_Y = 456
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

    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        noto700 = load_font("noto-sans-sc-700.woff2", 124, tmp)
        noto400 = load_font("noto-sans-sc-400.woff2", 36, tmp)
        noto400s = load_font("noto-sans-sc-400.woff2", 30, tmp)
        noto700s = load_font("noto-sans-sc-700.woff2", 30, tmp)
        inter700 = load_font("inter-700.woff2", 34, tmp)
        inter400 = load_font("inter-400.woff2", 28, tmp)

        # 顶部：强调色短线 + kicker
        draw.rectangle([PAD, PAD, PAD + 48, PAD + 4], fill=ACCENT)
        tracked(draw, (PAD, PAD + 26), "PEL 选手档案", noto700s, GRAY, 2)

        # 姓名
        draw.text((PAD - 6, NAME_Y), name, font=noto700, fill=INK)

        # 战队 · 位置
        meta = " · ".join(p for p in (team, role) if p)
        if meta:
            draw.text((PAD, META_Y), meta, font=noto400, fill=INK)

        # 简介
        if bio:
            draw.text((PAD, BIO_Y), bio, font=noto400s, fill=GRAY)

        # 底部发丝线 + 域名
        draw.rectangle([PAD, RULE_Y, W - PAD, RULE_Y + 1], fill=HAIRLINE)
        draw.text(
            (PAD, FOOT_Y),
            "ligege511.github.io/qingzhi-pel",
            font=inter400,
            fill=GRAY,
        )

        # 右下角：三类内容来源
        tags = "赛事   直播   社媒"
        tw = draw.textlength(tags, font=noto400s)
        draw.text((W - PAD - tw, FOOT_Y + 2), tags, font=noto400s, fill=GRAY)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    size = OUT.stat().st_size
    print(f"已生成 {OUT.relative_to(ROOT)}  {size:,} B  ({size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
