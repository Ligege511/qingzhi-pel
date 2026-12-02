"""部署前给静态资源引用加内容指纹，避免浏览器继续用旧缓存。

GitHub Pages 对 assets 返回 Cache-Control: max-age=600，而文件名固定不变时
浏览器会把旧 CSS/JS 直接拿回来 —— 手机上就会「看不到新设计」。
这里把 index.html 的引用与 fonts.css 内的字体引用改写成 ?v=<内容哈希>，
文件一变 URL 就变，缓存自然失效。

用法：
    python tools/stamp_assets.py _site        # CI 里对发布目录执行
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path


def digest(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:8]


def stamp_fonts(root: Path, log: list[str]) -> None:
    """fonts.css 内部的 url() 相对 fonts.css 所在目录。"""
    css_path = root / "assets" / "fonts.css"
    if not css_path.exists():
        return
    css = css_path.read_text(encoding="utf-8")

    def repl(m: re.Match[str]) -> str:
        rel = m.group(1)
        target = css_path.parent / rel
        if not target.exists():
            return m.group(0)
        version = digest(target)
        log.append(f"  fonts.css → {rel}?v={version}")
        return f'url("{rel}?v={version}")'

    # 先剥掉可能已存在的 ?v=，保证可重复执行
    css = re.sub(r'url\("([^"?#]+)(?:\?v=[0-9a-f]+)?"\)', repl, css)
    css_path.write_text(css, encoding="utf-8")


def stamp_html(root: Path, log: list[str]) -> None:
    index = root / "index.html"
    if not index.exists():
        return
    html = index.read_text(encoding="utf-8")

    def repl(m: re.Match[str]) -> str:
        attr, rel = m.group(1), m.group(2)
        target = root / rel
        if not target.exists():
            return m.group(0)
        version = digest(target)
        log.append(f"  index.html → {rel}?v={version}")
        return f'{attr}="{rel}?v={version}"'

    # 允许已存在 ?v=，保证重复执行时也能按当前内容重新取指纹
    html = re.sub(
        r'(href|src)="((?:assets|data)/[^"?#]+)(?:\?v=[0-9a-f]+)?"',
        repl,
        html,
    )
    index.write_text(html, encoding="utf-8")


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    if not (root / "index.html").exists():
        print(f"找不到 {root / 'index.html'}", file=sys.stderr)
        return 1

    log: list[str] = []
    stamp_fonts(root, log)   # 先固定字体 URL，再给 fonts.css 本身取指纹
    stamp_html(root, log)

    print("已加内容指纹：")
    for line in log:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
