"""搜索词记录的落库与聚合：无数据库时进内存（演示模式也能看）。"""

from __future__ import annotations

from collections import deque
from typing import Any

from ..services import searchlog as log_svc

INSERT_SQL = """
INSERT INTO search_logs (id, q, hits, zero, origin, created_at)
VALUES (:id, :q, :hits, :zero, :origin, :created_at)
ON CONFLICT (id) DO NOTHING
"""

RECENT_SQL = """
SELECT id, q, hits, zero, origin, created_at
FROM search_logs
WHERE created_at >= :since
ORDER BY created_at DESC
LIMIT :limit
"""

_MEM: deque[dict[str, Any]] = deque(maxlen=500)


def reset_memory() -> None:
    _MEM.clear()


def record(session: Any, raw: str, *, hits: int, origin: str = "web") -> None:
    """记一条；任何异常都不影响搜索本身（日志永远不是主路径）。"""
    if not log_svc.is_loggable(raw):
        return
    row = log_svc.build_row(raw, hits=hits, origin=origin)
    _MEM.appendleft(row)
    if session is None:
        return
    try:
        from sqlalchemy import text  # 延迟导入：本机可能没有 SQLAlchemy

        session.execute(text(INSERT_SQL), row)
    except Exception:  # noqa: BLE001 - 日志失败不应冒泡到接口
        return


async def record_async(session: Any, raw: str, *, hits: int, origin: str = "web") -> None:
    if not log_svc.is_loggable(raw):
        return
    row = log_svc.build_row(raw, hits=hits, origin=origin)
    _MEM.appendleft(row)
    if session is None:
        return
    try:
        from sqlalchemy import text

        await session.execute(text(INSERT_SQL), row)
        await session.commit()
    except Exception:  # noqa: BLE001
        return


def recent(*, limit: int = 500) -> list[dict[str, Any]]:
    return [dict(row) for row in list(_MEM)[:limit]]


async def summary_async(session: Any, *, days: int = log_svc.DEFAULT_DAYS, limit: int = 10) -> dict[str, Any]:
    rows = recent(limit=500)
    if session is not None:
        try:
            from datetime import datetime, timedelta

            from sqlalchemy import text

            since = (datetime.now(log_svc.TZ) - timedelta(days=days)).isoformat(timespec="seconds")
            result = await session.execute(text(RECENT_SQL), {"since": since, "limit": 500})
            fetched = [dict(row._mapping) for row in result.fetchall()]  # noqa: SLF001
            if fetched:
                rows = fetched
        except Exception:  # noqa: BLE001 - 表还没建/驱动不在都退回内存
            rows = recent(limit=500)
    return log_svc.summarize(rows, days=days, limit=limit)


def seed_demo() -> None:
    """演示数据：几条真实形状的搜索词，含零结果。"""
    if _MEM:
        return
    samples = [
        ("讲座", 8),
        ("奖学金", 5),
        ("校车", 0),
        ("补办学生证", 0),
        ("选课", 3),
        ("图书馆", 4),
        ("宿舍报修", 2),
        ("雅思", 0),
        ("社团招新", 6),
        ("成绩单", 2),
    ]
    for term, hits in samples:
        _MEM.appendleft(log_svc.build_row(term, hits=hits))
