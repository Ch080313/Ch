"""站点看板：把「有多少、都分布在哪、最近有没有在更新」算成一组只读数字。

纯函数：输入条目/指南/来源行（dict 或 pydantic 均可），输出可直接 JSON 化。
这样数据库与演示种子共用一套口径，自检也能在没有数据库时真跑。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

TZ = timezone(timedelta(hours=8))
WEEK = timedelta(days=7)


def _value(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def _moment(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=TZ)
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=TZ)


def _published(row: Any) -> datetime | None:
    return _moment(_value(row, "published_at"))


def _starts(row: Any) -> datetime | None:
    return _moment(_value(row, "starts_at"))


def build_stats(
    items: Iterable[Any],
    guides: Iterable[Any],
    sources: Iterable[Any],
    *,
    now: datetime | None = None,
    category_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    moment = now or datetime.now(TZ)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=TZ)

    rows = list(items)
    published = [r for r in rows if _value(r, "status", "published") == "published"]
    events = [r for r in published if _value(r, "kind") == "event"]
    notices = [r for r in published if _value(r, "kind") == "notice"]

    week_ago = moment - WEEK
    new_this_week = [r for r in published if (_published(r) or week_ago) >= week_ago]

    upcoming = [
        r
        for r in events
        if (m := _starts(r)) is not None and moment <= m <= moment + WEEK
    ]

    last_ingest = _last_ingest(published)

    by_category: dict[str, int] = {}
    for row in published:
        slug = str(_value(row, "category", ""))
        if slug:
            by_category[slug] = by_category.get(slug, 0) + 1

    names = category_names or {}
    categories = [
        {
            "slug": slug,
            "name": names.get(slug, slug),
            "count": count,
        }
        for slug, count in sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    guide_rows = list(guides)
    source_rows = list(sources)
    active_sources = [s for s in source_rows if _value(s, "is_active", 1) in (1, True, "1")]
    with_items = sum(1 for s in active_sources if int(_value(s, "item_count", 0) or 0) > 0)

    return {
        "generated_at": moment.isoformat(timespec="seconds"),
        "totals": {
            "items": len(published),
            "events": len(events),
            "notices": len(notices),
            "guides": len(guide_rows),
            "sources": len(source_rows),
            "sources_active": len(active_sources),
            "sources_with_items": with_items,
        },
        "this_week": {
            "new_items": len(new_this_week),
            "upcoming_events": len(upcoming),
        },
        "last_ingest": last_ingest,
        "by_category": categories,
        "campus": _campus_split(published),
    }


def _campus_split(rows: list[Any]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for row in rows:
        slug = str(_value(row, "campus", "") or "unknown")
        counts[slug] = counts.get(slug, 0) + 1
    return [
        {"slug": slug, "count": count}
        for slug, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

def _last_ingest(rows: list[Any]) -> dict[str, Any]:
    """数据新鲜度：以已发布条目里最新的 published_at 近似「上次采到新内容」的时间。

    不直接查 crawl_runs 是有意的——演示模式没有运行记录，而条目时间始终存在；
    两个来源给出的值只差一次抓取延迟，作为“数据更新于”足够。
    """
    stamps = [m for row in rows if (m := _published(row)) is not None]
    if not stamps:
        return {"at": "", "label": "还没有数据"}
    latest = max(stamps)
    days = (datetime.now(TZ) - latest).days
    if days <= 0:
        label = "今天有更新"
    elif days == 1:
        label = "昨天更新"
    else:
        label = f"{days} 天前更新"
    return {"at": latest.isoformat(timespec="seconds"), "label": label}
