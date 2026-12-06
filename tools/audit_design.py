"""设计规范审计：暖炭黑金（Black Gold）令牌、字重、色相与响应式溢出。"""

from __future__ import annotations

import json
import pathlib
import re

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").resolve().as_uri()
CSS = (ROOT / "assets" / "style.css").read_text(encoding="utf-8")

ALLOWED_WEIGHTS = {200, 300, 400, 500}
REQUIRED_TOKENS = {
    "--bg": "#141312",
    "--panel": "#1b1916",
    "--gold": "#c9a96a",
    "--gold-bright": "#e2c78c",
}


def main() -> int:
    problems: list[str] = []

    weights = {int(w) for w in re.findall(r"font-weight:\s*(\d+)", CSS)}
    stray = weights - ALLOWED_WEIGHTS
    if stray:
        problems.append(f"CSS 出现非规范字重: {sorted(stray)}")

    for token, value in REQUIRED_TOKENS.items():
        if f"{token}: {value};" not in CSS:
            problems.append(f"缺少设计令牌 {token}: {value}")

    gradient_lines = [line for line in CSS.splitlines() if "gradient" in line]
    if gradient_lines:
        print(f"渐变使用: {len(gradient_lines)} 处（仅照片遮罩与页头渐隐）")

    print(f"字重: {sorted(weights)}")
    print(f"令牌: {', '.join(REQUIRED_TOKENS)}")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        for width, height in [(1440, 900), (768, 1024), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            page.emulate_media(reduced_motion="reduce")
            page.goto(URL, wait_until="networkidle")
            page.wait_for_selector(".entry")

            audit = page.evaluate(
                """() => {
                  const colors = new Set();
                  document.querySelectorAll('body *').forEach(el => {
                    if (!el.textContent.trim()) return;
                    colors.add(getComputedStyle(el).color);
                  });
                  return {
                    iw: window.innerWidth,
                    scrollW: document.documentElement.scrollWidth,
                    bg: getComputedStyle(document.body).backgroundColor,
                    h1: document.querySelector('h1')?.textContent,
                    entries: document.querySelectorAll('.entry').length,
                    dataCount: Array.isArray(window.PEL_DATA?.records) ? window.PEL_DATA.records.length : null,
                    colors: [...colors],
                  };
                }"""
            )

            label = f"{width}px"
            if audit["scrollW"] > audit["iw"] + 1:
                problems.append(
                    f"{label} 横向溢出: scrollWidth {audit['scrollW']} > viewport {audit['iw']}"
                )
            if audit["bg"] != "rgb(20, 19, 18)":
                problems.append(f"{label} 画布色异常: {audit['bg']}")
            if audit["h1"] != "青稚":
                problems.append(f"{label} h1 文本异常: {audit['h1']!r}")
            if audit["dataCount"] is None or audit["entries"] != audit["dataCount"]:
                problems.append(
                    f"{label} 时间线条目数异常: {audit['entries']} / {audit['dataCount']}"
                )

            reds = []
            for color in audit["colors"]:
                nums = [int(v) for v in re.findall(r"\d+", color)[:3]]
                # 只拦截真正的高饱和红/洋红；暖金色 (201,169,106) 不算
                if len(nums) == 3 and nums[0] > 180 and nums[1] < 130 and nums[2] < 130:
                    reds.append(color)
            if reds:
                problems.append(f"{label} 出现高饱和红/洋红色文字: {reds}")

            print(
                json.dumps(
                    {
                        "viewport": label,
                        "scrollWidth": audit["scrollW"],
                        "entries": audit["entries"],
                        "textColors": len(audit["colors"]),
                    },
                    ensure_ascii=False,
                )
            )
            page.close()

        browser.close()

    print("\n--- 审计结论 ---")
    if problems:
        for item in problems:
            print("  FAIL " + item)
        return 1
    print("  OK 令牌 / 字重 / 画布 / 色相 / 三档响应式 均通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
