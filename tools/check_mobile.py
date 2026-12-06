"""真机视口回归：直接打线上地址，用真实手机的 UA / DPR / 触屏参数。"""

from __future__ import annotations

import json
import pathlib

from playwright.sync_api import sync_playwright

URL = "https://ligege511.github.io/qingzhi-pel/"
OUT = pathlib.Path(__file__).resolve().parent / "_shots"
OUT.mkdir(exist_ok=True)

DEVICES = [
    ("iPhone-SE", 375, 667, 2, "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1"),
    ("iPhone-12", 390, 844, 3, "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"),
    ("iPhone-14-Pro-Max", 430, 932, 3, "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"),
    ("Pixel-7", 412, 915, 2.625, "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"),
    ("WeChat", 390, 844, 3, "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.42(0x18002a2f) NetType/WIFI Language/zh_CN"),
]

PROBE = """
() => {
  const cs = el => el ? getComputedStyle(el) : null;
  const body = cs(document.body);
  const h1 = cs(document.querySelector('h1'));
  const entry = document.querySelector('.entry');
  const title = entry ? entry.querySelector('.entry-title') : null;
  const chips = document.querySelector('.chips');
  const ev = document.querySelector('.event');
  return {
    docWidth: document.documentElement.scrollWidth,
    winWidth: window.innerWidth,
    bodyBg: body.backgroundColor,
    bodyWeight: body.fontWeight,
    bodyFont: body.fontFamily.split(',')[0],
    h1Size: h1 && h1.fontSize,
    h1Weight: h1 && h1.fontWeight,
    entryCount: document.querySelectorAll('.entry').length,
    firstTitleY: title ? Math.round(title.getBoundingClientRect().top + scrollY) : null,
    chipsScrollable: chips ? chips.scrollWidth > chips.clientWidth + 1 : null,
    chipsWrap: chips ? cs(chips).flexWrap : null,
    eventRadius: ev ? cs(ev).borderRadius : null,
    eventBg: ev ? cs(ev).backgroundColor : null,
    entryCols: entry ? cs(entry).gridTemplateColumns : null,
    headerHeight: cs(document.querySelector('.site-header')).height,
    fontsLoaded: [...document.fonts].filter(f => f.status === 'loaded').map(f => f.weight),
    tapTargets: [...document.querySelectorAll('.chip, .link-out')].map(e => {
      // bbox 不含 ::before，必须探测真实热区
      e.scrollIntoView({ block: 'center', behavior: 'instant' });
      const r = e.getBoundingClientRect();
      const cx = r.left + r.width / 2;
      const hit = y => {
        const h = document.elementFromPoint(cx, y);
        return h && (h === e || e.contains(h));
      };
      let top = r.top, bottom = r.bottom;
      for (let y = Math.floor(r.top) - 1; y > r.top - 40; y--) { if (!hit(y)) break; top = y; }
      for (let y = Math.ceil(r.bottom) + 1; y < r.bottom + 40; y++) { if (!hit(y)) break; bottom = y; }
      return { text: (e.textContent || '').trim().slice(0, 10), hotH: Math.round(bottom - top) };
    }).filter(t => t.hotH < 44),
  };
}
"""


def main() -> int:
    rows = []
    errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for name, w, h, dpr, ua in DEVICES:
            ctx = browser.new_context(
                viewport={"width": w, "height": h},
                device_scale_factor=dpr,
                user_agent=ua,
                is_mobile=True,
                has_touch=True,
            )
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"{name}: {e}"))
            page.goto(URL, wait_until="networkidle", timeout=60000)
            page.wait_for_selector(".entry", timeout=20000)
            page.evaluate("document.fonts.ready")
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(600)

            d = page.evaluate(PROBE)
            d["device"] = name
            d["viewport"] = f"{w}x{h}@{dpr}"
            d["overflowX"] = d["docWidth"] > d["winWidth"] + 1
            d["inFirstScreen"] = d["firstTitleY"] is not None and d["firstTitleY"] < h
            rows.append(d)
            page.screenshot(path=str(OUT / f"real-{name}.png"), full_page=False)
            ctx.close()
        browser.close()

    keys = ["device", "viewport", "docWidth", "overflowX", "inFirstScreen",
            "firstTitleY", "h1Size", "h1Weight", "bodyWeight", "bodyFont",
            "chipsWrap", "chipsScrollable", "entryCols", "headerHeight"]
    print("\n=== 真机视口 ===")
    for d in rows:
        print(f"\n{d['device']}  ({d['viewport']})")
        for k in keys[2:]:
            print(f"  {k:<18} {d[k]}")

    print("\n=== 触控热区（要求 >= 44px，探测 ::before）===")
    for d in rows:
        if d["tapTargets"]:
            print(f"  {d['device']}: {d['tapTargets'][:6]}")
    if not any(d["tapTargets"] for d in rows):
        print("  全部 chip / link-out 热区 >= 44px")

    print("\n=== 字体 ===")
    for d in rows:
        print(f"  {d['device']}: 已加载字重 {sorted(set(d['fontsLoaded']))}")

    bad = [d["device"] for d in rows if d["overflowX"]]
    shallow = [d["device"] for d in rows if not d["inFirstScreen"]]
    print("\n=== 结论 ===")
    print("  横向溢出：" + ("、".join(bad) if bad else "无"))
    print("  首屏可见首条：" + ("、".join(shallow) + " 不可见" if shallow else "全部可见"))
    print("  JS 报错：" + ("、".join(errors) if errors else "无"))
    return 1 if bad or shallow or errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
