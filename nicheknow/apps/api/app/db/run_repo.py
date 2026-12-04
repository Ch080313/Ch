"""采集运行记录的读写：sqlite / 数据库同一条 SQL，无库时进内存。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from ..services import runs as run_svc

CREATE_RUNS = """
CREATE TABLE IF NOT EXISTS crawl_runs (
    id TEXT PRIMARY KEY,
    source_id TEXT,
    trigger TEXT NOT NULL DEFAULT 'cli',
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    fetched INTEGER NOT NULL DEFAULT 0,
    inserted INTEGER NOT NULL DEFAULT 0,
    duplicates INTEGER NOT NULL DEFAULT 0,
    rejected INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('ok', 'empty', 'failed')),
    error TEXT NOT NULL DEFAULT ''
);
"""

INSERT_RUN = """
INSERT INTO crawl_runs (
    id, source_id, trigger, started_at, finished_at, duration_ms,
    fetched, inserted, duplicates, rejected, status, error
) VALUES (
    :id, :source_id, :trigger, :started_at, :finished_at, :duration_ms,
    :fetched, :inserted, :duplicates, :rejected, :status, :error
)
ON CONFLICT (id) DO NOTHING
"""

LIST_RUNS = """
SELECT id, source_id, trigger, started_at, finished_at, duration_ms,
       fetched, inserted, duplicates, rejected, status, error
FROM crawl_runs
ORDER BY started_at DESC, id DESC
LIMIT :limit
"""

_MEM: list[dict[str, Any]] = []


def build_row(
    *,
    source_id: str,
    trigger: str,
    started_at: str,
    finished_at: str,
    fetched: int,
    inserted: int,
    duplicates: int,
    rejected: int,
    error: str = "",
) -> dict[str, Any]:
    return {
        "id": run_svc.run_id(source_id, started_at),
        "source_id": source_id,
        "trigger": trigger,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_ms": run_svc.duration_ms(started_at, finished_at),
        "fetched": fetched,
        "inserted": inserted,
        "duplicates": duplicates,
        "rejected": rejected,
        "status": run_svc.run_status(fetched=fetched, inserted=inserted, rejected=rejected),
        "error": error,
    }


def record(conn: Any, row: dict[str, Any]) -> None:
    if conn is None:
        _MEM.insert(0, row)
        return
    conn.execute(INSERT_RUN, row)


def list_runs(conn: Any, *, limit: int = 20) -> list[dict[str, Any]]:
    if conn is None:
        return [dict(r) for r in _MEM[:limit]]
    cur = conn.execute(LIST_RUNS, {"limit": limit})
    return [dict(r) for r in cur.fetchall()]


def reset_memory() -> None:
    _MEM.clear()


def seed_demo() -> None:
    """演示模式：三条不同状态的运行记录，方便看后台长什么样。"""
    if _MEM:
        return
    base = datetime(2026, 12, 4, 9, 0, tzinfo=timezone(timedelta(hours=8)))
    demos = [
        ("seu_jwc", 12, 3, 8, 1, ""),
        ("seu_lib", 18, 0, 18, 0, ""),
        ("seu_arch", 0, 0, 0, 1, "抓取超时：arch.seu.edu.cn"),
    ]
    for index, (source_id, fetched, inserted, dup, rejected, error) in enumerate(demos):
        started = base - timedelta(hours=index * 7)
        finished = started + timedelta(seconds=4 + index)
        row = build_row(
            source_id=source_id,
            trigger="timer",
            started_at=started.isoformat(timespec="seconds"),
            finished_at=finished.isoformat(timespec="seconds"),
            fetched=fetched,
            inserted=inserted,
            duplicates=dup,
            rejected=rejected,
            error=error,
        )
        row["status"] = run_svc.FAILED if error else row["status"]
        _MEM.append(row)


def latest_by_source() -> dict[str, dict[str, Any]]:
    """每个来源最近一条运行记录（演示模式用；没有记录的来源不出现）。"""
    seed_demo()
    out: dict[str, dict[str, Any]] = {}
    for row in sorted(_MEM, key=lambda r: str(r.get("started_at") or ""), reverse=True):
        out.setdefault(str(row.get("source_id") or ""), row)
    return out


LIST_RUNS_FOR_SOURCE = """
SELECT id, source_id, trigger, started_at, finished_at, duration_ms,
       fetched, inserted, duplicates, rejected, status, error
FROM crawl_runs
WHERE source_id = :source_id
ORDER BY started_at DESC, id DESC
LIMIT :limit
"""


def list_runs_for(conn: Any, source_id: str, *, limit: int = 5) -> list[dict[str, Any]]:
    """单个来源的最近几次运行（sqlite / 内存同一套字段）。"""
    if conn is None:
        seed_demo()
        rows = [dict(r) for r in _MEM if str(r.get("source_id") or "") == source_id]
        rows.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)
        return rows[:limit]
    cur = conn.execute(LIST_RUNS_FOR_SOURCE, {"source_id": source_id, "limit": limit})
    return [dict(r) for r in cur.fetchall()]


async def list_runs_for_async(session: Any, source_id: str, *, limit: int = 5) -> list[dict[str, Any]]:
    """公开来源页用：优先查库，没有库或表未建时退回演示记录。"""
    if session is None:
        return list_runs_for(None, source_id, limit=limit)
    try:
        from sqlalchemy import text

        result = await session.execute(
            text(LIST_RUNS_FOR_SOURCE), {"source_id": source_id, "limit": limit}
        )
        return [dict(row) for row in result.mappings().all()]
    except Exception:  # noqa: BLE001 - 表还没建好时不该让公开页 500
        return list_runs_for(None, source_id, limit=limit)


async def list_runs_async(session: Any, *, limit: int = 20) -> list[dict[str, Any]]:
    """后台用：有数据库走 SQLAlchemy text()，没有就用演示记录。"""
    if session is None:
        seed_demo()
        return [dict(r) for r in _MEM[:limit]]
    try:
        from sqlalchemy import text

        result = await session.execute(text(LIST_RUNS), {"limit": limit})
        return [dict(row) for row in result.mappings().all()]
    except Exception:  # noqa: BLE001 - 表还没建好时不该让后台 500
        seed_demo()
        return [dict(r) for r in _MEM[:limit]]


async def stats_async(session: Any) -> dict[str, Any]:
    rows = await list_runs_async(session, limit=50)
    return run_svc.summarize(rows)
