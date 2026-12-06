"""生成社交分享图 assets/og.png（1200×630），黑金极简版。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"
OUT = ROOT / "assets" / "og.png"

W, H = 1200, 630
PAD = 88

BG = (10, 10, 10)
INK = (244, 241, 234)
BODY = (199, 194, 184)
MUTED = (147, 141, 130)
GOLD = (201, 169, 106)
GOLD_BRIGHT = (226, 199, 140)
LINE = (61, 54, 42)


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


def main() -> int:
    player = json.loads((ROOT / "data" / "player.json").read_text(encoding="utf-8"))
    name = player.get("name") or "选手"
    team = player.get("team") or ""
    role = player.get("role") or ""
    bio = player.get("bio") or ""

    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # 右侧靶环（金线，无渐变）
    for rx, ry, alpha in ((400, 112, 26), (286, 80, 20), (170, 46, 15)):
        draw.ellipse(
            [1010 - rx, 430 - ry, 1010 + rx, 430 + ry],
            outline=(*GOLD, alpha),
            width=1,
        )

    # 底边一条极淡金线
    draw.line([(0, 618), (W, 618)], fill=(201, 169, 106, 10), width=1)

    # 噪点
    noise = Image.effect_noise((W, H), 22).convert("L")
    noise_rgba = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    noise_rgba.putalpha(noise.point(lambda v: int(v * 0.05)))
    img = Image.alpha_composite(img.convert("RGBA"), noise_rgba).convert("RGB")
    draw = ImageDraw.Draw(img)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        name_font = load_font("noto-sans-sc-200.woff2", 208, tmp)
        label_font = load_font("noto-sans-sc-400.woff2", 20, tmp)
        meta_font = load_font("noto-sans-sc-300.woff2", 34, tmp)
        bio_font = load_font("noto-sans-sc-300.woff2", 26, tmp)
        foot_font = load_font("inter-400.woff2", 20, tmp)

        # 顶部标签
        draw.rectangle([PAD, PAD, PAD + 34, PAD + 2], fill=GOLD)
        draw.text((PAD, PAD + 20), "PEL 选手档案", font=label_font, fill=GOLD)

        # 姓名（纯金色，无渐变）
        draw.text((PAD - 6, 166), name, font=name_font, fill=GOLD_BRIGHT)

        # 战队 · 位置
        meta = " · ".join(p for p in (team, role) if p)
        if meta:
            draw.text((PAD, 420), meta, font=meta_font, fill=INK)

        # 简介
        if bio:
            draw.text((PAD, 474), bio, font=bio_font, fill=MUTED)

        # 底部分隔线与域名
        draw.line([(PAD, 548), (W - PAD, 548)], fill=LINE, width=1)
        draw.text((PAD, 568), "ligege511.github.io/qingzhi-pel", font=foot_font, fill=MUTED)

        tags = "赛事   直播   社媒"
        tw = draw.textlength(tags, font=label_font)
        draw.text((W - PAD - tw, 568), tags, font=label_font, fill=BODY)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    size = OUT.stat().st_size
    print(f"已生成 {OUT.relative_to(ROOT)}  {size:,} B  ({size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
