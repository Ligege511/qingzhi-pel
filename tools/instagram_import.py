#!/usr/bin/env python3
"""抓取 Instagram 账号帖子，转成 data/records.csv 的行追加进去。

用法：
    python tools/instagram_import.py --login --dry-run
    python tools/instagram_import.py --login
    python tools/instagram_import.py --cache-only

首次运行会打开 Chrome，请手动登录 Instagram；登录态保存在
.instagram_profile/（已 gitignore），以后不用重复登录。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "records.csv"
CACHE_DIR = ROOT / ".instagram_cache"
PROFILE_DIR = ROOT / ".instagram_profile"

COLUMNS = ["id", "date", "type", "platform", "event", "title", "url", "links"]
TZ = timezone(timedelta(hours=8))
BASE = "https://www.instagram.com"
DEFAULT_USERNAME = "tianbaqzz"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en', 'zh-CN']});
window.chrome = window.chrome || {runtime: {}};
"""

if not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def warn(msg: str) -> None:
    print(f"  ! {msg}")


def is_logged_in(ctx) -> bool:
    try:
        cookies = ctx.cookies(BASE)
    except Exception:
        return False
    return any(c.get("name") == "sessionid" and c.get("value") for c in cookies)


def await_login(page, ctx, timeout: int) -> None:
    print("\n" + "=" * 64)
    print("请在弹出的 Chrome 窗口里登录 Instagram。")
    print("登录成功后脚本会自动继续，窗口不要关。")
    print("=" * 64)
    try:
        page.goto(BASE + "/accounts/login/", wait_until="domcontentloaded", timeout=60000)
    except Exception:
        pass
    deadline = time.time() + timeout
    last_note = 0.0
    while time.time() < deadline:
        if is_logged_in(ctx):
            print("已检测到 Instagram 登录态，继续。")
            return
        if time.time() - last_note > 20:
            print(f"  等待登录…（剩余 {int(deadline - time.time())} 秒）")
            last_note = time.time()
        time.sleep(2)
    raise SystemExit("等待 Instagram 登录超时。可以重跑，并加 --login 600。")


def find_media_nodes(node, out: list[dict]) -> None:
    """只从本人时间线连接里提取帖子，避开“推荐帖子”。"""
    if isinstance(node, dict):
        for key, value in node.items():
            if "user_timeline_graphql_connection" in key or key == "edge_owner_to_timeline_media":
                edges = value.get("edges") if isinstance(value, dict) else None
                for edge in edges or []:
                    item = (edge or {}).get("node") or {}
                    code = item.get("code") or item.get("shortcode")
                    taken = item.get("taken_at") or item.get("taken_at_timestamp")
                    if not (code and taken):
                        continue
                    caption = ""
                    cap = item.get("caption")
                    if isinstance(cap, dict):
                        caption = cap.get("text") or ""
                    elif isinstance(cap, str):
                        caption = cap
                    if not caption:
                        try:
                            caption = item["edge_media_to_caption"]["edges"][0]["node"]["text"]
                        except Exception:
                            pass
                    out.append(
                        {
                            "shortcode": str(code),
                            "taken_at": int(taken),
                            "caption": caption or "",
                            "__typename": item.get("__typename") or item.get("media_type") or "",
                            "is_video": bool(item.get("is_video"))
                            or item.get("__typename") == "GraphVideo",
                        }
                    )
            find_media_nodes(value, out)
    elif isinstance(node, list):
        for item in node:
            find_media_nodes(item, out)


def collect_profile_posts(page, username: str) -> dict[str, dict]:
    found: dict[str, dict] = {}

    def on_response(resp):
        if "graphql" not in resp.url and "web_profile_info" not in resp.url:
            return
        try:
            data = resp.json()
        except Exception:
            return
        nodes: list[dict] = []
        find_media_nodes(data, nodes)
        for node in nodes:
            found[node["shortcode"]] = node

    page.on("response", on_response)
    page.goto(f"{BASE}/{username}/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)

    for _ in range(4):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1800)

    if not found:
        links = page.eval_on_selector_all(
            "main a[href*='/p/'], main a[href*='/reel/']",
            "els => [...new Set(els.map(e => e.href))]",
        )
        for href in links:
            m = re.search(r"/(?:p|reel)/([A-Za-z0-9_-]+)", href or "")
            if m:
                found.setdefault(m.group(1), {"shortcode": m.group(1)})
    page.remove_listener("response", on_response)
    return found


def parse_meta(page, selector: str) -> str:
    try:
        el = page.locator(selector).first
        if el.count():
            return (el.get_attribute("content") or "").strip()
    except Exception:
        pass
    return ""


def extract_post(page, shortcode: str, cached: dict | None) -> dict | None:
    info = dict(cached or {})
    url = f"{BASE}/p/{shortcode}/"
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2500)
    except Exception as exc:
        warn(f"打开帖子 {shortcode} 失败：{str(exc)[:80]}")
        return None if not info.get("taken_at") else info

    if not info.get("taken_at"):
        dt_raw = ""
        try:
            el = page.locator("time[datetime]").first
            if el.count():
                dt_raw = el.get_attribute("datetime") or ""
        except Exception:
            pass
        if not dt_raw:
            dt_raw = parse_meta(page, 'meta[property="article:published_time"]')
        if dt_raw:
            try:
                info["taken_at"] = int(datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).timestamp())
            except Exception:
                pass

    if not info.get("caption"):
        desc = parse_meta(page, 'meta[property="og:description"]')
        title = parse_meta(page, 'meta[property="og:title"]')
        caption = desc or title
        m = re.search(r':\s*"?([^"].+?)"?\s*$', caption)
        if m:
            caption = m.group(1)
        if re.match(r"^\d[\d,]*\s+likes?,\s+.*comments?\s+-", caption):
            caption = ""
        info["caption"] = caption.strip()

    if "is_video" not in info:
        info["is_video"] = bool(page.locator("video").count()) or bool(parse_meta(page, 'meta[property="og:video"]'))
    info["shortcode"] = shortcode
    info["url"] = url
    return info


def load_cache(username: str) -> dict[str, dict]:
    path = CACHE_DIR / f"{username}.jsonl"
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
        if item.get("shortcode"):
            cache[item["shortcode"]] = item
    return cache


def save_cache(username: str, cache: dict[str, dict]) -> Path:
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{username}.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for item in cache.values():
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return path


def build_row(item: dict) -> dict | None:
    try:
        ts = int(item.get("taken_at") or 0)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    dt = datetime.fromtimestamp(ts, TZ)
    shortcode = item.get("shortcode")
    if not shortcode:
        return None
    caption = re.sub(r"\s+", " ", item.get("caption") or "").strip()
    if len(caption) > 60:
        caption = caption[:60].rstrip() + "…"
    kind = "视频" if item.get("is_video") else "照片"
    title = caption or f"[{kind}] {dt.strftime('%Y-%m-%d')}"
    return {
        "id": f"ig-{shortcode}",
        "date": dt.strftime("%Y-%m-%d"),
        "type": "社媒发布",
        "platform": "Instagram",
        "event": "",
        "title": title,
        "url": f"{BASE}/p/{shortcode}/",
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
    parser = argparse.ArgumentParser(description="抓取 Instagram 账号帖子并追加到 records.csv")
    parser.add_argument("--username", default=DEFAULT_USERNAME, help="Instagram 用户名")
    parser.add_argument("--login", nargs="?", type=int, const=300, default=0, help="等待登录的秒数")
    parser.add_argument("--headless", action="store_true", help="不显示浏览器窗口")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写入 CSV")
    parser.add_argument("--cache-only", action="store_true", help="不重新抓取，直接用缓存")
    parser.add_argument("--fixture", help="用本地 JSON 代替浏览器抓取（调试用）")
    parser.add_argument("--since", help="只导入该日期及之后")
    parser.add_argument("--limit", type=int, default=0, help="最多新增多少条")
    parser.add_argument("--csv", default=str(CSV_PATH), help="目标 CSV，默认 data/records.csv")
    args = parser.parse_args()

    username = args.username.lstrip("@").strip()
    since = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=TZ) if args.since else None

    if args.fixture:
        payload = json.loads(Path(args.fixture).read_text(encoding="utf-8-sig"))
        items = payload if isinstance(payload, list) else payload.get("items") or []
        cache = {str(x["shortcode"]): x for x in items if x.get("shortcode")}
    elif args.cache_only:
        cache = load_cache(username)
        if not cache:
            raise SystemExit("Instagram 缓存为空，先去掉 --cache-only 抓取一次。")
        print(f"直接使用缓存：{len(cache)} 条")
    else:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover
            raise SystemExit("需要 Playwright：pip install playwright") from exc

        PROFILE_DIR.mkdir(exist_ok=True)
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(PROFILE_DIR),
                channel="chrome",
                headless=args.headless,
                args=["--disable-blink-features=AutomationControlled"],
                user_agent=UA,
                viewport={"width": 1280, "height": 900},
                locale="en-US",
            )
            ctx.add_init_script(STEALTH_JS)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            if not is_logged_in(ctx):
                if args.login <= 0:
                    raise SystemExit("Instagram 未登录。请加上 --login 300。")
                await_login(page, ctx, args.login)
            posts = collect_profile_posts(page, username)
            print(f"发现 {len(posts)} 条帖子，读取详情…")
            # 以主页接口为准，避免把“推荐帖子”混进缓存。
            cache = dict(posts)
            for i, (shortcode, info) in enumerate(cache.items(), start=1):
                if not info.get("taken_at"):
                    extracted = extract_post(page, shortcode, info)
                    if extracted:
                        cache[shortcode] = extracted
                print(f"  {i}/{len(cache)} {shortcode}")
                page.wait_for_timeout(500)
            path = save_cache(username, cache)
            print(f"缓存已更新：{path.relative_to(ROOT)}（{len(cache)} 条）")
            ctx.close()

    rows = []
    for item in cache.values():
        row = build_row(item)
        if not row:
            continue
        if since and row["_dt"] < since:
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

    print(f"\n待新增 {len(new_rows)} 条（CSV 已有 {len(existing)} 条）")
    for row in new_rows:
        print(f"  {row['date']} {row['title'][:45]}  {row['url']}")
    if not new_rows:
        print("没有需要新增的 Instagram 帖子。")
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
    print('下一步：python tools/csv_to_records.py （或 .\\publish.ps1 "补充 Instagram 物料"）')
    return 0


if __name__ == "__main__":
    sys.exit(main())
