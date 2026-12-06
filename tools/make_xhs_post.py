# -*- coding: utf-8 -*-
"""生成小红书发布用的两张竖图：封面 + 建设中状态图。

用站点的黑金设计令牌排版，复用 assets/hero-qingzhi.webp 与
assets/avatar-qingzhi.webp，避免 AI 生图的中文字写错问题。
输出到 _xhs/cover.png 与 _xhs/status.png（3:4，1242x1656）。
"""

import base64
import pathlib

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "_xhs"

W, H = 1242, 1656


def data_uri(path) -> str:
    path = pathlib.Path(path)
    raw = (ROOT / path).read_bytes()
    b64 = base64.b64encode(raw).decode()
    suffix = path.suffix.lower().lstrip(".")
    return f"data:image/{suffix};base64,{b64}"


HERO = data_uri("assets/hero-qingzhi.webp")
AVATAR = data_uri("assets/avatar-qingzhi.webp")


COVER_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html, body { width: {w}px; height: {h}px; overflow: hidden; }
  body {
    font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
    background: #0a0a0a;
    -webkit-font-smoothing: antialiased;
  }
  .cover {
    position: relative; width: {w}px; height: {h}px;
    background:
      linear-gradient(180deg,
        rgba(10,10,10,.78) 0%,
        rgba(10,10,10,.18) 20%,
        rgba(10,10,10,.06) 48%,
        rgba(10,10,10,.72) 78%,
        rgba(10,10,10,.94) 100%),
      url("{hero}") center 30% / cover no-repeat;
    background-color: #0a0a0a;
  }
  .top {
    position: absolute; top: 88px; left: 96px; right: 96px;
  }
  .kicker {
    color: #e2c78c; font-size: 30px; font-weight: 300;
    letter-spacing: 10px; text-transform: uppercase;
  }
  .subkicker {
    margin-top: 18px; color: #938d82; font-size: 26px; font-weight: 300;
    letter-spacing: 3px;
  }
  .bottom {
    position: absolute; left: 96px; right: 96px; bottom: 104px;
  }
  .rule {
    width: 104px; height: 2px; background: #c9a96a; margin-bottom: 40px;
  }
  h1 {
    color: #f4f1ea; font-size: 124px; font-weight: 300;
    letter-spacing: 8px; line-height: 1.12;
  }
  .status {
    margin-top: 30px; color: #e2c78c; font-size: 42px; font-weight: 300;
    letter-spacing: 10px;
  }
  .tagline {
    margin-top: 26px; color: #c7c2b8; font-size: 30px; font-weight: 300;
    letter-spacing: 4px;
  }
  .meta {
    margin-top: 24px; color: #938d82; font-size: 26px; font-weight: 300;
    letter-spacing: 3px;
  }
</style></head><body>
  <div class="cover">
    <div class="top">
      <div class="kicker">TIANBA · QINGZHI</div>
      <div class="subkicker">天霸电子竞技俱乐部 · 自由位</div>
    </div>
    <div class="bottom">
      <div class="rule"></div>
      <h1>青稚物料库</h1>
      <div class="status">建设中 · 赛事补充中</div>
      <div class="tagline">天道酬勤，青云稚上</div>
      <div class="meta">652 条物料 · 时间线 / 赛事 / 直播 / 社媒 / 采访</div>
    </div>
  </div>
</body></html>"""


STATUS_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  html, body { width: {w}px; height: {h}px; overflow: hidden; }
  body {
    font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
    background: #0a0a0a;
    -webkit-font-smoothing: antialiased;
  }
  .card {
    position: relative; width: {w}px; height: {h}px;
    background:
      radial-gradient(1200px 900px at 50% 34%, rgba(201,169,106,.10) 0%, rgba(201,169,106,0) 70%),
      #0a0a0a;
  }
  .frame {
    position: absolute; inset: 72px;
    border: 1px solid rgba(201,169,106,.30);
    pointer-events: none;
  }
  .inner {
    position: absolute; inset: 0;
    display: flex; flex-direction: column;
    align-items: center; justify-content: center;
    text-align: center; padding: 0 120px;
  }
  .avatar {
    width: 224px; height: 224px; border-radius: 50%;
    border: 2px solid rgba(201,169,106,.55);
    box-shadow: 0 0 0 14px rgba(201,169,106,.08);
    background: #111112 center / cover no-repeat url("{avatar}");
    margin-bottom: 68px;
  }
  .label {
    color: #c9a96a; font-size: 30px; font-weight: 300; letter-spacing: 12px;
  }
  h1 {
    margin-top: 34px; color: #f4f1ea; font-size: 160px; font-weight: 200;
    letter-spacing: 18px;
  }
  .status {
    margin-top: 30px; color: #e2c78c; font-size: 44px; font-weight: 300;
    letter-spacing: 8px;
  }
  .rule {
    width: 120px; height: 2px; background: #c9a96a; margin: 52px 0 0 0;
  }
  .note {
    margin-top: 42px; color: #938d82; font-size: 28px; font-weight: 300;
    letter-spacing: 4px; line-height: 1.7;
  }
</style></head><body>
  <div class="card">
    <div class="frame"></div>
    <div class="inner">
      <div class="avatar"></div>
      <div class="label">青稚物料库</div>
      <h1>建设中</h1>
      <div class="status">赛事补充中 · 敬请期待</div>
      <div class="rule"></div>
      <div class="note">更多赛事记录正在陆续归档<br>欢迎一起查漏补缺</div>
    </div>
  </div>
</body></html>"""


def render(name: str, html: str) -> pathlib.Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html = (
        html.replace("{w}", str(W))
        .replace("{h}", str(H))
        .replace("{hero}", HERO)
        .replace("{avatar}", AVATAR)
    )
    out = OUT_DIR / f"{name}.png"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.set_content(html, wait_until="load")
        page.screenshot(path=str(out))
        browser.close()
    return out


if __name__ == "__main__":
    for name, html in (("cover", COVER_HTML), ("status", STATUS_HTML)):
        out = render(name, html)
        print(f"OK  {out}  ({W}x{H})")
