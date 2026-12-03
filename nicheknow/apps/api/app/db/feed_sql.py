"""日历订阅（.ics）与订阅提醒用的参数化 SQL。

与 `db/sql.py`、`db/user_sql.py` 同一约定：只返回「字符串 + 参数字典」，
`tools/verify_calendar.py` 可以拿标准库 sqlite3 原样跑。
"""

from __future__ import annotations

from typing import Any

EVENT_COLUMNS = """
    e.id, e.item_id, e.occur_date, e.start_at, e.end_at,
    i.title, i.summary, i.category, i.venue, i.campus, i.organizer,
    i.source_url, i.source_name, i.need_signup
""".strip()


def _stmt(query: str, **params: Any) -> tuple[str, dict[str, Any]]:
    return query, params


def events_in_range(
    start_date: str,
    end_date: str,
    *,
    category: str | None = None,
    campus: str | None = None,
    keyword: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """按日期区间取已发布场次，供日历订阅。"""
    where = [
        "e.occur_date >= :start_date",
        "e.occur_date <= :end_date",
        "i.status = 'published'",
        "e.start_at IS NOT NULL",
    ]
    params: dict[str, Any] = {"start_date": start_date, "end_date": end_date}
    if category:
        where.append("i.category = :category")
        params["category"] = category
    if campus:
        where.append("i.campus = :campus")
        params["campus"] = campus
    if keyword:
        where.append("(lower(i.title) LIKE :kw OR lower(i.summary) LIKE :kw OR lower(i.tags) LIKE :kw)")
        params["kw"] = f"%{keyword.lower()}%"

    sql = f"""
        SELECT {EVENT_COLUMNS}
        FROM events AS e
        JOIN items AS i ON i.id = e.item_id
        WHERE {' AND '.join(where)}
        ORDER BY e.occur_date, e.start_at
    """
    return _stmt(sql.strip(), **params)


def item_events(item_id: str) -> tuple[str, dict[str, Any]]:
    """单条目的全部场次（详情页「加入日历」）。"""
    return _stmt(
        f"""
        SELECT {EVENT_COLUMNS}
        FROM events AS e
        JOIN items AS i ON i.id = e.item_id
        WHERE e.item_id = :item_id AND i.status = 'published' AND e.start_at IS NOT NULL
        ORDER BY e.occur_date, e.start_at
        """.strip(),
        item_id=item_id,
    )


def item_header(item_id: str) -> tuple[str, dict[str, Any]]:
    """条目基本信息（没有场次时用于提示）。"""
    return _stmt(
        "SELECT id, title, category, campus, status FROM items WHERE id = :item_id",
        item_id=item_id,
    )


def upcoming_events(start_at: str, until: str) -> tuple[str, dict[str, Any]]:
    """[start_at, until) 内即将开始的场次，供提醒任务扫描。"""
    return _stmt(
        f"""
        SELECT {EVENT_COLUMNS}
        FROM events AS e
        JOIN items AS i ON i.id = e.item_id
        WHERE i.status = 'published'
          AND e.start_at IS NOT NULL
          AND e.start_at >= :start_at
          AND e.start_at < :until
        ORDER BY e.start_at
        """.strip(),
        start_at=start_at,
        until=until,
    )
