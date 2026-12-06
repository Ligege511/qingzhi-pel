#!/usr/bin/env python3
"""按微博 UID 批量抓取微博，转成 data/records.csv 的行追加进去。

用法：
    python tools/weibo_import.py --uid 7476539366 --dry-run   # 先看会写什么
    python tools/weibo_import.py --uid 7476539366             # 真正写入
    .\\publish.ps1 "补充微博历史"                              # 再发布

数据流：
    m.weibo.cn API  ->  .weibo_cache/<uid>.jsonl  ->  data/records.csv  ->  records.js

微博对裸 HTTP 请求一律返回 432（反爬），所以默认走 Playwright 启动真实 Chromium：
先用登录 Cookie 打开一次个人页过掉「访客校验」，再在同一个浏览器上下文里翻页取 JSON。
抓取结果缓存在 .weibo_cache/（已 gitignore），重跑时只增量拉新微博。
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "records.csv"
CACHE_DIR = ROOT / ".weibo_cache"
COOKIE_FILE = ROOT / ".weibo_cookie"
PROFILE_DIR = ROOT / ".weibo_profile"

API = "https://m.weibo.cn/api/container/getIndex"
COLUMNS = ["id", "date", "type", "platform", "event", "title", "url", "links"]
TYPES = ["赛事", "直播", "社媒发布", "采访", "活动", "其他"]
TZ = timezone(timedelta(hours=8))
PAGE_SIZE = 10
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
LIVE_HINTS = re.compile(r"直播回放|直播预告|直播预约|今晚开播|将在.*直播|直播间")
CHROME_ARGS = ["--disable-blink-features=AutomationControlled"]
STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh', 'en']});
window.chrome = window.chrome || {runtime: {}};
"""

warnings: list[str] = []

if not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def warn(msg: str) -> None:
    warnings.append(msg)


def parse_cookie(raw: str) -> dict[str, str]:
    jar: dict[str, str] = {}
    for part in re.split(r"[;\n]", raw or ""):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, value = part.split("=", 1)
        jar[name.strip()] = value.strip()
    return jar


def load_cookie(explicit: str | None) -> dict[str, str]:
    if explicit:
        return parse_cookie(explicit)
    env = os.environ.get("WEIBO_COOKIE", "")
    if env.strip():
        return parse_cookie(env)
    if COOKIE_FILE.exists():
        return parse_cookie(COOKIE_FILE.read_text(encoding="utf-8-sig"))
    raise SystemExit(
        "缺少微博登录 Cookie。三种提供方式任选其一：\n"
        "  1) $env:WEIBO_COOKIE = \"SUB=...; _T_WM=...\"\n"
        "  2) 把 Cookie 字符串写进项目根目录的 .weibo_cookie（已在 .gitignore）\n"
        "  3) python tools/weibo_import.py --cookie \"SUB=...\" --uid ..."
    )


def api_url(uid: str, page: int) -> str:
    query = urllib.parse.urlencode(
        {"type": "uid", "value": uid, "containerid": f"107603{uid}", "page": page}
    )
    return f"{API}?{query}"


class BrowserFetcher:
    """真实 Chromium：过访客校验后用同一上下文请求接口。"""

    def __init__(
        self,
        uid: str,
        cookie: dict[str, str],
        headless: bool = True,
        login_wait: int = 0,
    ) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - 环境问题
            raise SystemExit(
                "需要 Playwright：pip install playwright && python -m playwright install chromium"
            ) from exc

        self.uid = uid
        self._pw = sync_playwright().start()
        persistent = PROFILE_DIR.exists() or login_wait > 0
        context_args = {
            "headless": headless,
            "args": CHROME_ARGS,
            "user_agent": UA,
            "viewport": {"width": 390, "height": 844},
            "locale": "zh-CN",
            "is_mobile": True,
            "has_touch": True,
        }
        if persistent:
            self._browser = None
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(
                    str(PROFILE_DIR), channel="chrome", **context_args
                )
            except Exception:
                # 没装 Playwright 自带 Chromium 时，回退到默认浏览器
                self._ctx = self._pw.chromium.launch_persistent_context(
                    str(PROFILE_DIR), **context_args
                )
        else:
            try:
                self._browser = self._pw.chromium.launch(
                    headless=headless, channel="chrome", args=CHROME_ARGS
                )
            except Exception:
                self._browser = self._pw.chromium.launch(headless=headless, args=CHROME_ARGS)
            self._ctx = self._browser.new_context(
                user_agent=UA,
                viewport={"width": 390, "height": 844},
                locale="zh-CN",
                is_mobile=True,
                has_touch=True,
            )
        self._ctx.add_init_script(STEALTH_JS)
        if cookie:
            self._ctx.add_cookies(
                [{"name": k, "value": v, "domain": ".weibo.cn", "path": "/"} for k, v in cookie.items()]
            )
        self._bootstrap()
        if login_wait > 0:
            self._await_login(login_wait)
        self._ensure_login()

    def _bootstrap(self) -> None:
        """打开个人页，让访客校验跑完（会补上 _T_WM / MLOGIN 等 Cookie）。"""
        page = self._ctx.new_page()
        try:
            page.goto(f"https://m.weibo.cn/u/{self.uid}", wait_until="load", timeout=60000)
            for _ in range(25):
                try:
                    if page.evaluate("location.host") == "m.weibo.cn":
                        return
                except Exception:
                    pass
                time.sleep(1)
            warn("访客校验未在 25 秒内完成，仍尝试直接请求接口")
        finally:
            page.close()

    def _is_logged_in(self) -> bool:
        try:
            cfg = self._ctx.request.get("https://m.weibo.cn/api/config").json()
        except Exception:
            return False
        return bool((cfg.get("data") or {}).get("login"))

    def _await_login(self, timeout: int) -> None:
        page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        page.goto("https://m.weibo.cn/", wait_until="load", timeout=60000)
        print("\n" + "=" * 60)
        print("请在弹出的浏览器里登录微博（扫码即可），登录完成后会自动继续…")
        print("=" * 60)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self._is_logged_in():
                print("已检测到登录态，继续抓取。")
                jar = [c for c in self._ctx.cookies() if c["domain"].endswith("weibo.cn")]
                if jar:
                    COOKIE_FILE.write_text(
                        "; ".join(f"{c['name']}={c['value']}" for c in jar), encoding="utf-8"
                    )
                return
            time.sleep(2)
        raise SystemExit(
            f"等待登录超时（{timeout}s）。可重试，或手动把 Cookie 写进 .weibo_cookie"
        )

    def _ensure_login(self) -> None:
        if self._is_logged_in():
            return
        raise SystemExit(
            "当前 Cookie 不是登录态（微博只允许登录用户翻页）。\n"
            "最简单的做法：python tools/weibo_import.py --uid %s --login\n"
            "会弹出浏览器，扫码登录一次后自动保存并继续抓取。" % self.uid
        )

    def fetch(self, page: int) -> dict:
        resp = self._ctx.request.get(
            api_url(self.uid, page), headers={"Referer": f"https://m.weibo.cn/u/{self.uid}"}
        )
        if resp.status != 200:
            raise SystemExit(f"第 {page} 页返回 HTTP {resp.status}")
        try:
            return resp.json()
        except Exception as exc:
            raise SystemExit(
                f"第 {page} 页返回的不是 JSON（{exc}）。多半是登录态失效，用 --login 重新登录一次。"
            ) from exc

    def close(self) -> None:
        try:
            self._ctx.close()
            if self._browser is not None:
                self._browser.close()
        finally:
            self._pw.stop()


class HttpFetcher:
    """直接 urllib 请求；仅在 --engine http 时使用（多数网络下会被 432 拦截）。"""

    def __init__(self, uid: str, cookie: dict[str, str]) -> None:
        self.uid = uid
        self.headers = {
            "User-Agent": UA,
            "Referer": f"https://m.weibo.cn/u/{uid}",
            "Accept": "application/json, text/plain, */*",
            "X-Requested-With": "XMLHttpRequest",
            "MWeibo-Pwa": "1",
            "Cookie": "; ".join(f"{k}={v}" for k, v in cookie.items()),
        }
        xsrf = cookie.get("XSRF-TOKEN", "")
        if xsrf:
            self.headers["X-XSRF-TOKEN"] = urllib.parse.unquote(xsrf)

    def fetch(self, page: int) -> dict:
        req = urllib.request.Request(api_url(self.uid, page), headers=self.headers)
        last: Exception | None = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code in (403, 418, 432):
                    raise SystemExit(
                        f"微博返回 HTTP {exc.code}（反爬拦截）。改用默认的浏览器引擎：去掉 --engine http"
                    ) from exc
                if exc.code >= 500:
                    time.sleep(2 + attempt * 4)
                    continue
                raise
            except (urllib.error.URLError, TimeoutError) as exc:
                last = exc
                time.sleep(2 + attempt * 4)
        raise SystemExit(f"请求第 {page} 页失败：{last}")

    def close(self) -> None:
        pass


def make_fetcher(args, uid: str, cookie: dict[str, str]):
    if args.engine == "http":
        return HttpFetcher(uid, cookie)
    return BrowserFetcher(
        uid,
        cookie,
        headless=not (args.headed or args.login),
        login_wait=args.login,
    )


def collect_mblogs(node, out: list[dict]) -> None:
    if isinstance(node, dict):
        mblog = node.get("mblog")
        if isinstance(mblog, dict) and mblog.get("id"):
            out.append(mblog)
        for key in ("cards", "card_group", "list"):
            if isinstance(node.get(key), list):
                collect_mblogs(node[key], out)
    elif isinstance(node, list):
        for item in node:
            collect_mblogs(item, out)


def relative_date(text: str) -> datetime | None:
    now = datetime.now(TZ)
    text = (text or "").replace("&nbsp;", " ").strip()
    for pattern, unit in (
        (r"^(\d+)\s*秒前$", "seconds"),
        (r"^(\d+)\s*分钟前$", "minutes"),
        (r"^(\d+)\s*小时前$", "hours"),
    ):
        m = re.match(pattern, text)
        if m:
            value = int(m.group(1))
            if unit == "seconds":
                return now - timedelta(seconds=value)
            if unit == "minutes":
                return now - timedelta(minutes=value)
            return now - timedelta(hours=value)
    if text in ("刚刚", "刚刚发布"):
        return now
    m = re.match(r"^今天\s*(\d{1,2}):(\d{2})$", text)
    if m:
        return now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    m = re.match(r"^昨天\s*(\d{1,2}):(\d{2})$", text)
    if m:
        return (now - timedelta(days=1)).replace(
            hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0
        )
    return None


def parse_created(value: str) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    dt = relative_date(raw)
    if dt:
        return dt
    m = re.match(r"^(\d{1,2})-(\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?$", raw)
    if m:
        now = datetime.now(TZ)
        candidate = now.replace(
            month=int(m.group(1)),
            day=int(m.group(2)),
            hour=int(m.group(3) or 0),
            minute=int(m.group(4) or 0),
            second=0,
            microsecond=0,
        )
        if candidate - now > timedelta(days=1):
            candidate = candidate.replace(year=now.year - 1)
        return candidate
    try:
        return parsedate_to_datetime(raw).astimezone(TZ)
    except (TypeError, ValueError):
        pass
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=TZ)
        except ValueError:
            continue
    warn(f"无法解析时间「{raw}」，该条已跳过")
    return None


def strip_html(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text or "")
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"[ \t\u3000]+", " ", text).strip()


def make_title(text: str) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if not flat:
        return ""
    if len(flat) > 60:
        flat = flat[:60].rstrip() + "…"
    return flat


def classify(text: str, mblog: dict, default_type: str) -> str:
    if default_type:
        return default_type
    page = mblog.get("page_info") or {}
    if LIVE_HINTS.search(text) or page.get("object_type") == "live":
        return "直播"
    return "社媒发布"


def build_row(mblog: dict, uid: str, default_type: str) -> dict | None:
    dt = parse_created(mblog.get("created_at", ""))
    if not dt:
        return None
    text = strip_html(mblog.get("text") or "")
    title = make_title(text)
    page = mblog.get("page_info") or {}
    if not title:
        kind = "视频" if page.get("type") == "video" else "图片"
        title = f"[{kind}微博] {dt.strftime('%Y-%m-%d')}"

    bid = mblog.get("bid") or mblog.get("mblogid") or mblog.get("id")
    url = f"https://weibo.com/{uid}/{bid}"

    links: list[str] = []
    retweet = mblog.get("retweeted_status") or {}
    rid = retweet.get("bid") or retweet.get("mblogid")
    if rid:
        author = (retweet.get("user") or {}).get("id") or "0"
        links.append(f"原微博::https://weibo.com/{author}/{rid}")
    if page.get("type") == "video" and page.get("page_url"):
        links.append(f"原视频::{page['page_url']}")

    return {
        "id": f"wb-{mblog.get('id')}",
        "date": dt.strftime("%Y-%m-%d"),
        "type": classify(text, mblog, default_type),
        "platform": "微博",
        "event": "",
        "title": title,
        "url": url,
        "links": ";".join(links),
        "_dt": dt,
    }


def load_cache(uid: str) -> dict[str, dict]:
    path = CACHE_DIR / f"{uid}.jsonl"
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


def save_cache(uid: str, cache: dict[str, dict]) -> Path:
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{uid}.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for item in cache.values():
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return path


def crawl(uid: str, args, fetcher, cache: dict[str, dict]) -> list[dict]:
    """翻页抓取，把 mblog 写进 cache，返回全部 mblog。"""
    pages = None
    if args.fixture:
        pages = [json.loads(Path(args.fixture).read_text(encoding="utf-8-sig"))]

    total_pages = args.max_pages
    page = 1
    added = 0
    while page <= total_pages:
        if pages is not None:
            if page > len(pages):
                break
            payload = pages[page - 1]
        else:
            payload = fetcher.fetch(page)

        if payload.get("ok") != 1:
            msg = str(payload.get("msg") or "")
            if page == 1:
                raise SystemExit(f"接口返回失败：{msg or payload}")
            print(f"第 {page} 页无更多数据（{msg or 'ok!=1'}），停止翻页")
            break

        data = payload.get("data") or {}
        info = data.get("cardlistInfo") or {}
        if info.get("total"):
            total_pages = min(total_pages, -(-int(info["total"]) // PAGE_SIZE) + 1)

        mblogs: list[dict] = []
        collect_mblogs(data, mblogs)
        fresh = [m for m in mblogs if str(m.get("id")) not in cache]
        for m in fresh:
            cache[str(m["id"])] = m
        added += len(fresh)
        print(f"第 {page}/{total_pages} 页：{len(mblogs)} 条，新增 {len(fresh)}（累计 {len(cache)}）")

        if not mblogs:
            break
        if args.limit and added >= args.limit:
            break
        if page > 1 and not fresh and cache and not args.refresh:
            print("本页没有新微博，增量抓取完成")
            break
        page += 1
        if pages is None and page <= total_pages:
            time.sleep(1.2 + random.random() * 1.8)

    return list(cache.values())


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
    parser = argparse.ArgumentParser(description="按微博 UID 批量导入微博到 records.csv")
    parser.add_argument("--uid", required=True, help="微博 UID（数字），如 7476539366")
    parser.add_argument("--cookie", help="Cookie 字符串，默认读 WEIBO_COOKIE 或 .weibo_cookie")
    parser.add_argument("--since", help="只导入该日期及之后的微博（YYYY-MM-DD）")
    parser.add_argument("--until", help="只导入该日期及之前的微博（YYYY-MM-DD）")
    parser.add_argument("--limit", type=int, default=0, help="最多新增多少条（0 表示不限）")
    parser.add_argument("--max-pages", type=int, default=200, help="最多翻多少页")
    parser.add_argument(
        "--default-type",
        default="",
        choices=[""] + TYPES,
        help="强制指定 type，默认按内容自动判断",
    )
    parser.add_argument(
        "--engine",
        default="browser",
        choices=["browser", "http"],
        help="browser=真实 Chromium（默认，能过反爬）；http=直接请求（多数情况 432）",
    )
    parser.add_argument("--headed", action="store_true", help="显示浏览器窗口（调试用）")
    parser.add_argument(
        "--login",
        nargs="?",
        type=int,
        const=300,
        default=0,
        help="弹出浏览器扫码登录一次，之后自动保存登录态（默认最多等 300 秒）",
    )
    parser.add_argument("--fixture", help="用本地 JSON 代替网络请求（测试用）")
    parser.add_argument("--refresh", action="store_true", help="忽略缓存，全量重抓")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写入 CSV")
    parser.add_argument("--csv", default=str(CSV_PATH), help="目标 CSV，默认 data/records.csv")
    args = parser.parse_args()

    uid = str(args.uid).strip()
    if not uid.isdigit():
        raise SystemExit(f"--uid 必须是纯数字：{uid}")

    csv_path = Path(args.csv)
    cache = {} if args.refresh else load_cache(uid)
    if cache:
        print(f"缓存命中 {len(cache)} 条（.weibo_cache/{uid}.jsonl）")

    if args.fixture:
        posts = crawl(uid, args, None, cache)
    else:
        if args.cookie:
            cookie = parse_cookie(args.cookie)
        elif args.login:
            cookie = load_cookie(None) if COOKIE_FILE.exists() else {}
        else:
            cookie = load_cookie(None)
        fetcher = make_fetcher(args, uid, cookie)
        try:
            posts = crawl(uid, args, fetcher, cache)
        finally:
            fetcher.close()

    since = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=TZ) if args.since else None
    until = datetime.strptime(args.until, "%Y-%m-%d").replace(tzinfo=TZ) if args.until else None

    existing, fieldnames = read_csv(csv_path)
    seen = {str(r.get("id", "")).strip() for r in existing} | {
        str(r.get("url", "")).strip() for r in existing
    }
    by_mid = {
        m.group(1): i
        for i, row in enumerate(existing)
        if (m := re.search(r"weibo\.com/\d+/(\d{10,})", str(row.get("url") or "")))
    }

    new_rows: list[dict] = []
    replaced = 0
    for mblog in posts:
        row = build_row(mblog, uid, args.default_type)
        if not row:
            continue
        if since and row["_dt"] < since:
            continue
        if until and row["_dt"] > until + timedelta(days=1):
            continue
        mid = str(mblog.get("id"))
        if mid in by_mid and str(existing[by_mid[mid]].get("id", "")).startswith("SAMPLE-"):
            existing[by_mid[mid]] = {k: row.get(k, "") for k in fieldnames}
            seen.add(row["id"])
            seen.add(row["url"])
            replaced += 1
            continue
        if row["id"] in seen or row["url"] in seen or mid in by_mid:
            continue
        seen.add(row["id"])
        seen.add(row["url"])
        new_rows.append(row)

    if replaced:
        print(f"覆盖占位样例 {replaced} 条")

    new_rows.sort(key=lambda r: r["_dt"])
    if args.limit:
        new_rows = new_rows[: args.limit]

    print(f"\n待写入 {len(new_rows)} 条（CSV 已有 {len(existing)} 条）")
    for row in new_rows[:10]:
        print(f"  {row['date']} [{row['type']}] {row['title'][:38]}  {row['url']}")
    if len(new_rows) > 10:
        print(f"  …… 其余 {len(new_rows) - 10} 条略")

    if not new_rows:
        print("没有新微博需要写入。")
        return 0
    if args.dry_run:
        print("\n--dry-run：未写入。确认无误后去掉该参数重跑。")
        return 0

    if not args.fixture:
        path = save_cache(uid, cache)
        print(f"缓存已更新：{path.relative_to(ROOT)}（{len(cache)} 条）")

    merged = existing + [{k: row.get(k, "") for k in fieldnames} for row in new_rows]
    for i, row in enumerate(merged, start=1):
        row.setdefault("id", "")
        if not str(row.get("id") or "").strip():
            row["id"] = f"rec-{i:04d}"
    write_csv(csv_path, merged, fieldnames)
    print(f"\n已写入 {csv_path}，共 {len(merged)} 条")
    print('下一步：python tools/csv_to_records.py （或 .\\publish.ps1 "补充微博历史"）')

    if warnings:
        print(f"\n{len(warnings)} 条提示：")
        for msg in warnings:
            print("  - " + msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
