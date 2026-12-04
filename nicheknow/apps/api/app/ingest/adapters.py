"""真实官网适配器：把来源网站列表页解析成 `RawDoc`。

目前实现了教务处首页（`jwc.seu.edu.cn`）——它是学校信息密度最高、更新最勤的一类来源，
列表结构也最稳定（`li.msg-text-item` + `span.msg-text-date`）。

设计约束（与 `app/ingest/policy.py` 一致）：

- 只抓列表里指向**允许域名**的链接；指向公众号 / 微博等平台的条目直接跳过（不采集个人号）；
- 列表页只给标题与日期，正文要逐条抓详情页，因此默认 `limit=5` 且每条之间 `DELAY` 秒，
  避免对学校服务器造成压力；
- 抓取失败不抛给全局，返回时把失败记在 `Report.rejected` 里，由采集任务写回来源健康度。
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any

from . import policy
from .pipeline import RawDoc

UA = "Mozilla/5.0 (compatible; nicheknow-bot/0.1; +https://nicheknow.cn/about)"
DELAY = 0.8
TZ = timezone(timedelta(hours=8))


def fetch_html(url: str, *, timeout: float = 20.0, retries: int = 2) -> str:
    """抓一个页面，失败重试；返回解码后的 HTML（charset 缺失时按 utf-8）。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read()
                charset = resp.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, "replace")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:  # noqa: PERF203
            last = exc
            if attempt < retries:
                time.sleep(1.0 + attempt)
    raise RuntimeError(f"抓取失败：{url} -> {last}")


class _ListParser(HTMLParser):
    """从教务处首页里抽 `li.msg-text-item` 的链接与日期。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, str]] = []
        self._current: dict[str, str] | None = None
        self._in_title = False
        self._in_date = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: (value or "") for key, value in attrs}
        if tag == "li" and "msg-text-item" in attr.get("class", ""):
            if self._current and self._current.get("url"):
                self.items.append(self._current)
            self._current = {}
            return
        if self._current is None:
            return
        if tag == "div":
            # 只有 msg-text-title 里的 a 才是文章链接；li 里第一个 a 往往是分类（如「教务信息」）
            if "msg-text-title" in attr.get("class", ""):
                self._in_title = True
            return
        if tag == "a" and self._in_title and not self._current.get("url"):
            href = attr.get("href", "")
            title = attr.get("title", "").strip()
            if href:
                self._current["url"] = href
                self._current["title"] = title
        elif tag == "span" and "msg-text-date" in attr.get("class", ""):
            self._in_date = True
            self._current.setdefault("date", "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self._in_date = False
        elif tag == "div":
            self._in_title = False
        elif tag == "li" and self._current is not None:
            if self._current.get("url"):
                self.items.append(self._current)
            self._current = None

    def handle_data(self, data: str) -> None:
        if self._current is not None and self._in_date:
            self._current["date"] = (self._current.get("date", "") + data).strip()

    def close(self) -> None:  # type: ignore[override]
        super().close()
        if self._current and self._current.get("url"):
            self.items.append(self._current)
            self._current = None


@dataclass(slots=True)
class Candidate:
    url: str
    title: str
    published_at: datetime | None


def parse_jwc_list(html: str, base_url: str) -> list[Candidate]:
    parser = _ListParser()
    parser.feed(html)
    parser.close()

    out: list[Candidate] = []
    seen: set[str] = set()
    for row in parser.items:
        href = row.get("url", "").strip()
        title = row.get("title", "").strip()
        if not href or not title:
            continue
        if href.endswith("/list.htm") or "/list.htm" in href:
            continue  # 分类入口，不是文章
        absolute = urllib.parse.urljoin(base_url, href)
        if absolute in seen:
            continue
        seen.add(absolute)
        published = None
        raw_date = row.get("date", "")
        try:
            published = datetime.strptime(raw_date, "%Y-%m-%d").replace(tzinfo=TZ)
        except ValueError:
            published = None
        out.append(Candidate(url=absolute, title=title, published_at=published))
    return out


def collect(
    *,
    list_url: str = "https://jwc.seu.edu.cn/",
    source_id: str = "seu_jwc",
    limit: int = 5,
    fetch_detail: bool = True,
) -> tuple[list[RawDoc], list[tuple[str, str]]]:
    """抓列表 → 过滤 → （可选）抓详情，返回 (docs, rejected)。"""
    rejected: list[tuple[str, str]] = []
    try:
        html = fetch_html(list_url)
    except RuntimeError as exc:
        return [], [(list_url, str(exc))]

    docs: list[RawDoc] = []
    for candidate in parse_jwc_list(html, list_url):
        if len(docs) >= limit:
            break
        reason = policy.check_url(candidate.url)
        if reason:
            rejected.append((candidate.url, reason))
            continue
        detail = ""
        if fetch_detail:
            try:
                detail = fetch_html(candidate.url)
            except RuntimeError as exc:
                rejected.append((candidate.url, str(exc)))
                continue
            time.sleep(DELAY)
        docs.append(
            RawDoc(
                source_id=source_id,
                url=candidate.url,
                html=detail,
                title=candidate.title,
                published_at=candidate.published_at,
            )
        )
    return docs, rejected


def sources() -> dict[str, dict[str, Any]]:
    """适配器登记表，供 CLI / worker 遍历。"""
    return {
        "seu_jwc": {
            "name": "东南大学教务处",
            "list_url": "https://jwc.seu.edu.cn/",
            "parser": "jwc",
        }
    }
