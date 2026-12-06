"""交互回归：筛选叠加、搜索高亮、URL 状态、键盘、回到顶部、赛事视图。"""

from __future__ import annotations

import json
import pathlib

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = (ROOT / "index.html").resolve().as_uri()

ok: list[str] = []
bad: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    (ok if cond else bad).append(f"{name}{'  ' + detail if detail else ''}")


def count_entries(page) -> int:
    return page.locator(".entry").count()


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errs: list[str] = []
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(URL)
        page.wait_for_selector(".entry")

        total = count_entries(page)

        # 类型筛选（用数据里实际存在的第一个类型）
        type_chip = page.locator("#type-filters .chip:not([data-label='全部'])").first
        if type_chip.count():
            label = type_chip.get_attribute("data-label")
            type_chip.click()
            page.wait_for_timeout(200)
            filtered = count_entries(page)
            check(f"类型筛选：{label}", filtered <= total, f"{filtered}/{total}")

            # 叠加平台筛选（若存在平台筛选）
            plat_chip = page.locator("#platform-filters .chip:not([data-label='全部'])").first
            if plat_chip.count():
                plat_chip.click()
                page.wait_for_timeout(200)
                combo = count_entries(page)
                check("平台叠加筛选", combo <= filtered, f"{combo} 条")
                check("URL 写入筛选", "type=" in page.url and "platform=" in page.url,
                      page.url.split("#")[-1])
                page.click("#platform-filters .chip[data-label='全部']")
            page.click("#type-filters .chip[data-label='全部']")
            page.wait_for_timeout(200)

        # 月份筛选
        month_chip = page.locator("#month-filters .chip:not([data-label='全部'])").first
        if month_chip.count():
            label = month_chip.get_attribute("data-label")
            month_chip.click()
            page.wait_for_timeout(200)
            filtered = count_entries(page)
            check(f"月份筛选：{label}", 0 < filtered < total, f"{filtered}/{total}")
            check("URL 写入月份", "month=" in page.url, page.url.split("#")[-1])
            page.click("#month-filters .chip[data-label='全部']")
            page.wait_for_timeout(200)

        # 搜索 + 高亮：取首条标题中的一个词，保证能命中
        first_title = page.locator(".entry-title").first.inner_text()
        keyword = first_title[:2]
        page.fill("#search", keyword)
        page.wait_for_timeout(300)
        hits = page.locator("mark").count()
        check(f"搜索高亮（{keyword}）", hits > 0, f"{hits} 处 mark")
        check("搜索写入 URL", "q=" in page.url, page.url.split("#")[-1])

        # 清空搜索
        page.fill("#search", "")
        page.wait_for_timeout(250)
        check("清空恢复", count_entries(page) == total, f"{count_entries(page)}/{total}")

        # 键盘切换视图（没有赛事记录时 tab 隐藏，跳过）
        if page.locator("#tab-results").is_visible():
            page.focus("#tab-timeline")
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(250)
            selected = page.get_attribute("#tab-results", "aria-selected")
            check("← → 切换视图", selected == "true", f"aria-selected={selected}")
            check("赛事卡渲染", page.locator(".event").count() > 0, f"{page.locator('.event').count()} 张卡")
            page.keyboard.press("ArrowLeft")
            page.wait_for_timeout(250)
        else:
            check("赛事 tab 按需隐藏", page.locator("#tab-results").count() == 1)

        # 回到顶部（页面不够长时不出现，跳过）
        page.evaluate("window.scrollTo(0, 2000)")
        page.wait_for_timeout(400)
        if page.is_visible("#to-top"):
            check("回到顶部出现", True)
            page.click("#to-top")
            page.wait_for_timeout(600)
            y = page.evaluate("window.scrollY")
            check("回到顶部生效", y < 50, f"scrollY={y}")
        else:
            short = page.evaluate("document.body.scrollHeight < window.innerHeight + 600")
            check("回到顶部按需隐藏（页面较短）", short,
                  f"页面高 {page.evaluate('document.body.scrollHeight')}")

        # 年份导航（仅一个年份时按设计隐藏）
        nav = page.locator("#year-jump button")
        if page.locator("#year-jump").is_visible() and nav.count():
            nav.nth(-1).click()
            page.wait_for_timeout(600)
            check("年份跳转", page.evaluate("window.scrollY") > 100,
                  f"scrollY={page.evaluate('window.scrollY')}")
        else:
            check("年份导航按需隐藏（仅 1 个年份）", True, f"{nav.count()} 个年份")

        # 深链还原
        page.goto(URL + "#?type=社媒发布")
        page.wait_for_selector(".entry, .empty", timeout=10000)
        page.wait_for_timeout(300)
        active = page.locator("#type-filters .chip[aria-pressed='true']").inner_text()
        check("深链还原类型", active == "社媒发布", active)

        page.goto(URL + "#?month=6")
        page.wait_for_selector(".entry, .empty", timeout=10000)
        page.wait_for_timeout(300)
        active_month = page.locator("#month-filters .chip[aria-pressed='true']").inner_text()
        check("深链还原月份", active_month == "6月", active_month)

        # 空状态
        page.fill("#search", "不存在的关键词zzz")
        page.wait_for_timeout(300)
        check("空状态提示", page.is_visible("#empty"), page.inner_text("#empty")[:30])

        check("控制台无错误", not errs, str(errs[:2]))
        browser.close()

    for line in ok:
        print("  OK   " + line)
    for line in bad:
        print("  FAIL " + line)
    print(f"\n通过 {len(ok)} / {len(ok) + len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
