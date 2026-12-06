"""本地视觉与结构回归：三档宽度检查溢出、首屏、字重、报错。"""

from __future__ import annotations

import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").resolve().as_uri()
OUT = pathlib.Path(__file__).resolve().parent / "_shots"
OUT.mkdir(exist_ok=True)

VIEWPORTS = [(375, 812), (768, 1024), (1440, 900)]

PROBE = """
() => {
  const px = (el, prop) => el ? getComputedStyle(el)[prop] : null;
  const first = document.querySelector('.entry');
  const firstTitle = first ? first.querySelector('.entry-title') : null;
  const h1 = document.querySelector('h1');
  const body = getComputedStyle(document.body);
  const entries = document.querySelectorAll('.entry');
  const events = document.querySelectorAll('.event');
  return {
    docWidth: document.documentElement.scrollWidth,
    winWidth: window.innerWidth,
    bodyBg: body.backgroundColor,
    bodyWeight: body.fontWeight,
    h1Size: px(h1, 'fontSize'),
    h1Weight: px(h1, 'fontWeight'),
    h1Color: px(h1, 'color'),
    entryCount: entries.length,
    eventCount: events.length,
    firstTitleY: firstTitle ? Math.round(firstTitle.getBoundingClientRect().top + window.scrollY) : null,
    firstTitleWeight: px(firstTitle, 'fontWeight'),
    entryBorder: first ? px(first, 'borderBottomColor') : null,
    eventRadius: events.length ? px(events[0], 'borderRadius') : null,
    eventBg: events.length ? px(events[0], 'backgroundColor') : null,
    searchBorder: px(document.querySelector('.search'), 'borderBottomColor'),
    factsDdColor: px(document.querySelector('.facts dd'), 'color'),
    factsDdWeight: px(document.querySelector('.facts dd'), 'fontWeight'),
    platformLineHidden: (() => {
      const l = document.querySelector('#platform-filters')?.closest('.filter-line');
      return l ? l.hidden || getComputedStyle(l).display === 'none' : null;
    })(),
    fonts: [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family + ' ' + f.weight),
  };
}
"""


def main() -> int:
    errors: list[str] = []
    results = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for w, h in VIEWPORTS:
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.goto(URL)
            page.wait_for_selector(".entry", timeout=15000)
            page.evaluate("document.fonts.ready")
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(300)

            data = page.evaluate(PROBE)
            data["overflowX"] = data["docWidth"] > data["winWidth"] + 1
            data["docHeight"] = page.evaluate("document.documentElement.scrollHeight")
            results[f"{w}x{h}"] = data
            page.screenshot(path=str(OUT / f"top-{w}.png"), full_page=False)

            # Chrome 的整页截图有高度上限；记录多时页面可达几十万像素，
            # 强拍会让渲染进程崩溃，因此只在安全高度内截图。
            if w == 1440 and data["docHeight"] * 2 <= 16000:
                page.screenshot(path=str(OUT / "full-1440.png"), full_page=True)

            # 赛事视图（无赛事记录时该 tab 会被隐藏，跳过）
            tab = page.locator("#tab-results")
            if tab.is_visible():
                tab.click()
                page.wait_for_timeout(400)
                data["resultsEventCount"] = page.locator(".event").count()
                data["resultsStageCount"] = page.locator(".stage").count()
                data["resultsIndexCount"] = page.locator(".event-index button").count()
                results_height = page.evaluate("document.documentElement.scrollHeight")
                if data["resultsEventCount"] and results_height * 2 <= 16000:
                    page.screenshot(path=str(OUT / f"results-{w}.png"), full_page=True)
            page.close()
        browser.close()

    print(json.dumps(results, ensure_ascii=False, indent=2))
    print("\n--- 控制台错误 ---")
    print("\n".join(errors) if errors else "无")

    bad = [k for k, v in results.items() if v["overflowX"]]
    print("\n--- 横向溢出 ---")
    print("、".join(bad) + " 溢出" if bad else "三档均无溢出")

    weights = set()
    for v in results.values():
        weights.update(v["fonts"])
    print("\n--- 已加载字体 ---")
    for f in sorted(weights):
        print("  " + f)

    return 1 if errors or bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
