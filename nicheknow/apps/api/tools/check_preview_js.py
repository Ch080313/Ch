"""抽取 preview/index.html 里的内联脚本，做语法与结构检查。"""

from __future__ import annotations

import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # nicheknow/
HTML = ROOT / "preview" / "index.html"
NODE = Path(r"D:\Users\Lenovo\Desktop\新建文件夹\resources\runtime\primary-runtime\dependencies\node\bin\node.exe")


class Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.in_script = False
        self.buf: list[str] = []
        self.scripts: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self.in_script = True
            self.buf = []
        for key, value in attrs:
            if key == "id" and value:
                self.ids.add(value)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self.in_script:
            self.scripts.append("".join(self.buf))
            self.in_script = False

    def handle_data(self, data: str) -> None:
        if self.in_script:
            self.buf.append(data)

    # HTMLParser 默认把 <meta /> 当开始标签，这里显式忽略自闭合
    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        return


def main() -> int:
    text = HTML.read_text(encoding="utf-8")
    parser = Collector()
    parser.feed(text)
    js = "\n".join(parser.scripts)
    out = HERE / "_inline_check.js"
    out.write_text(js, encoding="utf-8")
    print(f"内联脚本 {len(parser.scripts)} 段 / {len(js)} 字符")

    result = subprocess.run([str(NODE), "--check", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("node --check:", "OK" if result.returncode == 0 else result.stderr[-800:])

    expect = [
        "mine-guides",
        "openGuide",
        "guide-fav-btn",
        "toggleGuideFav",
        "guides",
        "guide-list",
        "guide-count",
        "guide-q",
        "runGuideSearch",
        "paintGuides",
        "sort-row", "data-nav", "setActiveNav", "renderCalendar", "cal-grid", "shiftCal", "cal-title", "renderUpdates", "update-list",
        "renderStats", "stat-grid",
        "setSort",
        "toggleDetail",
        "relatedItems",
        "guide-hints",
        "week-fact",
        "renderGuideHints",
        "pickGuides",
        "focusGuide",
        "toggleGuide",
        "guideHtml",
        "toggleMaterial",
        "guide-card-more",
        "nav-toggle",
        "toggleNav",
        "signup-row",
        "guide-sort-row",
        "setGuideSort",
        "guideMinutes",
        "setSignup",
        "signupOk",
        "siblingGuides",
        "guide-siblings",
        "campus-grid",
        "setCampusIndex",
        "renderCampus",
    ]
    missing = [name for name in expect if name not in text]
    print("缺失:", missing or "无")

    standalone = ROOT / "preview" / "index-standalone.html"
    standalone_text = standalone.read_text(encoding="utf-8") if standalone.exists() else ""
    standalone_ok = bool(standalone_text) and all(
        key in standalone_text
        for key in ("runGuideSearch", "sort-row", "toggleDetail", "related-inline", "cal-grid", "stat-grid", "guide-hints", "week-fact", "guide-campus-row", "matchCampus", "campus-grid", "setCampusIndex")
    )
    print("单文件版包含指南/排序/详情:", standalone_ok)

    return 0 if result.returncode == 0 and not missing and standalone_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
