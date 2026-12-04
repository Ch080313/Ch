"""站点地图与爬虫规则（纯标准库，可离线自检）。

为什么不放 Next 的 `app/sitemap.ts`：条目数据在 API 侧，由 API 生成能让
「站点地图」与「搜索结果页」共用同一份数据源，不会出现 sitemap 里有、页面 404 的错位；
同时它可以在本机用 sqlite 直接验证（Next 构建链在本机跑不了）。

约定：
- 站点地址固定 `https://nicheknow.cn`，条目链接 `/item/{id}`；
- `lastmod` 用 `YYYY-MM-DD`（Google 只认到天，带时间反而容易判错）；
- 只收录 `published` 状态的条目（`repo.pool()` 已经过滤），草稿不应被搜索引擎抓走。
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime

from ..db import seed_data
from .rss import SITE_URL, xml

MAX_URLS = 5000


def _value(row: object, name: str) -> object:
    """兼容 pydantic 模型与 dict 两种输入。"""
    if isinstance(row, dict):
        return row.get(name)
    return getattr(row, name, None)


def _lastmod(value: object) -> str:
    """把各种时间表示收敛成 YYYY-MM-DD；解析不了就用今天（不要因为脏数据丢整条）。"""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value:
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            pass
    return date.today().isoformat()


def _url(loc: str, *, lastmod: object = None, changefreq: str = "weekly", priority: str = "0.5") -> str:
    parts = [f"    <loc>{xml(SITE_URL + loc)}</loc>"]
    if lastmod:
        parts.append(f"    <lastmod>{_lastmod(lastmod)}</lastmod>")
    parts.append(f"    <changefreq>{changefreq}</changefreq>")
    parts.append(f"    <priority>{priority}</priority>")
    return "  <url>\n" + "\n".join(parts) + "\n  </url>"


def build_sitemap(
    items: Iterable[object], *, guides: Iterable[object] | None = None, today: object = None
) -> str:
    """items 需要带 `id` 与 `published_at`（pydantic 模型或 dict 均可）。"""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        _url("/", lastmod=today, changefreq="daily", priority="1.0"),
        _url("/search", changefreq="daily", priority="0.8"),
        _url("/calendar", changefreq="daily", priority="0.7"),
        _url("/about", changefreq="monthly", priority="0.3"),
    ]
    for row in seed_data.CATEGORIES_RAW:
        lines.append(_url(f"/category/{row['slug']}", changefreq="daily", priority="0.7"))

    for item in items:
        item_id = _value(item, "id")
        if not item_id:
            continue
        lines.append(
            _url(f"/item/{item_id}", lastmod=_value(item, "published_at"), changefreq="monthly", priority="0.6")
        )

    # 办事指南单独成段：他们是「怎么办」的常青页，权重高于普通条目
    for guide in guides or []:
        slug = _value(guide, "slug")
        if not slug:
            continue
        lines.append(
            _url(
                f"/guides/{slug}",
                lastmod=_value(guide, "updated_at"),
                changefreq="monthly",
                priority="0.7",
            )
        )

    lines += ["</urlset>", ""]
    return "\n".join(lines)


def build_robots(*, allow_admin: bool = False) -> str:
    """robots.txt：不许抓个人向接口与举报表单，其余放开。"""
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /v1/me",
        "Disallow: /v1/me/",
        "Disallow: /report",
        "Disallow: /mine",
    ]
    if not allow_admin:
        lines.append("Disallow: /admin")
    lines += ["", f"Sitemap: {SITE_URL}/v1/sitemap.xml", ""]
    return "\n".join(lines)
