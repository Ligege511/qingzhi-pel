#!/usr/bin/env python3
"""把 data/records.csv 转换成网站直接读取的 data/records.js。

用法：
    python tools/csv_to_records.py

数据流：
    data/player.json + data/records.csv  ->  data/records.js  ->  index.html

之所以输出 .js 而不是 .json，是为了让 index.html 双击用 file:// 打开也能正常显示
（浏览器会拦截 file:// 下的 fetch），部署到静态托管时同样可用。
"""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from datetime import date as date_cls
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "records.csv"
PLAYER_PATH = ROOT / "data" / "player.json"
OUT_PATH = ROOT / "data" / "records.js"

TYPES = ["赛事", "直播", "社媒发布", "采访", "活动", "其他"]

# 列名别名：中英文都认，删掉某列也不会报错（只影响对应内容）
CANONICAL_COLUMNS = {
    "id": {"id", "编号"},
    "date": {"date", "日期", "时间"},
    "type": {"type", "类型", "分类"},
    "platform": {"platform", "平台", "来源", "渠道"},
    "event": {"event", "赛事", "赛事名称"},
    "title": {"title", "标题", "内容", "名称"},
    "summary": {"summary", "摘要", "简介", "描述", "备注", "内容摘要"},
    "result": {"result", "成绩", "结果", "名次说明"},
    "event_rank": {"event_rank", "赛事名次", "最终名次"},
    "tags": {"tags", "tag", "标签"},
    "importance": {"importance", "重要度", "权重", "优先级"},
    "url": {"url", "链接", "地址", "源链接", "主链接"},
    "links": {"links", "附加链接", "其他链接", "相关链接"},
    "thumbnail": {"thumbnail", "缩略图", "封面", "配图"},
}
REQUIRED_COLUMNS = ("date", "title")

# 平台归一：抖音既是短视频平台也是直播平台，用 type 区分，platform 统一记「抖音」
PLATFORM_ALIASES = {
    "抖音直播": "抖音",
    "抖音短视频": "抖音",
    "douyin": "抖音",
    "新浪微博": "微博",
    "weibo": "微博",
    "red": "小红书",
    "xiaohongshu": "小红书",
    "ins": "Instagram",
    "instagram": "Instagram",
    "ig": "Instagram",
    "kuaishou": "快手",
    "ks": "快手",
    "营地": "和平营地",
    "peacecamp": "和平营地",
    "bilibili": "B站",
    "哔哩哔哩": "B站",
    "pel官方": "PEL 官方",
    "pel 官方": "PEL 官方",
}
DATE_RE = re.compile(r"^(\d{4})[-/.](\d{1,2})(?:[-/.](\d{1,2}))?$")
URL_OK = ("http://", "https://")

DEFAULT_PLAYER = {
    "name": "选手名称",
    "team": "",
    "role": "",
    "bio": "",
    "avatar": "",
}

warnings: list[str] = []

if not sys.stdout.isatty():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def warn(msg: str) -> None:
    warnings.append(msg)


def parse_date(value: str) -> tuple[str, int] | None:
    """返回 (ISO 日期, 排序键)，支持 YYYY-MM-DD / YYYY/MM/DD / YYYY-MM。"""
    raw = (value or "").strip()
    m = DATE_RE.match(raw)
    if not m:
        return None
    year, month = int(m.group(1)), int(m.group(2))
    day = int(m.group(3)) if m.group(3) else 0
    if not 1 <= month <= 12 or not 0 <= day <= 31:
        return None
    iso = f"{year:04d}-{month:02d}" + (f"-{day:02d}" if day else "")
    return iso, year * 10000 + month * 100 + day


def split_tags(value: str) -> list[str]:
    return [p.strip() for p in re.split(r"[;；,，、]", value or "") if p.strip()]


def parse_links(value: str, row_label: str) -> list[dict]:
    links = []
    for part in re.split(r"[;；]", value or ""):
        part = part.strip()
        if not part:
            continue
        if "::" in part:
            name, url = part.split("::", 1)
        elif "|" in part:
            name, url = part.split("|", 1)
        else:
            name, url = "备用链接", part
        name, url = name.strip() or "备用链接", url.strip()
        if not url.startswith(URL_OK):
            warn(f"{row_label}: 附链接不是 http/https，已跳过 -> {url}")
            continue
        links.append({"name": name, "url": url})
    return links


def clean_url(value: str, row_label: str, field: str = "url") -> str:
    url = (value or "").strip()
    if not url:
        return ""
    if not url.startswith(URL_OK):
        warn(f"{row_label}: {field} 不是 http/https，已置空 -> {url}")
        return ""
    return url


def load_player() -> dict:
    player = dict(DEFAULT_PLAYER)
    if not PLAYER_PATH.exists():
        warn(f"未找到 {PLAYER_PATH.name}，使用默认选手信息")
        return player
    try:
        data = json.loads(PLAYER_PATH.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, OSError) as exc:
        warn(f"{PLAYER_PATH.name} 解析失败（{exc}），使用默认选手信息")
        return player
    if isinstance(data, dict):
        player.update({k: v for k, v in data.items() if v is not None})
    return player


def normalize_platform(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    return PLATFORM_ALIASES.get(raw.lower(), raw)


def parse_rank(value: str | None, label: str, field: str) -> int | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        rank = int(raw)
    except ValueError:
        warn(f"{label}: {field}「{raw}」不是整数，已忽略")
        return None
    if rank < 1:
        warn(f"{label}: {field} 应大于 0，已忽略")
        return None
    return rank


def normalize_header(name: str) -> str:
    return (name or "").strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def map_columns(fieldnames: list[str]) -> tuple[dict[str, str], list[str]]:
    """把实际表头映射到标准列名，返回 {标准列: 实际列} 和无法识别的列。"""
    lookup = {
        normalize_header(alias): canon
        for canon, aliases in CANONICAL_COLUMNS.items()
        for alias in aliases
    }
    cols: dict[str, str] = {}
    unknown: list[str] = []
    for raw in fieldnames:
        if not raw or not raw.strip():
            continue
        canon = lookup.get(normalize_header(raw))
        if canon is None:
            unknown.append(raw.strip())
        elif canon not in cols:
            cols[canon] = raw
    return cols, unknown


def load_rows() -> tuple[list[dict], list[str], str]:
    """读取 CSV，兼容 Excel 常见编码（UTF-8 / GBK）。"""
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            with CSV_PATH.open("r", encoding=encoding, newline="") as fh:
                reader = csv.DictReader(fh)
                rows = [row for row in reader]
                return rows, list(reader.fieldnames or []), encoding
        except UnicodeDecodeError as exc:
            last_error = exc
    raise SystemExit(f"无法识别 {CSV_PATH.name} 的编码（{last_error}），请另存为「CSV UTF-8」后重试")


def build_record(row: dict, line_no: int) -> dict | None:
    label = f"第 {line_no} 行"
    parsed = parse_date(row.get("date", ""))
    if not parsed:
        warn(f"{label}: date 缺失或格式不对（需 YYYY-MM-DD），该行已跳过")
        return None
    iso, sort_key = parsed

    title = (row.get("title") or "").strip()
    if not title:
        warn(f"{label}: 缺少 title，该行已跳过")
        return None

    rtype = (row.get("type") or "").strip()
    if rtype not in TYPES:
        warn(f"{label}: type「{rtype}」不在 {TYPES} 中，按「其他」处理")
        rtype = "其他"

    try:
        importance = int((row.get("importance") or "1").strip() or 1)
    except ValueError:
        warn(f"{label}: importance 不是数字，按 1 处理")
        importance = 1
    importance = min(3, max(1, importance))

    url = clean_url(row.get("url", ""), label)
    if not url:
        warn(f"{label}: 没有主链接，卡片将不显示「查看源内容」")

    event = (row.get("event") or "").strip()
    if rtype == TYPES[0] and not event:
        warn(f"{label}: 赛事记录缺少 event（赛事名称），赛事视图里会归入「未归类赛事」")

    event_rank = parse_rank(row.get("event_rank"), label, "event_rank")

    raw_platform = (row.get("platform") or "").strip()
    platform = normalize_platform(raw_platform)
    if platform != raw_platform:
        warn(f"{label}: platform「{raw_platform}」已归并为「{platform}」")

    return {
        "id": (row.get("id") or "").strip() or f"rec-{sort_key}-{line_no}",
        "date": iso,
        "type": rtype,
        "platform": platform,
        "event": event,
        "title": title,
        "summary": (row.get("summary") or "").strip(),
        "result": (row.get("result") or "").strip(),
        "eventRank": event_rank,
        "tags": split_tags(row.get("tags", "")),
        "importance": importance,
        "url": url,
        "links": parse_links(row.get("links", ""), label),
        "thumbnail": clean_url(row.get("thumbnail", ""), label, "thumbnail"),
        "_sort": sort_key,
    }


def main() -> int:
    skip_fonts = "--no-fonts" in sys.argv[1:]

    if not CSV_PATH.exists():
        print(f"找不到 {CSV_PATH}", file=sys.stderr)
        return 1

    player = load_player()
    rows, fieldnames, encoding_used = load_rows()
    if encoding_used != "utf-8-sig":
        warn(f"CSV 不是 UTF-8 编码，已按 {encoding_used} 读取；下次请在 Excel 里另存为「CSV UTF-8」")

    cols, unknown = map_columns(fieldnames)
    if unknown:
        print("未识别的列（会被忽略）: " + "、".join(unknown))

    missing = [c for c in REQUIRED_COLUMNS if c not in cols]
    if missing:
        print(f"CSV 缺少必需列: {missing}", file=sys.stderr)
        print(f"识别到的列: {sorted(cols)}", file=sys.stderr)
        print(f"表头原文: {fieldnames}", file=sys.stderr)
        return 1

    if "url" not in cols:
        warn("没有找到链接列（url / 链接 / 地址），卡片将无法跳转到源内容")
    if "type" not in cols:
        warn("没有找到类型列（type / 类型），所有记录会归为「其他」")
    if "platform" not in cols:
        warn("没有找到平台列（platform / 平台），平台筛选不会显示")

    records: list[dict] = []
    seen: dict[str, int] = {}
    for line_no, row in enumerate(rows, start=2):
        canon = {name: row.get(raw, "") for name, raw in cols.items()}
        rec = build_record(canon, line_no)
        if not rec:
            continue
        if rec["id"] in seen:
            warn(f"第 {line_no} 行: id「{rec['id']}」与第 {seen[rec['id']]} 行重复")
            rec["id"] = f"{rec['id']}-{line_no}"
        seen[rec["id"]] = line_no
        records.append(rec)

    if not records:
        print("没有可用的记录，未生成 records.js", file=sys.stderr)
        return 1

    records.sort(key=lambda r: (r["_sort"], r["title"]), reverse=True)
    for rec in records:
        rec.pop("_sort", None)

    payload = {
        "player": player,
        "meta": {
            "updated": date_cls.today().isoformat(),
            "total": len(records),
            "firstDate": min(r["date"] for r in records),
            "lastDate": max(r["date"] for r in records),
        },
        "records": records,
    }

    body = json.dumps(payload, ensure_ascii=False, indent=2)
    OUT_PATH.write_text(
        "/* 本文件由 tools/csv_to_records.py 生成，请勿手工编辑；\n"
        "   修改 data/records.csv 或 data/player.json 后重新运行脚本即可。 */\n"
        f"window.PEL_DATA = {body};\n",
        encoding="utf-8",
    )

    print(f"已生成 {OUT_PATH.relative_to(ROOT)}")
    print(f"  记录数: {len(records)}")
    print(f"  时间范围: {payload['meta']['firstDate']} ~ {payload['meta']['lastDate']}")
    per_type = {t: sum(1 for r in records if r["type"] == t) for t in TYPES}
    print("  类型分布: " + "，".join(f"{k} {v}" for k, v in per_type.items() if v))
    if warnings:
        print(f"\n警告 {len(warnings)} 条:")
        for msg in warnings:
            print(f"  - {msg}")

    if skip_fonts:
        print("\n已跳过字体子集重建（--no-fonts）")
    else:
        rebuild_fonts()
    return 0


def rebuild_fonts() -> None:
    """数据里可能出现新字，字体子集需要同步重建；失败不影响数据生成。"""
    script = ROOT / "tools" / "build_fonts.py"
    if not script.exists():
        return
    try:
        result = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(ROOT),
        )
    except OSError as exc:
        warn(f"字体重建未能执行：{exc}")
        return
    if result.returncode == 0:
        line = [l for l in (result.stdout or "").splitlines() if "字体合计" in l]
        if line:
            print("\n" + line[0].strip())
    else:
        warn("字体子集重建失败，可手动运行 python tools/build_fonts.py（缺字会回退系统字体）")


if __name__ == "__main__":
    raise SystemExit(main())
