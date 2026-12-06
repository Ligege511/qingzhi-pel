"""验证伪元素热区：getBoundingClientRect 不含 ::before，必须用 elementFromPoint 实测。

对每个可点元素，从 bbox 边界向外逐像素探测，直到命中别的元素为止，
得到「真实可点击高度」。要求 >= 44px（WCAG 2.5.5 AAA）。
"""

from __future__ import annotations

import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCAL = (ROOT / "index.html").resolve().as_uri()
LIVE = "https://ligege511.github.io/qingzhi-pel/"

TARGET = 44

PROBE = """
(sel) => {
  const out = [];
  document.querySelectorAll(sel).forEach(el => {
    // html 上设了 scroll-behavior:smooth，平滑滚动会让探测取到移动中的坐标
    el.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    const cx = r.left + r.width / 2;

    const hitSelf = y => {
      const h = document.elementFromPoint(cx, y);
      return h && (h === el || el.contains(h));
    };

    let top = r.top, bottom = r.bottom;
    for (let y = Math.floor(r.top) - 1; y > r.top - 40; y--) {
      if (!hitSelf(y)) break;
      top = y;
    }
    for (let y = Math.ceil(r.bottom) + 1; y < r.bottom + 40; y++) {
      if (!hitSelf(y)) break;
      bottom = y;
    }

    // 横向：从中心向左右探测
    const cy = r.top + r.height / 2;
    const hitSelfX = x => {
      const h = document.elementFromPoint(x, cy);
      return h && (h === el || el.contains(h));
    };
    let left = r.left, right = r.right;
    for (let x = Math.floor(r.left) - 1; x > r.left - 40; x--) {
      if (!hitSelfX(x)) break;
      left = x;
    }
    for (let x = Math.ceil(r.right) + 1; x < r.right + 40; x++) {
      if (!hitSelfX(x)) break;
      right = x;
    }

    out.push({
      text: (el.textContent || '').trim().slice(0, 10) || el.getAttribute('aria-label') || '?',
      boxW: Math.round(r.width),
      boxH: Math.round(r.height),
      hotW: Math.round(right - left),
      hotH: Math.round(bottom - top),
    });
  });
  return out;
}
"""

SELECTORS = [".chip", ".link-out"]


def audit(page, label: str, results: dict) -> None:
    print(f"\n=== {label} ===")
    for sel in SELECTORS:
        rows = page.evaluate(PROBE, sel)
        if not rows:
            print(f"  {sel}: 无元素")
            continue
        worst = min(r["hotH"] for r in rows)
        narrow = [r for r in rows if r["hotW"] < 24]
        print(f"  {sel}  共 {len(rows)} 个")
        for r in rows[:6]:
            flag = "OK " if r["hotH"] >= TARGET else "LOW"
            print(f"    {flag} 「{r['text']}」 视觉 {r['boxW']}×{r['boxH']}"
                  f"  热区 {r['hotW']}×{r['hotH']}")
        if len(rows) > 6:
            print(f"    … 其余 {len(rows) - 6} 个")
        print(f"    热区最小高度: {worst}px {'OK' if worst >= TARGET else 'FAIL 未达 44px'}")
        results.setdefault(label, {})[sel] = {
            "count": len(rows),
            "minHotH": worst,
            "minHotW": min(r["hotW"] for r in rows),
            "pass": worst >= TARGET,
        }
        if narrow:
            print(f"    警告：{len(narrow)} 个热区宽度 < 24px")


def main() -> int:
    results: dict = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        cases = [
            ("本地 375 (iPhone SE)", LOCAL, 375, 667, True),
            ("本地 390 (iPhone 12)", LOCAL, 390, 844, True),
            ("本地 1440 (桌面)", LOCAL, 1440, 900, False),
        ]
        for label, url, w, h, mobile in cases:
            page = browser.new_page(viewport={"width": w, "height": h},
                                    is_mobile=mobile, has_touch=mobile)
            page.goto(url, wait_until="networkidle", timeout=45000)
            page.wait_for_selector(".entry", timeout=20000)
            page.evaluate("document.fonts.ready")
            audit(page, label, results)
            page.close()
        browser.close()

    print("\n--- 汇总结论 ---")
    failed = [(k, s, v) for k, d in results.items() for s, v in d.items() if not v["pass"]]
    if failed:
        for k, s, v in failed:
            print(f"  FAIL {k} / {s}: 热区高度 {v['minHotH']}px < {TARGET}px")
        return 1
    print(f"  OK 全部热区高度 >= {TARGET}px")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
