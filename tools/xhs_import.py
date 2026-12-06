#!/usr/bin/env python3
"""按小红书账号批量抓取笔记，转成 data/records.csv 的行追加进去。

用法：
    python tools/xhs_import.py --login --dry-run
    python tools/xhs_import.py --user-id <小红书用户ID> --dry-run
    python tools/xhs_import.py --user-id <小红书用户ID>

不传 --user-id 时，会按关键词「天霸青稚」搜索用户并列出候选账号；
确认后把 user_id 记下来重跑即可。

首次运行会打开 Chrome 窗口，请扫码登录；登录态保存在 .xhs_profile/
（已 gitignore），以后不用重复登录。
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
CACHE_DIR = ROOT / ".xhs_cache"
PROFILE_DIR = ROOT / ".xhs_profile"
DOMAINS = {
    "xiaohongshu": "https://www.xiaohongshu.com",
    "rednote": "https://www.rednote.com",
}

COLUMNS = ["id", "date", "type", "platform", "event", "title", "url", "links"]
TZ = timezone(timedelta(hours=8))
DEFAULT_KEYWORD = "天霸青稚"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
SEARCH_USER_MARKS = ("/api/sns/web/v1/search/users", "/api/sns/web/v1/search/onebox")
POSTED_MARKS = ("/api/sns/web/v1/user_posted",)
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


def is_logged_in(page, ctx, base: str) -> bool:
    try:
        if "/login" in (page.url or "").lower():
            return False
    except Exception:
        pass
    try:
        cookies = ctx.cookies(base)
    except Exception:
        return False
    return any(c.get("name") == "web_session" and c.get("value") for c in cookies)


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
    """递归找出带 user_id + nickname 的用户对象。"""
    if isinstance(node, dict):
        if node.get("user_id") and (node.get("nickname") or node.get("nick_name")):
            out.append(node)
        for value in node.values():
            find_user_objects(value, out)
    elif isinstance(node, list):
        for item in node:
            find_user_objects(item, out)


def ensure_login(page, ctx, login_wait: int, base: str) -> None:
    page.goto(base + "/explore", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    if is_logged_in(page, ctx, base):
        return
    if login_wait <= 0:
        raise SystemExit("小红书未登录。请加上 --login 300，扫码登录后再抓。")
    print("\n" + "=" * 64)
    print("请在弹出的 Chrome 窗口里扫码登录小红书。")
    print("登录成功后脚本会自动继续，窗口不要关。")
    print("=" * 64)
    deadline = time.time() + login_wait
    last_note = 0.0
    while time.time() < deadline:
        if is_logged_in(page, ctx, base):
            print("已检测到小红书登录态，继续。")
            return
        if time.time() - last_note > 20:
            print(f"  等待扫码登录…（剩余 {int(deadline - time.time())} 秒）")
            last_note = time.time()
        time.sleep(2)
    raise SystemExit("等待小红书登录超时。可以重跑，并加 --login 600。")


def search_once(page, ctx, keyword: str, base: str) -> list[dict]:
    users: dict[str, dict] = {}

    def on_response(resp):
        if not any(mark in resp.url for mark in SEARCH_USER_MARKS):
            return
        try:
            data = resp.json()
        except Exception:
            return
        found: list[dict] = []
        find_user_objects(data, found)
        for user in found:
            uid = str(user.get("user_id") or "")
            if uid:
                users[uid] = user

    page.on("response", on_response)
    url = base + "/search_result?keyword=" + urllib.parse.quote(keyword) + "&type=51"
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)
    scroll_to_bottom(page)
    page.wait_for_timeout(3000)

    # DOM 兜底：从用户链接里提取 user_id
    try:
        links = page.eval_on_selector_all(
            "a[href*='/user/profile/']",
            "els => els.map(e => ({href: e.href, text: (e.innerText||'').trim()}))",
        )
    except Exception:
        links = []
    for link in links:
        m = re.search(r"/user/profile/([0-9a-zA-Z]+)", link.get("href", ""))
        if m:
            uid = m.group(1)
            users.setdefault(uid, {"user_id": uid, "nickname": link.get("text", "")})
    page.remove_listener("response", on_response)
    return list(users.values())


def scrape(
    user_id: str | None,
    keyword: str,
    login_wait: int,
    since_ts: int,
    max_scrolls: int,
    headless: bool,
    browser: str,
    profile_dir: Path,
    base: str,
) -> tuple[str | None, list[dict]]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("需要 Playwright：pip install playwright") from exc

    profile_dir.mkdir(exist_ok=True)
    notes: dict[str, dict] = {}
    state = {"has_more": True}

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(profile_dir),
            channel="msedge" if browser == "edge" else "chrome",
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
            user_agent=UA,
            viewport={"width": 1280, "height": 900},
            locale="zh-CN",
        )
        ctx.add_init_script(STEALTH_JS)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        ensure_login(page, ctx, login_wait, base)

        if not user_id:
            print(f"正在搜索小红书用户：{keyword}")
            candidates = search_once(page, ctx, keyword, base)
            if not candidates:
                ctx.close()
                raise SystemExit("没搜到候选账号。请把小红书主页链接或小红书号发给我。")
            print("\n候选账号：")
            for i, user in enumerate(candidates, start=1):
                print(
                    f"  {i}. {user.get('nickname') or user.get('nick_name') or '?'}"
                    f"  user_id={user.get('user_id')}"
                    f"  小红书号={user.get('red_id') or user.get('redId') or ''}"
                    f"  粉丝={user.get('fans') or ''}"
                )
            strong = [
                u for u in candidates
                if re.search(r"青稚|天霸", str(u.get("nickname") or u.get("nick_name") or ""))
            ]
            if len(strong) == 1:
                user_id = str(strong[0]["user_id"])
                print(f"\n自动选中：{strong[0].get('nickname') or strong[0].get('nick_name')}（{user_id}）")
            else:
                ctx.close()
                raise SystemExit(
                    "候选账号不止一个或不明确。请用 --user-id <上面的 user_id> 重跑，"
                    "或把准确的主页链接发给我。"
                )

        def on_response(resp):
            if not any(mark in resp.url for mark in POSTED_MARKS):
                return
            try:
                data = resp.json()
            except Exception:
                if resp.status >= 400:
                    warn(f"笔记接口返回 HTTP {resp.status}（可能需要重新登录或验证）")
                return
            payload = data.get("data") or {}
            items = payload.get("notes") or payload.get("items") or []
            for item in items:
                note = item.get("note_card") or item
                note_id = str(note.get("note_id") or item.get("note_id") or "")
                if note_id:
                    notes[note_id] = {**note, "note_id": note_id, "_user": item.get("user")}
            state["has_more"] = bool(payload.get("has_more", False))
            if items:
                print(f"  捕获 {len(items)} 条，累计 {len(notes)} 条")

        page.on("response", on_response)
        page.goto(
            f"{base}/user/profile/{user_id}",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(5000)

        stale = 0
        for _ in range(1, max_scrolls + 1):
            before = len(notes)
            scroll_to_bottom(page)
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
            stale = stale + 1 if len(notes) == before else 0
            if notes:
                oldest = min(int(n.get("time") or 0) for n in notes.values() if n.get("time"))
                if oldest and oldest < since_ts:
                    print("  已翻到目标起始日期之前，停止滚动。")
                    break
            if stale >= 3 and not state["has_more"]:
                print("  没有更多笔记了，停止滚动。")
                break
            if stale >= 8:
                warn("连续多次没有新数据，停止滚动（可稍后重跑增量）。")
                break

        ctx.close()

    return user_id, list(notes.values())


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
        if item.get("note_id"):
            cache[str(item["note_id"])] = item
    return cache


def save_cache(user_id: str, cache: dict[str, dict]) -> Path:
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{user_id}.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for item in cache.values():
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return path


def parse_time(value) -> datetime | None:
    try:
        ts = int(value)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    return datetime.fromtimestamp(ts / 1000, TZ)


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\u200b", "")).strip()


def build_row(note: dict) -> dict | None:
    dt = parse_time(note.get("time"))
    if not dt:
        return None
    note_id = str(note.get("note_id") or "")
    if not note_id:
        return None
    title = clean_text(note.get("display_title") or note.get("title") or note.get("desc") or "")
    if len(title) > 60:
        title = title[:60].rstrip() + "…"
    if not title:
        title = f"[笔记] {dt.strftime('%Y-%m-%d')}"
    return {
        "id": f"xhs-{note_id}",
        "date": dt.strftime("%Y-%m-%d"),
        "type": "社媒发布",
        "platform": "小红书",
        "event": "",
        "title": title,
        "url": f"https://www.xiaohongshu.com/explore/{note_id}",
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
    parser = argparse.ArgumentParser(description="抓取小红书账号笔记并追加到 records.csv")
    parser.add_argument("--user-id", help="小红书 user_id（从主页链接 /user/profile/<id> 获取）")
    parser.add_argument("--keyword", default=DEFAULT_KEYWORD, help="搜索用户时用的关键词")
    parser.add_argument("--since", default="2024-01-01", help="只导入该日期及之后，默认 2024-01-01")
    parser.add_argument("--until", help="只导入该日期及之前")
    parser.add_argument("--limit", type=int, default=0, help="最多新增多少条（0 表示不限）")
    parser.add_argument("--max-scrolls", type=int, default=120, help="最多滚动多少次")
    parser.add_argument("--login", nargs="?", type=int, const=300, default=0, help="等待扫码登录的秒数")
    parser.add_argument("--headless", action="store_true", help="不显示浏览器窗口（不建议首次使用）")
    parser.add_argument("--browser", choices=["chrome", "edge"], default="chrome", help="使用哪个浏览器登录/抓取")
    parser.add_argument("--profile-dir", help="浏览器登录态目录（默认按浏览器自动选择）")
    parser.add_argument("--domain", choices=["xiaohongshu", "rednote"], default="xiaohongshu", help="使用哪个站点")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写入 CSV")
    parser.add_argument("--cache-only", action="store_true", help="不重新抓取，直接用已保存的缓存")
    parser.add_argument("--fixture", help="用本地 JSON 代替浏览器抓取（调试用）")
    parser.add_argument("--csv", default=str(CSV_PATH), help="目标 CSV，默认 data/records.csv")
    args = parser.parse_args()

    since = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=TZ)
    until = datetime.strptime(args.until, "%Y-%m-%d").replace(tzinfo=TZ) if args.until else None

    if args.fixture:
        payload = json.loads(Path(args.fixture).read_text(encoding="utf-8-sig"))
        items = payload.get("notes") if isinstance(payload, dict) else payload
        user_id = args.user_id or "fixture"
        cache = {str(x["note_id"]): x for x in items if x.get("note_id")}
    elif args.cache_only:
        if not args.user_id:
            raise SystemExit("--cache-only 需要同时提供 --user-id。")
        user_id = args.user_id
        cache = load_cache(user_id)
        if not cache:
            raise SystemExit("小红书缓存为空，先去掉 --cache-only 抓取一次。")
        print(f"直接使用缓存：{len(cache)} 条")
    else:
        profile_dir = (
            Path(args.profile_dir)
            if args.profile_dir
            else ROOT / (".xhs_profile_edge" if args.browser == "edge" else ".xhs_profile")
        )
        user_id, items = scrape(
            args.user_id,
            args.keyword,
            args.login,
            int(since.timestamp() * 1000),
            args.max_scrolls,
            args.headless,
            args.browser,
            profile_dir,
            DOMAINS[args.domain],
        )
        cache = load_cache(user_id)
        for item in items:
            if item.get("note_id"):
                cache[str(item["note_id"])] = item
        path = save_cache(user_id, cache)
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

    print(f"\n{args.since} 起笔记 {len(rows)} 条，其中待新增 {len(new_rows)} 条（CSV 已有 {len(existing)} 条）")
    for row in new_rows[:12]:
        print(f"  {row['date']} [{row['type']}] {row['title'][:42]}  {row['url']}")
    if len(new_rows) > 12:
        print(f"  …… 其余 {len(new_rows) - 12} 条略")

    if not new_rows:
        print("没有需要新增的小红书笔记。")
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
    print('下一步：python tools/csv_to_records.py （或 .\\publish.ps1 "补充小红书物料"）')
    return 0


if __name__ == "__main__":
    sys.exit(main())
