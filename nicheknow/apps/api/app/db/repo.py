"""仓库层：数据库优先，任何异常都回落演示数据。

对外只暴露 async 函数，签名与 services.search 的骨架实现保持一致，
路由层只依赖这里；将来换成 Meilisearch 召回时，也只需要替换本文件内部实现。
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .. import mock

TZ = timezone(timedelta(hours=8))
from ..schemas import CampusSlug, Category, CategorySlug, Item, SearchResult
from ..services import search as memory_search
from . import sql
from .seed_data import ITEM_SOURCE
from .seed_data import CATEGORIES_RAW

logger = logging.getLogger(__name__)

_DB_WARNED = False


def _warn_once(exc: Exception) -> None:
    global _DB_WARNED
    if not _DB_WARNED:
        logger.warning("数据库不可用，已回落演示数据：%s", exc)
        _DB_WARNED = True


def _dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _tags(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return [part for part in str(value).split(",") if part]


def _source_id(row: Mapping[str, Any]) -> str:
    """来源 id 可能缺席（旧行/内存字典），缺席时不影响 Item 构建。"""
    try:
        return str(row["source_id"] or "")
    except (KeyError, IndexError):
        return ""


def row_to_item(row: Mapping[str, Any]) -> Item:
    return Item(
        id=row["id"],
        title=row["title"],
        kind=row["kind"],
        category=row["category"],
        summary=row["summary"] or "",
        organizer=row["organizer"] or "",
        venue=row["venue"] or "",
        campus=row["campus"] or "other",
        starts_at=_dt(row["starts_at"]),
        ends_at=_dt(row["ends_at"]),
        published_at=_dt(row["published_at"]) or datetime(2026, 12, 1),
        need_signup=bool(row["need_signup"]),
        signup_url=row["signup_url"],
        source_name=row["source_name"] or "",
        source_url=row["source_url"] or "",
        source_id=_source_id(row),
        is_official=bool(row["is_official"]),
        tags=_tags(row["tags"]),
    )


async def _fetch(
    session: AsyncSession | None, statement: tuple[str, dict[str, object]]
) -> list[Mapping[str, Any]] | None:
    """执行查询；无会话或出错时返回 None，由调用方回落。"""
    if session is None:
        return None
    query, params = statement
    try:
        result = await session.execute(text(query), params)
        return list(result.mappings().all())
    except Exception as exc:  # noqa: BLE001 - 数据库故障不应让前台 500
        _warn_once(exc)
        return None


async def list_items(
    session: AsyncSession | None,
    *,
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    kind: str | None = None,
    source: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> SearchResult:
    offset = max(0, (page - 1) * page_size)
    rows = await _fetch(
        session,
        sql.list_items(
            category=category,
            campus=campus,
            need_signup=need_signup,
            kind=kind,
            source_id=source,
            limit=page_size,
            offset=offset,
        ),
    )
    if rows is None:
        return _mock_list(
            category=category,
            campus=campus,
            need_signup=need_signup,
            kind=kind,
            source=source,
            page=page,
            page_size=page_size,
        )

    counted = await _fetch(
        session,
        sql.count_items(
            category=category,
            campus=campus,
            need_signup=need_signup,
            kind=kind,
            source_id=source,
        ),
    )
    total = int(counted[0]["total"]) if counted else len(rows)
    return SearchResult(
        items=[row_to_item(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        took_ms=0,
    )


async def search(
    session: AsyncSession | None,
    *,
    q: str = "",
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    page: int = 1,
    page_size: int = 10,
) -> SearchResult:
    if not q.strip():
        return await list_items(
            session,
            category=category,
            campus=campus,
            need_signup=need_signup,
            page=page,
            page_size=page_size,
        )

    offset = max(0, (page - 1) * page_size)
    rows = await _fetch(
        session,
        sql.list_items(
            q=q,
            category=category,
            campus=campus,
            need_signup=need_signup,
            limit=page_size,
            offset=offset,
        ),
    )
    if rows is None:
        return memory_search.search_items(
            q=q, category=category, campus=campus, need_signup=need_signup,
            page=page, page_size=page_size,
        )

    counted = await _fetch(
        session,
        sql.count_items(q=q, category=category, campus=campus, need_signup=need_signup),
    )
    total = int(counted[0]["total"]) if counted else len(rows)
    return SearchResult(
        items=[row_to_item(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        took_ms=0,
    )


async def get_item(session: AsyncSession | None, item_id: str) -> Item | None:
    rows = await _fetch(session, sql.get_item(item_id))
    if rows is None:
        return next((i for i in mock.ITEMS if i.id == item_id), None)
    return row_to_item(rows[0]) if rows else None


def _week_ago(now: datetime | None = None) -> str:
    moment = now or datetime.now(TZ)
    return (moment - timedelta(days=7)).isoformat(timespec="seconds")


async def list_categories(session: AsyncSession | None, *, now: datetime | None = None) -> list[Category]:
    since = _week_ago(now)
    rows = await _fetch(session, sql.category_counts(since))
    fresh: dict[str, int] = {}
    if rows is None:
        counts: dict[str, int] = {}
        for item in mock.ITEMS:
            counts[item.category] = counts.get(item.category, 0) + 1
            if (item.published_at or "") >= since:
                fresh[item.category] = fresh.get(item.category, 0) + 1
    else:
        counts = {str(r["category"]): int(r["total"]) for r in rows}
        fresh = {str(r["category"]): int(r["fresh"] or 0) for r in rows}

    return [
        Category(
            slug=str(cat["slug"]),  # type: ignore[arg-type]
            name=str(cat["name"]),
            kind=str(cat["kind"]),  # type: ignore[arg-type]
            desc=str(cat["desc"]),
            count=counts.get(str(cat["slug"]), 0),
            new_this_week=fresh.get(str(cat["slug"]), 0),
        )
        for cat in CATEGORIES_RAW
    ]


async def calendar(session: AsyncSession | None, start_date: str, end_date: str) -> list[dict[str, Any]]:
    """日历：返回某日期区间内的场次（一个条目可有多次发生）。"""
    rows = await _fetch(session, sql.events_between(start_date, end_date))
    if rows is None:
        return _mock_calendar(start_date, end_date)
    return [
        {
            "id": r["id"],
            "item_id": r["item_id"],
            "date": str(r["occur_date"]),
            "start_at": _dt(r["start_at"]),
            "end_at": _dt(r["end_at"]),
            "title": r["title"],
            "category": r["category"],
            "venue": r["venue"],
            "campus": r["campus"],
            "need_signup": bool(r["need_signup"]),
            "organizer": r["organizer"],
        }
        for r in rows
    ]


async def recent(session: AsyncSession | None, limit: int = 6) -> list[Item]:
    rows = await _fetch(session, sql.recent_items(limit))
    if rows is None:
        return list(memory_search.recent(limit))
    return [row_to_item(r) for r in rows]


# ---- 召回池（供 app/search 的混合检索重排） ----


async def pool(session: AsyncSession | None, limit: int = 2000) -> list[Item]:
    rows = await _fetch(session, sql.item_pool(limit))
    if rows is None:
        return list(mock.ITEMS)
    return [row_to_item(r) for r in rows]


# ---- 回落实现（复用内存检索，保证无数据库时行为一致） ----


def _mock_list(
    *,
    category: CategorySlug | None,
    campus: CampusSlug | None,
    need_signup: bool | None,
    kind: str | None,
    source: str | None,
    page: int,
    page_size: int,
) -> SearchResult:
    rows = memory_search.filter_items(
        category=category, campus=campus, need_signup=need_signup, kind=kind
    )
    if source:
        allowed = {item_id for item_id, src in ITEM_SOURCE.items() if src == source}
        rows = [item for item in rows if item.id in allowed]
    rows.sort(key=lambda i: (i.starts_at or i.published_at).isoformat(), reverse=True)
    start = max(0, (page - 1) * page_size)
    return SearchResult(
        items=rows[start : start + page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
        took_ms=0,
    )


def _mock_calendar(start_date: str, end_date: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in mock.ITEMS:
        if item.kind != "event" or not item.starts_at:
            continue
        day = item.starts_at.date().isoformat()
        if start_date <= day <= end_date:
            rows.append(
                {
                    "id": f"occ-{item.id}",
                    "item_id": item.id,
                    "date": day,
                    "start_at": item.starts_at,
                    "end_at": item.ends_at,
                    "title": item.title,
                    "category": item.category,
                    "venue": item.venue,
                    "campus": item.campus,
                    "need_signup": item.need_signup,
                    "organizer": item.organizer,
                }
            )
    rows.sort(key=lambda r: (r["date"], r["start_at"] or ""))
    return rows
