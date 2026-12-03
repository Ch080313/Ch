"""RSS 2.0 / Atom 1.0 生成：给外部阅读器与「RSS 订阅」按钮用。

为什么手写而不是引 feedgen：只要两种格式、字段固定，手写一百多行即可，
且本机装不了第三方包；更重要的是 **XML 转义与 CDATA 边界必须自己兜住**，
否则标题里一个 `&` 就能让整份 feed 解析失败。

约定：
- 站点地址写死 `https://nicheknow.cn`（对外正式域名），条目链接为 `/item/{id}`；
- 时间一律带 `+08:00`（RSS 用 RFC 822，Atom 用 ISO 8601）；
- 空结果返回**合法的空 channel/feed**（200），而不是 404——阅读器对 404 的处理很不友好。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

SITE_URL = "https://nicheknow.cn"
SITE_TITLE = "泥车知道"
SITE_DESC = "东南大学信息聚合：讲座、活动、通知，一站搜到"
ATOM_NS = "http://www.w3.org/2005/Atom"
TZ = timezone(timedelta(hours=8))

# XML 1.0 不允许出现的控制字符（\t \n \r 除外），不清掉会让解析器直接报错
_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def clean(value: Any) -> str:
    return _ILLEGAL.sub("", "" if value is None else str(value)).strip()


def xml(value: Any) -> str:
    """文本节点转义（& < > 以及属性里必须的引号由 attr 处理）。"""
    return clean(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(value: Any) -> str:
    return xml(value).replace('"', "&quot;")


def cdata(value: Any) -> str:
    """CDATA 段；内容里的 `]]>` 会被拆开，避免提前结束。"""
    return "<![CDATA[" + clean(value).replace("]]>", "]]]]><![CDATA[>") + "]]>"


def as_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=TZ)
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=TZ)


def rfc822(value: Any) -> str:
    """RSS 2.0 的 pubDate 格式：Wed, 03 Dec 2026 19:00:00 +0800。"""
    dt = as_dt(value) or datetime.now(TZ)
    return dt.astimezone(TZ).strftime("%a, %d %b %Y %H:%M:%S %z")


def iso8601(value: Any) -> str:
    """Atom 的 updated 格式：2026-12-03T19:00:00+08:00。"""
    dt = as_dt(value) or datetime.now(TZ)
    return dt.astimezone(TZ).isoformat(timespec="seconds")


def item_link(item_id: str) -> str:
    return f"{SITE_URL}/item/{item_id}"


def _item_lines(item: Mapping[str, Any], *, category_names: Mapping[str, str], campus_names: Mapping[str, str]) -> list[str]:
    item_id = clean(item.get("id"))
    title = clean(item.get("title"))
    summary = clean(item.get("summary"))
    category = clean(item.get("category"))
    campus = clean(item.get("campus"))
    venue = clean(item.get("venue"))
    organizer = clean(item.get("organizer"))
    source_name = clean(item.get("source_name"))
    starts_at = item.get("starts_at")
    published_at = item.get("published_at") or item.get("updated_at")

    meta: list[str] = []
    if starts_at:
        meta.append(f"时间：{iso8601(starts_at)}")
    if category:
        meta.append(f"分类：{category_names.get(category, category)}")
    if campus:
        meta.append(f"校区：{campus_names.get(campus, campus)}")
    if venue:
        meta.append(f"地点：{venue}")
    if organizer:
        meta.append(f"主办：{organizer}")
    if item.get("need_signup"):
        meta.append("需要报名")
    if source_name:
        meta.append(f"来源：{source_name}")
    description = "\n\n".join(part for part in (summary, " · ".join(meta)) if part)

    lines = [
        "    <item>",
        f"      <title>{xml(title)}</title>",
        f"      <link>{xml(item_link(item_id))}</link>",
        f'      <guid isPermaLink="true">{xml(item_link(item_id))}</guid>',
        f"      <pubDate>{rfc822(starts_at or published_at)}</pubDate>",
        f"      <description>{cdata(description)}</description>",
    ]
    if category:
        lines.append(f"      <category>{xml(category_names.get(category, category))}</category>")
    lines.append("    </item>")
    return lines


def rss(
    items: Iterable[Mapping[str, Any]],
    *,
    title: str,
    link: str,
    self_url: str,
    description: str = SITE_DESC,
    category_names: Mapping[str, str] | None = None,
    campus_names: Mapping[str, str] | None = None,
    now: Any = None,
) -> str:
    """生成 RSS 2.0 文档（含 atom:link self 约定，便于阅读器识别）。"""
    cats = category_names or {}
    camps = campus_names or {}
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<rss version="2.0" xmlns:atom="{ATOM_NS}">',
        "  <channel>",
        f"    <title>{xml(title)}</title>",
        f"    <link>{xml(link)}</link>",
        f"    <description>{xml(description)}</description>",
        "    <language>zh-cn</language>",
        f"    <lastBuildDate>{rfc822(now)}</lastBuildDate>",
        "    <generator>nicheknow</generator>",
        f'    <atom:link href="{attr(self_url)}" rel="self" type="application/rss+xml" />',
    ]
    for item in items:
        lines.extend(_item_lines(item, category_names=cats, campus_names=camps))
    lines += ["  </channel>", "</rss>", ""]
    return "\n".join(lines)


def _entry_lines(item: Mapping[str, Any], *, category_names: Mapping[str, str], campus_names: Mapping[str, str]) -> list[str]:
    item_id = clean(item.get("id"))
    title = clean(item.get("title"))
    summary = clean(item.get("summary"))
    category = clean(item.get("category"))
    campus = clean(item.get("campus"))
    venue = clean(item.get("venue"))
    starts_at = item.get("starts_at")
    published_at = item.get("published_at") or item.get("updated_at")
    updated = starts_at or published_at

    meta: list[str] = []
    if starts_at:
        meta.append(f"时间：{iso8601(starts_at)}")
    if campus:
        meta.append(f"校区：{campus_names.get(campus, campus)}")
    if venue:
        meta.append(f"地点：{venue}")
    if item.get("need_signup"):
        meta.append("需要报名")
    content = "\n\n".join(part for part in (summary, " · ".join(meta)) if part)

    lines = [
        "  <entry>",
        f"    <title>{xml(title)}</title>",
        f'    <link rel="alternate" type="text/html" href="{attr(item_link(item_id))}" />',
        f"    <id>tag:nicheknow.cn,2026:item/{xml(item_id)}</id>",
        f"    <updated>{iso8601(updated)}</updated>",
        f'    <summary type="html">{cdata(content)}</summary>',
    ]
    if category:
        lines.append(f'    <category term="{attr(category)}" label="{attr(category_names.get(category, category))}" />')
    lines.append("  </entry>")
    return lines


def atom(
    items: Iterable[Mapping[str, Any]],
    *,
    title: str,
    link: str,
    self_url: str,
    description: str = SITE_DESC,
    category_names: Mapping[str, str] | None = None,
    campus_names: Mapping[str, str] | None = None,
    now: Any = None,
) -> str:
    """生成 Atom 1.0 文档。"""
    cats = category_names or {}
    camps = campus_names or {}
    stamp = iso8601(now)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<feed xmlns="{ATOM_NS}">',
        f"  <title>{xml(title)}</title>",
        f"  <subtitle>{xml(description)}</subtitle>",
        f'  <link rel="alternate" type="text/html" href="{attr(link)}" />',
        f'  <link rel="self" type="application/atom+xml" href="{attr(self_url)}" />',
        "  <id>tag:nicheknow.cn,2026:feed</id>",
        f"  <updated>{stamp}</updated>",
        "  <author><name>泥车知道</name></author>",
    ]
    for item in items:
        lines.extend(_entry_lines(item, category_names=cats, campus_names=camps))
    lines += ["</feed>", ""]
    return "\n".join(lines)
