"""日历订阅（.ics）的数据入口：数据库优先，未配置时回落种子数据。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from . import feed_sql, seed_data

if TYPE_CHECKING:  # 仅类型检查时导入：本机没装 SQLAlchemy 也要能跑离线自检
    from sqlalchemy.ext.asyncio import AsyncSession


def _mock_items() -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in seed_data.ITEMS_RAW}


def _row_to_event(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "event_id": row["id"],
        "item_id": row["item_id"],
        "occur_date": row.get("occur_date"),
        "start_at": row.get("start_at"),
        "end_at": row.get("end_at"),
        "title": row.get("title", ""),
        "summary": row.get("summary", ""),
        "category": row.get("category", ""),
        "venue": row.get("venue", ""),
        "campus": row.get("campus", ""),
        "organizer": row.get("organizer", ""),
        "source_url": row.get("source_url", ""),
        "source_name": row.get("source_name", ""),
        "need_signup": bool(row.get("need_signup", 0)),
    }


def _mock_events(
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    category: str | None = None,
    campus: str | None = None,
    keyword: str | None = None,
    item_id: str | None = None,
    start_at_from: str | None = None,
    until: str | None = None,
) -> list[dict[str, Any]]:
    items = _mock_items()
    result: list[dict[str, Any]] = []
    needle = (keyword or "").lower()

    for occurrence in seed_data.EVENTS_RAW:
        item = items.get(occurrence["item_id"])
        if not item:
            continue
        if item_id and occurrence["item_id"] != item_id:
            continue
        if start_date and occurrence["occur_date"] < start_date:
            continue
        if end_date and occurrence["occur_date"] > end_date:
            continue
        if start_at_from and (occurrence.get("start_at") or "") < start_at_from:
            continue
        if until and (occurrence.get("start_at") or "") >= until:
            continue
        if category and item["category"] != category:
            continue
        if campus and item.get("campus") != campus:
            continue
        if needle:
            haystack = " ".join(
                str(item.get(field, "")) for field in ("title", "summary", "tags")
            ).lower()
            if needle not in haystack:
                continue

        merged = dict(occurrence)
        merged.update({key: item.get(key) for key in ("title", "summary", "category", "venue", "campus", "organizer", "source_url", "source_name", "need_signup")})
        result.append(_row_to_event(merged))

    result.sort(key=lambda row: (row["occur_date"] or "", row["start_at"] or ""))
    return result


async def _fetch(session: AsyncSession, statement: tuple[str, dict[str, Any]]) -> list[dict[str, Any]]:
    from sqlalchemy import text

    sql, params = statement
    result = await session.execute(text(sql), params)
    return [dict(row._mapping) for row in result]


async def events(
    session: AsyncSession | None,
    *,
    start_date: str,
    end_date: str,
    category: str | None = None,
    campus: str | None = None,
    keyword: str | None = None,
) -> list[dict[str, Any]]:
    if session is not None:
        try:
            rows = await _fetch(
                session,
                feed_sql.events_in_range(
                    start_date, end_date, category=category, campus=campus, keyword=keyword
                ),
            )
            return [_row_to_event(row) for row in rows]
        except Exception:  # noqa: BLE001 - 数据库不可用时演示模式仍要能导出
            pass
    return _mock_events(
        start_date=start_date, end_date=end_date, category=category, campus=campus, keyword=keyword
    )


async def item_events(
    session: AsyncSession | None, item_id: str
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """返回 (条目, 场次列表)；条目不存在时第一项为 None。"""
    if session is not None:
        try:
            header = await _fetch(session, feed_sql.item_header(item_id))
            rows = await _fetch(session, feed_sql.item_events(item_id))
            item = dict(header[0]) if header else None
            return item, [_row_to_event(row) for row in rows]
        except Exception:  # noqa: BLE001
            pass

    items = _mock_items()
    item = items.get(item_id)
    if not item:
        return None, []
    return {"id": item["id"], "title": item["title"]}, _mock_events(item_id=item_id)


async def upcoming(
    session: AsyncSession | None, start_at: str, until: str
) -> list[dict[str, Any]]:
    if session is not None:
        try:
            rows = await _fetch(session, feed_sql.upcoming_events(start_at, until))
            return [_row_to_event(row) for row in rows]
        except Exception:  # noqa: BLE001
            pass
    return _mock_events(start_at_from=start_at, until=until)
