"""真实官网适配器：把来源网站列表页解析成 `RawDoc`。

实现方式是**声明式**的：每个来源只描述「列表项长什么样、链接在哪、日期在哪」，
解析器用一套通用的 `html.parser` 状态机。这样新增来源是加一条 `Spec`，而不是复制一份解析代码。

已登记来源：

- `seu_jwc` 教务处首页：`li.msg-text-item` → `div.msg-text-title a[title]`，日期 `span.msg-text-date`；
- `seu_lib` 图书馆首页：`li.list-item` → `a.name[title]`，日期 `span.time`（`MM-DD`，年份按当年推断）；
- `seu_arch` 建筑学院：`li.news` → `div.news_title`，日期 `div.news_time`（`YYYY.MM.DD`）；
- `seu_radio` 信息学院：`li.news1` → `div.news_title1 a[title]`，日期 `div.news_time`（`MM-DD`）；
- `seu_civil` 土木学院：`li.news` → `div.news_title a[title]`，日期 `div.news_time`（`YYYY.MM.DD`）。

约束（与 `app/ingest/policy.py` 一致）：只收官网链接；公众号 / 微博 / 小红书等平台的条目在
`collect()` 里被 `policy.check_url` 拒绝并记入 `rejected`，不会静默丢弃。
"""

from __future__ import annotations

import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any

from . import normalize, policy
from .pipeline import RawDoc

UA = "Mozilla/5.0 (compatible; nicheknow-bot/0.1; +https://nicheknow.cn/about)"
DELAY = 0.8
TZ = timezone(timedelta(hours=8))
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日", "%m-%d", "%m/%d")


def fetch_html(url: str, *, timeout: float = 20.0, retries: int = 2) -> str:
    """抓一个页面，失败重试；返回解码后的 HTML（charset 缺失时按 utf-8）。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"}
        )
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


@dataclass(frozen=True, slots=True)
class Spec:
    """一个来源的列表页特征。"""

    source_id: str
    name: str
    list_url: str
    item_class: str = ""
    item_tag: str = "li"
    link_tag: str = "a"
    link_class: str = ""
    link_parent_class: str = ""  # 链接必须在这个 class 的容器内（避开分类入口）
    date_tag: str = "span"
    date_class: str = ""
    title_attr: str = "title"
    title_class: str = ""  # 标题挂在这个 class 的容器里（有些站点标题不是 a[title]）


SPECS: dict[str, Spec] = {
    "seu_jwc": Spec(
        source_id="seu_jwc",
        name="东南大学教务处",
        list_url="https://jwc.seu.edu.cn/",
        item_class="msg-text-item",
        link_parent_class="msg-text-title",
        date_class="msg-text-date",
    ),
    "seu_lib": Spec(
        source_id="seu_lib",
        name="东南大学图书馆",
        list_url="https://lib.seu.edu.cn/",
        item_class="list-item",
        link_class="name",
        date_class="time",
    ),
    "seu_radio": Spec(
        source_id="seu_radio",
        name="东南大学信息科学与工程学院",
        list_url="https://radio.seu.edu.cn/",
        item_class="news1",
        title_class="news_title1",
        date_class="news_time",
        date_tag="div",
    ),
    "seu_civil": Spec(
        source_id="seu_civil",
        name="东南大学土木工程学院",
        list_url="https://civil.seu.edu.cn/",
        item_class="news",
        title_class="news_title",
        date_class="news_time",
        date_tag="div",
    ),
    "seu_physics": Spec(
        source_id="seu_physics",
        name="东南大学物理学院",
        list_url="https://physics.seu.edu.cn/",
        item_class="news",
        title_class="news_title",
        date_class="news_meta",
        date_tag="span",
    ),
    "seu_cs": Spec(
        source_id="seu_cs",
        name="东南大学计算机科学与工程学院",
        list_url="https://cs.seu.edu.cn/",
        item_class="news",
        title_class="news_title",
        date_class="news_meta",
        date_tag="div",
    ),
    "seu_arch": Spec(
        source_id="seu_arch",
        name="东南大学建筑学院",
        list_url="https://arch.seu.edu.cn/",
        item_class="news",
        title_class="news_title",
        date_class="news_time",
        date_tag="div",
    ),
}


def parse_date(text: str, *, now: datetime | None = None) -> datetime | None:
    """解析 `2026-12-02` / `12-02` 这类日期；只有月日时按「不晚于今天」推断年份。"""
    value = text.strip()
    if not value:
        return None
    now = now or datetime.now(TZ)
    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(value, fmt)
        except ValueError:
            continue
        if fmt in ("%m-%d", "%m/%d"):
            year = now.year
            if parsed.month > now.month:  # 12 月看到「01-05」是明年的
                year -= 1
            return parsed.replace(year=year, tzinfo=TZ)
        return parsed.replace(tzinfo=TZ)
    # 兜底：文本里带 2026-12-02 但前后有杂字
    found = re.search(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", value)
    if found:
        return datetime(int(found.group(1)), int(found.group(2)), int(found.group(3)), tzinfo=TZ)
    return None


class _ListParser(HTMLParser):
    def __init__(self, spec: Spec) -> None:
        super().__init__(convert_charrefs=True)
        self.spec = spec
        self.items: list[dict[str, str]] = []
        self._current: dict[str, str] | None = None
        self._in_parent = False
        self._in_date = False
        self._in_title = False

    def _matches(self, tag: str, attr: dict[str, str], *, want_tag: str, want_class: str) -> bool:
        return tag == want_tag and (not want_class or want_class in attr.get("class", ""))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: (value or "") for key, value in attrs}
        spec = self.spec

        if self._current is None:
            if self._matches(tag, attr, want_tag=spec.item_tag, want_class=spec.item_class):
                self._current = {}
                self._in_title = False
                self._in_date = False
            return

        if tag == "a" and self._current.get("url"):
            return
        if tag == "a" and (not spec.link_parent_class or self._in_parent):
            if not spec.link_class or spec.link_class in attr.get("class", ""):
                href = attr.get("href", "").strip()
                if href:
                    self._current["url"] = href
                    self._current.setdefault("title_attr", attr.get(spec.title_attr, "").strip())
                    return
        if (
            spec.link_parent_class
            and tag in ("div", "span", "li")
            and spec.link_parent_class in attr.get("class", "")
        ):
            self._in_parent = True
            return
        if (
            spec.title_class
            and spec.title_class in attr.get("class", "")
            and tag in ("div", "span", "h3", "h4", "a")
        ):
            self._in_title = True
            self._current.setdefault("title_text", "")
            return
        if self._matches(tag, attr, want_tag=spec.date_tag, want_class=spec.date_class):
            self._in_date = True
            self._current.setdefault("date", "")

    def handle_endtag(self, tag: str) -> None:
        spec = self.spec
        if tag == spec.date_tag:
            self._in_date = False
        if self._in_title and tag in ("div", "span", "h3", "h4", "a"):
            self._in_title = False
        if self._in_parent and tag in ("div", "span", "li"):
            self._in_parent = False
        if tag == spec.item_tag and self._current is not None:
            if self._current.get("url"):
                self.items.append(self._current)
            self._current = None

    def handle_data(self, data: str) -> None:
        if self._current is None:
            return
        if self._in_title:
            self._current["title_text"] = (self._current.get("title_text", "") + data).strip()
        elif self._in_date:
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


def parse_list(html: str, base_url: str, spec: Spec, *, now: datetime | None = None) -> list[Candidate]:
    parser = _ListParser(spec)
    parser.feed(html)
    parser.close()

    out: list[Candidate] = []
    seen: set[str] = set()
    for row in parser.items:
        href = row.get("url", "").strip()
        # 站点常用「截断的可见文本 + 完整 title 属性」：取更长的一个，避免标题以「...」结尾
        text_title = (row.get("title_text") or "").strip()
        attr_title = (row.get("title_attr") or "").strip()
        title = attr_title if len(attr_title) >= len(text_title) else text_title
        raw_date = (row.get("date") or "").strip()
        if spec.date_class and not raw_date:
            continue  # 配了日期选择器却取不到日期：多半是导航 / 栏目入口
        if raw_date.isdigit():
            continue  # 只抓到「27」这种孤立数字：是卡片里的装饰元素，不是日期
        if not href or not title:
            continue
        if href.lower().endswith("list.htm") or "/list.htm" in href:
            continue  # 分类入口，不是文章
        absolute = urllib.parse.urljoin(base_url, href)
        if not absolute.lower().startswith(("http://", "https://")):
            continue  # javascript: / mailto: / 锚点
        if absolute in seen:
            continue
        seen.add(absolute)
        out.append(
            Candidate(url=absolute, title=title, published_at=parse_date(raw_date, now=now))
        )
    return out


def parse_jwc_list(html: str, base_url: str) -> list[Candidate]:
    """向后兼容的薄封装。"""
    return parse_list(html, base_url, SPECS["seu_jwc"])


def collect(
    source_id: str = "seu_jwc",
    *,
    limit: int = 5,
    fetch_detail: bool = True,
) -> tuple[list[RawDoc], list[tuple[str, str]]]:
    """抓列表 → 策略过滤 → （可选）抓详情，返回 (docs, rejected)。"""
    spec = SPECS.get(source_id)
    if spec is None:
        raise KeyError(f"未登记的来源：{source_id}")

    rejected: list[tuple[str, str]] = []
    try:
        html = fetch_html(spec.list_url)
    except RuntimeError as exc:
        return [], [(spec.list_url, str(exc))]

    docs: list[RawDoc] = []
    for candidate in parse_list(html, spec.list_url, spec):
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
        title = candidate.title
        if detail:
            # 列表页的标题常被模板截成「…」，详情页的标题才是全文
            detail_title = normalize.extract_title(detail)
            if detail_title and (
                title.endswith(("...", "…")) or len(detail_title) > len(title) + 2
            ):
                # 列表页被模板截断时，即便详情标题更「短」（省略号换成正文），也优先用详情的
                title = detail_title
        docs.append(
            RawDoc(
                source_id=source_id,
                url=candidate.url,
                html=detail,
                title=title,
                published_at=candidate.published_at,
            )
        )
    return docs, rejected


def sources() -> dict[str, dict[str, Any]]:
    """适配器登记表，供 CLI / worker 遍历。"""
    return {key: {"name": spec.name, "list_url": spec.list_url} for key, spec in SPECS.items()}
