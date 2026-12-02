"""离线夹具：本地 HTML 文件模拟两类真实来源，便于无网络时跑通整条流水线。

`tests/fixtures/lecture.html`  计算机学院讲座页（官网，A 级，应直接发布）
`tests/fixtures/notice.html`   教务处选课通知（官网，A 级，应直接发布）
"""

from __future__ import annotations

from pathlib import Path

from .pipeline import RawDoc

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"

CASES: tuple[tuple[str, str, str], ...] = (
    ("seu_cs", "lecture.html", "https://cs.seu.edu.cn/2026/1203/c1234a567890/page.htm"),
    ("seu_jwc", "notice.html", "https://jwc.seu.edu.cn/2026/1202/c5678a567891/page.htm"),
)


def load_docs() -> list[RawDoc]:
    docs: list[RawDoc] = []
    for source_id, filename, url in CASES:
        path = FIXTURES / filename
        docs.append(RawDoc(source_id=source_id, url=url, html=path.read_text(encoding="utf-8")))
    return docs
