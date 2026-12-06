#!/usr/bin/env python3
"""抓取快手账号作品，转成 data/records.csv 的行追加进去。

用法：
    python tools/kuaishou_import.py --login --dry-run
    python tools/kuaishou_import.py --login
    python tools/kuaishou_import.py --user-id <快手用户ID>

首次运行会打开 Chrome，请扫码登录快手；登录态保存在
.kuaishou_profile/（已 gitignore），以后不用重复登录。
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "records.csv"
CACHE_DIR = ROOT / ".kuaishou_cache"
PROFILE_DIR = ROOT / ".kuaishou_profile"

COLUMNS = ["id", "date", "type", "platform", "event", "title", "url", "links"]
TZ = timezone(timedelta(hours=8))
DEFAULT_KEYWORD = "485941515"
DEFAULT_NAME = "天霸青稚"
# 青稚的快手主页 ID（https://www.kuaishou.com/profile/3xqpruttidbkjvc）。
# 新版接口只认这个 eid，不认数字 485941515。
DEFAULT_USER_ID = "3xqpruttidbkjvc"
BASE = "https://www.kuaishou.com"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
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


def is_logged_in(ctx) -> bool:
    try:
        cookies = ctx.cookies(BASE)
    except Exception:
        return False
    values = {c.get("name"): c.get("value") for c in cookies}
    # userId 游客也会下发，必须看登录会话 token。
    # 网页版早已从 live 域名迁到 www 的 server.web*_st，这里同时兼容。
    return any(
        values.get(name)
        for name in (
            "kuaishou.server.webday7_st",
            "kuaishou.server.web_st",
            "kuaishou.live.web_st",
        )
    )


def await_login(page, ctx, timeout: int) -> None:
    print("\n" + "=" * 64)
    print("请在弹出的 Chrome 窗口里用快手 App 扫码登录。")
    print("登录成功后脚本会自动继续，窗口不要关。")
    print("=" * 64)
    for text in ("立即登录", "登录"):
        try:
            loc = page.get_by_text(text, exact=True).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=3000)
                break
        except Exception:
            continue
    deadline = time.time() + timeout
    last_note = 0.0
    while time.time() < deadline:
        if is_logged_in(ctx):
            print("已检测到快手登录态，继续。")
            return
        if time.time() - last_note > 20:
            print(f"  等待扫码登录…（剩余 {int(deadline - time.time())} 秒）")
            last_note = time.time()
        time.sleep(2)
    raise SystemExit("等待快手登录超时。可以重跑，并加 --login 600。")


def scroll_to_bottom(page) -> None:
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


def find_user_objects(node, out: list[dict]) -> None:
    if isinstance(node, dict):
        uid = node.get("user_id") or node.get("userId") or node.get("userid")
        name = node.get("name") or node.get("userName") or node.get("user_name")
        kwai = node.get("kwaiId") or node.get("kwai_id")
        if uid and (name or kwai):
            out.append(
                {
                    "user_id": str(uid),
                    "name": name or "",
                    "kwai_id": str(kwai or ""),
                }
            )
        for value in node.values():
            find_user_objects(value, out)
    elif isinstance(node, list):
        for item in node:
            find_user_objects(item, out)


def resolve_profile(page, keyword: str, expected_name: str) -> str | None:
    users: dict[str, dict] = {}

    def on_response(resp):
        if "/rest/v/search/user" not in resp.url:
            return
        try:
            data = resp.json()
        except Exception:
            return
        found: list[dict] = []
        find_user_objects(data, found)
        for user in found:
            users[user["user_id"]] = user

    page.on("response", on_response)
    # 新版搜索页需要真实输入触发，直接拼 URL 不会返回结果。
    try:
        page.goto(BASE + "/", wait_until="commit", timeout=60000)
    except Exception as exc:
        warn(f"首页加载较慢，继续读取：{str(exc)[:80]}")
    page.wait_for_timeout(4000)
    try:
        box = page.locator("input").first
        if box.count():
            box.click()
            box.fill(keyword)
            box.press("Enter")
    except Exception as exc:
        warn(f"搜索框输入失败，改用 URL 方式：{str(exc)[:80]}")
        try:
            page.goto(
                f"{BASE}/search/user?searchKey={urllib.parse.quote(keyword)}",
                wait_until="commit",
                timeout=60000,
            )
        except Exception:
            pass
    page.wait_for_timeout(7000)
    scroll_to_bottom(page)
    page.wait_for_timeout(2500)

    links = page.eval_on_selector_all(
        "a[href*='/profile/']",
        "els => [...new Set(els.map(e => e.href))]",
    )
    page.remove_listener("response", on_response)

    candidates = list(users.values())
    print(f"搜索到 {len(candidates)} 个候选账号")
    for user in candidates[:20]:
        print(
            f"  {user.get('name') or '?'} | user_id={user.get('user_id')}"
            f" | 快手号={user.get('kwai_id') or ''}"
        )
    for href in links:
        m = re.search(r"/profile/([^/?#]+)", href or "")
        if m:
            uid = m.group(1)
            if not any(u["user_id"] == uid for u in candidates):
                candidates.append({"user_id": uid, "name": "", "kwai_id": ""})

    exact = [
        u for u in candidates
        if u.get("kwai_id") == keyword
        or expected_name in str(u.get("name") or "")
    ]
    if len(exact) == 1:
        print(f"自动选中：{exact[0].get('name') or '?'}（{exact[0]['user_id']}）")
        return exact[0]["user_id"]
    if candidates:
        print("请用 --user-id 指定上面的 user_id 后重跑。")
    else:
        print("没有搜到账号，请提供快手主页链接。")
    return None


def find_feed_photos(node, out: list[dict]) -> None:
    if isinstance(node, dict):
        feeds = node.get("feeds")
        if isinstance(feeds, list):
            for feed in feeds:
                photo = feed.get("photo") if isinstance(feed, dict) else None
                if isinstance(photo, dict) and photo.get("id"):
                    out.append(photo)
        for value in node.values():
            find_feed_photos(value, out)
    elif isinstance(node, list):
        for item in node:
            find_feed_photos(item, out)


def collect_photos(page, user_id: str, since_ts: int, max_scrolls: int) -> list[dict]:
    photos: dict[str, dict] = {}
    state = {"has_more": True}

    def on_response(resp):
        if "/rest/v/profile/feed" not in resp.url:
            return
        try:
            data = resp.json()
        except Exception:
            return
        found: list[dict] = []
        find_feed_photos(data, found)
        for photo in found:
            photos[str(photo["id"])] = photo
        # 新版接口用 pcursor 翻页，没有 hasMore 字段。
        if "hasMore" in data:
            state["has_more"] = bool(data.get("hasMore"))
        elif "pcursor" in data:
            state["has_more"] = bool(data.get("pcursor"))

    page.on("response", on_response)
    try:
        page.goto(f"{BASE}/profile/{user_id}", wait_until="commit", timeout=60000)
    except Exception as exc:
        warn(f"主页加载较慢，继续读取：{str(exc)[:80]}")
    page.wait_for_timeout(6000)
    print(f"已打开主页，初始捕获 {len(photos)} 条")

    stale = 0
    for _ in range(1, max_scrolls + 1):
        before = len(photos)
        scroll_to_bottom(page)
        page.wait_for_timeout(2500)
        stale = stale + 1 if len(photos) == before else 0
        if photos:
            ts = [int(p.get("timestamp") or p.get("time") or 0) for p in photos.values()]
            ts = [t for t in ts if t]
            if ts and min(ts) < since_ts:
                print("已翻到目标起始日期之前，停止滚动。")
                break
        if stale >= 3 and not state["has_more"]:
            print("没有更多作品了，停止滚动。")
            break
        if stale >= 8:
            warn("连续多次没有新数据，停止滚动（可稍后重跑增量）。")
            break
    page.remove_listener("response", on_response)
    return list(photos.values())


def load_cache(user_id: str) -> dict[str, dict]:
    path = CACHE_DIR / f"{user_id}.jsonl"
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
        if item.get("id"):
            cache[str(item["id"])] = item
    return cache


def save_cache(user_id: str, cache: dict[str, dict]) -> Path:
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{user_id}.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for item in cache.values():
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return path


def parse_time(photo: dict) -> datetime | None:
    raw = photo.get("timestamp") or photo.get("time")
    try:
        ts = int(raw)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    if ts < 10_000_000_000:
        ts *= 1000
    return datetime.fromtimestamp(ts / 1000, TZ)


def build_row(photo: dict) -> dict | None:
    dt = parse_time(photo)
    if not dt:
        return None
    pid = str(photo.get("id") or "")
    if not pid:
        return None
    caption = re.sub(r"\s+", " ", photo.get("caption") or "").strip()
    if len(caption) > 60:
        caption = caption[:60].rstrip() + "…"
    is_video = bool(photo.get("manifest")) or bool(photo.get("duration"))
    title = caption or f"[{'视频' if is_video else '图片'}] {dt.strftime('%Y-%m-%d')}"
    return {
        "id": f"ks-{pid}",
        "date": dt.strftime("%Y-%m-%d"),
        "type": "社媒发布",
        "platform": "快手",
        "event": "",
        "title": title,
        "url": f"{BASE}/short-video/{pid}",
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
    parser = argparse.ArgumentParser(description="抓取快手账号作品并追加到 records.csv")
    parser.add_argument("--keyword", default=DEFAULT_KEYWORD, help="搜索关键词，默认快手号 485941515")
    parser.add_argument("--name", default=DEFAULT_NAME, help="期望的账号名关键词")
    parser.add_argument("--user-id", help="快手 profile user_id（主页链接 /profile/<id>）")
    parser.add_argument("--since", default="2000-01-01", help="只导入该日期及之后")
    parser.add_argument("--limit", type=int, default=0, help="最多新增多少条")
    parser.add_argument("--max-scrolls", type=int, default=120, help="最多滚动多少次")
    parser.add_argument("--login", nargs="?", type=int, const=300, default=0, help="等待扫码登录的秒数")
    parser.add_argument("--headless", action="store_true", help="不显示浏览器窗口")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写入 CSV")
    parser.add_argument("--cache-only", action="store_true", help="不重新抓取，直接用缓存")
    parser.add_argument("--fixture", help="用本地 JSON 代替浏览器抓取（调试用）")
    parser.add_argument("--csv", default=str(CSV_PATH), help="目标 CSV，默认 data/records.csv")
    args = parser.parse_args()

    since = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=TZ)
    user_id = args.user_id or DEFAULT_USER_ID

    if args.fixture:
        payload = json.loads(Path(args.fixture).read_text(encoding="utf-8-sig"))
        items = payload if isinstance(payload, list) else payload.get("items") or []
        cache = {str(x["id"]): x for x in items if x.get("id")}
    elif args.cache_only:
        if not user_id:
            raise SystemExit("--cache-only 需要同时提供 --user-id。")
        cache = load_cache(user_id)
        if not cache:
            raise SystemExit("快手缓存为空，先去掉 --cache-only 抓取一次。")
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
                viewport={"width": 1440, "height": 1000},
                locale="zh-CN",
            )
            ctx.add_init_script(STEALTH_JS)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                page.goto(BASE + "/", wait_until="commit", timeout=60000)
            except Exception as exc:
                warn(f"首页加载较慢，继续尝试登录：{str(exc)[:80]}")
            page.wait_for_timeout(6000)
            if not is_logged_in(ctx):
                if args.login <= 0:
                    raise SystemExit("快手未登录。请加上 --login 300。")
                await_login(page, ctx, args.login)
            if not user_id:
                user_id = resolve_profile(page, args.keyword, args.name)
                if not user_id:
                    ctx.close()
                    raise SystemExit(
                        "无法自动确定快手账号。请提供主页链接，或用 --user-id <id> 重跑。"
                    )
            photos = collect_photos(page, user_id, int(since.timestamp() * 1000), args.max_scrolls)
            cache = load_cache(user_id)
            for photo in photos:
                if photo.get("id"):
                    cache[str(photo["id"])] = photo
            path = save_cache(user_id, cache)
            print(f"缓存已更新：{path.relative_to(ROOT)}（{len(cache)} 条）")
            ctx.close()

    rows = []
    for photo in cache.values():
        row = build_row(photo)
        if not row:
            continue
        if row["_dt"] < since:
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
    for row in new_rows[:15]:
        print(f"  {row['date']} {row['title'][:45]}  {row['url']}")
    if len(new_rows) > 15:
        print(f"  …… 其余 {len(new_rows) - 15} 条略")
    if not new_rows:
        print("没有需要新增的快手作品。")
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
    print('下一步：python tools/csv_to_records.py （或 .\\publish.ps1 "补充快手物料"）')
    return 0


if __name__ == "__main__":
    sys.exit(main())
