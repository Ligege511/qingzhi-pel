"""设计规范审计：字重、字号、圆角、过渡时长、颜色数量、阴影。"""

from __future__ import annotations

import json
import pathlib
import re

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").resolve().as_uri()
CSS = (ROOT / "assets" / "style.css").read_text(encoding="utf-8")

ALLOWED_WEIGHTS = {200, 300, 400}
ALLOWED_SIZES = {12, 14, 16, 20, 26, 28, 34, 40, 48}


def main() -> int:
    problems: list[str] = []

    # --- 静态检查 CSS ---
    weights = {int(w) for w in re.findall(r"font-weight:\s*(\d+)", CSS)}
    stray = weights - ALLOWED_WEIGHTS
    if stray:
        problems.append(f"CSS 出现非规范字重: {sorted(stray)}")

    sizes = {int(s) for s in re.findall(r"font-size:\s*(\d+)px", CSS)}
    stray_sizes = sizes - ALLOWED_SIZES
    if stray_sizes:
        problems.append(f"CSS 出现非阶梯字号: {sorted(stray_sizes)}")

    radii = {r for r in re.findall(r"border-radius:\s*([^;]+);", CSS)}
    print("border-radius 取值:", sorted(radii))
    if radii - {"var(--radius)", "1px"}:
        problems.append(f"出现非 2px 圆角: {radii - {'var(--radius)', '1px'}}")

    transitions = set(re.findall(r"transition:\s*([^;]+);", CSS))
    # 所有过渡都应走 var(--t)（=700ms）或 none
    bad_transitions = [
        t for t in transitions
        if "none" not in t and "var(--t)" not in t
    ]
    if bad_transitions:
        problems.append(f"未走统一时长的过渡: {bad_transitions}")
    t_value = re.search(r"--t:\s*([^;]+);", CSS).group(1).strip()
    print(f"过渡声明 {len(transitions)} 条，均引用 var(--t)={t_value}")

    shadows = set(re.findall(r"box-shadow:\s*([^;]+);", CSS))
    print("box-shadow 取值:", sorted(shadows) or "无")

    # --- 运行时检查 ---
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(URL)
        page.wait_for_selector(".entry")

        audit = page.evaluate(
            """() => {
          const seen = { weights: new Set(), sizes: new Set(), colors: new Set(),
                         radii: new Set(), bg: new Set(), shadows: new Set() };
          document.querySelectorAll('body *').forEach(el => {
            const s = getComputedStyle(el);
            if (!el.textContent.trim()) return;
            seen.weights.add(s.fontWeight);
            seen.sizes.add(s.fontSize);
            seen.colors.add(s.color);
            if (s.borderRadius !== '0px') seen.radii.add(s.borderRadius);
            if (s.boxShadow !== 'none') seen.shadows.add(s.boxShadow);
          });
          seen.bg.add(getComputedStyle(document.body).backgroundColor);
          const toArr = o => Object.fromEntries(
            Object.entries(o).map(([k, v]) => [k, [...v].sort()]));
          return toArr(seen);
        }"""
        )
        print(json.dumps(audit, ensure_ascii=False, indent=2))

        rt_weights = {int(w) for w in audit["weights"]}
        stray = rt_weights - ALLOWED_WEIGHTS
        if stray:
            problems.append(f"运行时出现非规范字重: {sorted(stray)}")

        rt_sizes = {int(s.replace("px", "")) for s in audit["sizes"]}
        stray = rt_sizes - ALLOWED_SIZES
        if stray:
            problems.append(f"运行时出现非阶梯字号: {sorted(stray)}")

        if audit["shadows"]:
            problems.append(f"出现阴影: {audit['shadows']}")

        # 前端色值只应来自设计色板
        palette = {
            "rgb(61, 61, 61)", "rgb(245, 240, 235)", "rgb(168, 146, 121)",
            "rgb(90, 122, 107)", "rgb(123, 160, 184)", "rgb(201, 168, 140)",
            "rgb(125, 104, 81)", "rgb(76, 104, 89)",
        }
        extra = {c for c in audit["colors"] if c not in palette}
        if extra:
            problems.append(f"出现色板外文字色: {sorted(extra)}")

        browser.close()

    print("\n--- 审计结论 ---")
    if problems:
        for item in problems:
            print("  ✗ " + item)
        return 1
    print("  ✓ 字重 / 字号 / 圆角 / 过渡 / 阴影 / 色板 均符合规范")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
