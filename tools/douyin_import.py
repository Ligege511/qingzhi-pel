#!/usr/bin/env python3
"""按抖音账号批量抓取作品，转成 data/records.csv 的行追加进去。

用法：
    python tools/douyin_import.py --login --dry-run
    python tools/douyin_import.py --login
    python tools/douyin_import.py --since 2024-01-01 --dry-run

数据流：
    抖音网页（真实 Chrome，登录态持久化到 .douyin_profile/）
    -> .douyin_cache/<sec_uid>.jsonl
    -> data/records.csv -> records.js

首次运行会打开一个 Chrome 窗口，请用抖音 App 扫码登录；登录态会保存在
.douyin_profile/（已 gitignore），以后不用重复登录。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "records.csv"
CACHE_DIR = ROOT / ".douyin_cache"
PROFILE_DIR = ROOT / ".douyin_profile"

COLUMNS = ["id", "date", "type", "platform", "event", "title", "url", "links"]
TZ = timezone(timedelta(hours=8))
DEFAULT_UNIQUE_ID = "45421678255"
USER_INFO_API = "https://www.iesdouyin.com/web/api/v2/user/info/?unique_id={}"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
POST_API_MARK = "/aweme/v1/web/aweme/post/"
STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});
window.chrome = window.chrome || {runtime: {}};
"""

if not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def warn(msg: str) -> None:
    print(f"  ! {msg}")


def fetch_user_info(unique_id: str) -> dict:
    url = USER_INFO_API.format(unique_id)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    info = payload.get("user_info") or {}
    if not info.get("sec_uid"):
        raise SystemExit(f"没能从抖音公开接口拿到账号信息：{unique_id}")
    return info


def is_logged_in(ctx) -> bool:
    try:
        cookies = ctx.cookies("https://www.douyin.com")
    except Exception:
        return False
    return any(c.get("name") in ("sessionid", "sessionid_ss") and c.get("value") for c in cookies)


def open_login_dialog(page) -> None:
    """尽量点开登录弹窗，失败就交给用户手动点。"""
    selectors = [
        "text=登录",
        "button:has-text('登录')",
        "[data-e2e='login-button']",
    ]
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() and locator.is_visible():
                locator.click(timeout=3000)
                return
        except Exception:
            continue


def await_login(page, ctx, timeout: int) -> None:
    print("\n" + "=" * 64)
    print("请在弹出的 Chrome 窗口里用抖音 App 扫码登录。")
    print("登录成功后脚本会自动继续，窗口不要关。")
    print("=" * 64)
    open_login_dialog(page)
    deadline = time.time() + timeout
    last_note = 0.0
    while time.time() < deadline:
        if is_logged_in(ctx):
            print("已检测到抖音登录态，继续。")
            return
        if time.time() - last_note > 20:
            print(f"  等待扫码登录…（剩余 {int(deadline - time.time())} 秒）")
            last_note = time.time()
        time.sleep(2)
    raise SystemExit("等待抖音登录超时。可以重跑，并加 --login 600 给更多时间。")


def collect_posts(
    sec_uid: str,
    login_wait: int,
    since_ts: int,
    max_scrolls: int,
    headless: bool,
) -> list[dict]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("需要 Playwright：pip install playwright") from exc

    PROFILE_DIR.mkdir(exist_ok=True)
    collected: dict[str, dict] = {}
    state = {"has_more": True, "last_new": time.time(), "count": 0}

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            channel="chrome",
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
            user_agent=UA,
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        ctx.add_init_script(STEALTH_JS)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        def on_response(resp):
            if POST_API_MARK not in resp.url:
                return
            try:
                data = resp.json()
            except Exception:
                if resp.status >= 400:
                    warn(f"作品接口返回 HTTP {resp.status}（可能需要登录或验证）")
                return
            items = data.get("aweme_list") or []
            for item in items:
                aweme_id = str(item.get("aweme_id") or "")
                if aweme_id:
                    collected[aweme_id] = item
            state["has_more"] = bool(data.get("has_more", False))
            if items:
                state["last_new"] = time.time()
                print(f"  捕获 {len(items)} 条，累计 {len(collected)} 条")

        page.on("response", on_response)
        page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)

        if not is_logged_in(ctx):
            if login_wait <= 0:
                raise SystemExit(
                    "抖音未登录。请在浏览器里扫码后重跑，或加上 --login 300。"
                )
            await_login(page, ctx, login_wait)

        page.goto(
            f"https://www.douyin.com/user/{sec_uid}",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(5000)

        stale = 0
        for i in range(1, max_scrolls + 1):
            before = len(collected)
            # 作品列表在内部滚动容器里，只滚 window 不会触发翻页。
            page.evaluate(
                """() => {
                    const els = Array.from(document.querySelectorAll('*'))
                        .filter(e => e.scrollHeight > e.clientHeight + 100);
                    els.sort((a, b) => b.scrollHeight - a.scrollHeight);
                    for (const el of els.slice(0, 3)) {
                        el.scrollTop = el.scrollHeight;
                    }
                    window.scrollTo(0, document.body.scrollHeight);
                }"""
            )
            page.wait_for_timeout(2500)

            try:
                body_text = page.inner_text("body")
            except Exception:
                body_text = ""
            if any(s in body_text for s in ("完成验证", "拖动滑块", "安全验证")):
                print("  页面出现验证码/滑块，请在浏览器里手动完成，脚本会等 120 秒…")
                for _ in range(60):
                    page.wait_for_timeout(2000)
                    try:
                        if "完成验证" not in page.inner_text("body"):
                            break
                    except Exception:
                        break

            if len(collected) == before:
                stale += 1
            else:
                stale = 0

            if collected:
                oldest = min(int(x.get("create_time") or 0) for x in collected.values())
                if oldest and oldest < since_ts:
                    print("  已翻到目标起始日期之前，停止滚动。")
                    break
            if stale >= 3 and not state["has_more"]:
                print("  没有更多作品了，停止滚动。")
                break
            if stale >= 8:
                warn("连续多次没有新数据，停止滚动（可能被限流，可稍后重跑继续增量）。")
                break

        ctx.close()

    return list(collected.values())


def load_cache(sec_uid: str) -> dict[str, dict]:
    path = CACHE_DIR / f"{sec_uid}.jsonl"
    cache: dict[str, dict] = {}
    if not path.exists():
        return cache
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("aweme_id"):
            cache[str(item["aweme_id"])] = item
    return cache


def save_cache(sec_uid: str, cache: dict[str, dict]) -> Path:
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{sec_uid}.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for item in cache.values():
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return path


def parse_dt(value) -> datetime | None:
    try:
        ts = int(value)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    return datetime.fromtimestamp(ts, TZ)


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", (text or "").replace("\u200b", "")).strip()
    return text


def build_row(item: dict) -> dict | None:
    dt = parse_dt(item.get("create_time"))
    if not dt:
        return None
    aweme_id = str(item.get("aweme_id") or "")
    if not aweme_id:
        return None
    images = item.get("images")
    is_image = bool(images) or int(item.get("aweme_type") or 0) in (2, 68)
    desc = clean_text(item.get("desc") or "")
    if len(desc) > 60:
        desc = desc[:60].rstrip() + "…"
    kind = "图文" if is_image else "视频"
    title = desc or f"[{kind}] {dt.strftime('%Y-%m-%d')}"
    prefix = "note" if is_image else "video"
    return {
        "id": f"dy-{aweme_id}",
        "date": dt.strftime("%Y-%m-%d"),
        "type": "社媒发布",
        "platform": "抖音",
        "event": "",
        "title": title,
        "url": f"https://www.douyin.com/{prefix}/{aweme_id}",
        "links": "",
        "_dt": dt,
    }


def read_csv(path: Path) -> tuple[list[dict], list[str]]:
    if not path.exists():
        return [], list(COLUMNS)
    for encoding in ("utf-8-sig", "gbk"):
        try:
            with path.open("r", encoding=encoding, newline="") as fh:
                reader = csv.DictReader(fh)
                return list(reader), list(reader.fieldnames or COLUMNS)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"无法识别 {path.name} 的编码，请另存为「CSV UTF-8」")


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, restval="")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取抖音账号作品并追加到 records.csv")
    parser.add_argument("--unique-id", default=DEFAULT_UNIQUE_ID, help="抖音号，默认青稚的 45421678255")
    parser.add_argument("--sec-uid", help="直接指定 sec_uid（一般不用）")
    parser.add_argument("--since", default="2024-01-01", help="只导入该日期及之后，默认 2024-01-01")
    parser.add_argument("--until", help="只导入该日期及之前")
    parser.add_argument("--limit", type=int, default=0, help="最多新增多少条（0 表示不限）")
    parser.add_argument("--max-scrolls", type=int, default=120, help="最多滚动多少次")
    parser.add_argument("--login", nargs="?", type=int, const=300, default=0, help="等待扫码登录的秒数")
    parser.add_argument("--headless", action="store_true", help="不显示浏览器窗口（不建议首次使用）")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写入 CSV")
    parser.add_argument("--cache-only", action="store_true", help="不重新抓取，直接用已保存的缓存")
    parser.add_argument("--fixture", help="用本地 JSON 代替浏览器抓取（调试用）")
    parser.add_argument("--csv", default=str(CSV_PATH), help="目标 CSV，默认 data/records.csv")
    args = parser.parse_args()

    sec_uid = args.sec_uid
    if not args.fixture and not sec_uid:
        info = fetch_user_info(str(args.unique_id).strip())
        sec_uid = info["sec_uid"]
        print(f"账号：{info.get('nickname')}（抖音号 {info.get('unique_id')}，作品 {info.get('aweme_count')}）")
        print(f"sec_uid：{sec_uid}")

    since = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=TZ)
    until = datetime.strptime(args.until, "%Y-%m-%d").replace(tzinfo=TZ) if args.until else None

    if args.fixture:
        items = json.loads(Path(args.fixture).read_text(encoding="utf-8-sig"))
        if isinstance(items, dict):
            items = items.get("aweme_list") or []
        cache = {str(x["aweme_id"]): x for x in items if x.get("aweme_id")}
    elif args.cache_only:
        cache = load_cache(sec_uid)
        if not cache:
            raise SystemExit("抖音缓存为空，先去掉 --cache-only 抓取一次。")
        print(f"直接使用缓存：{len(cache)} 条")
    else:
        items = collect_posts(
            sec_uid,
            args.login,
            int(since.timestamp()),
            args.max_scrolls,
            args.headless,
        )
        cache = load_cache(sec_uid)
        for item in items:
            if item.get("aweme_id"):
                cache[str(item["aweme_id"])] = item
        path = save_cache(sec_uid, cache)
        print(f"缓存已更新：{path.relative_to(ROOT)}（{len(cache)} 条）")

    rows = []
    for item in cache.values():
        row = build_row(item)
        if not row:
            continue
        if row["_dt"] < since:
            continue
        if until and row["_dt"] > until + timedelta(days=1):
            continue
        rows.append(row)
    rows.sort(key=lambda r: r["_dt"])

    csv_path = Path(args.csv)
    existing, fieldnames = read_csv(csv_path)
    seen = {str(r.get("id", "")).strip() for r in existing} | {
        str(r.get("url", "")).strip() for r in existing
    }
    new_rows = []
    for row in rows:
        if row["id"] in seen or row["url"] in seen:
            continue
        seen.add(row["id"])
        seen.add(row["url"])
        new_rows.append(row)

    if args.limit:
        new_rows = new_rows[: args.limit]

    print(f"\n{args.since} 起作品 {len(rows)} 条，其中待新增 {len(new_rows)} 条（CSV 已有 {len(existing)} 条）")
    for row in new_rows[:12]:
        print(f"  {row['date']} [{row['type']}] {row['title'][:42]}  {row['url']}")
    if len(new_rows) > 12:
        print(f"  …… 其余 {len(new_rows) - 12} 条略")

    if not new_rows:
        print("没有需要新增的抖音作品。")
        return 0
    if args.dry_run:
        print("\n--dry-run：未写入。确认无误后去掉该参数重跑。")
        return 0

    merged = existing + [{k: row.get(k, "") for k in fieldnames} for row in new_rows]
    for i, row in enumerate(merged, start=1):
        row.setdefault("id", "")
        if not str(row.get("id") or "").strip():
            row["id"] = f"rec-{i:04d}"
    write_csv(csv_path, merged, fieldnames)
    print(f"\n已写入 {csv_path}，共 {len(merged)} 条")
    print('下一步：python tools/csv_to_records.py （或 .\\publish.ps1 "补充抖音物料"）')
    return 0


if __name__ == "__main__":
    sys.exit(main())
