"""生成可双击打开的独立预览页（把 CSS 内联，脱离本地服务器）。

用法：python tools/make_standalone_preview.py
产物：nicheknow/preview/index-standalone.html
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "preview" / "index.html"
CSS = ROOT / "apps" / "web" / "app" / "globals.css"
OUT = ROOT / "preview" / "index-standalone.html"

LINK = '<link rel="stylesheet" href="../apps/web/app/globals.css" />'


def main() -> int:
    html = PREVIEW.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    if LINK not in html:
        raise SystemExit(f"未找到样式引用：{LINK}")
    if "</style>" in css:
        raise SystemExit("CSS 里含 </style>，不能直接内联")
    out = html.replace(LINK, f"<style>\n{css}\n    </style>")
    OUT.write_text(out, encoding="utf-8")
    print(f"写出 {OUT}（{OUT.stat().st_size} 字节，内联 CSS {len(css)} 字符）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
