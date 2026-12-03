"""申诉时限看板与自动升级（有数据库走 SQL，没有就回落到内存/演示数据）。

本模块刻意不在顶层 import SQLAlchemy：离线自检（本机没装 SQLAlchemy）也要能导入它。
数据库分支在函数内部延迟导入，仓库回落也在函数内部取，避免循环依赖。
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from ..services import escalation as domain
from . import escalation_sql as sql

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查
    from sqlalchemy.ext.asyncio import AsyncSession


_MEM_AUDITS: dict[str, dict[str, Any]] = {}


def _cutoff(now: Any, hours: float) -> str:
    current = domain.parse_dt(now) or domain.now_dt()
    return (current - timedelta(hours=hours)).isoformat(timespec="seconds")


def _memory_rows() -> list[dict[str, Any]]:
    from . import appeal_repo

    return [
        {"id": a["id"], "item_id": a["item_id"], "created_at": a["created_at"]}
        for a in appeal_repo._MEM_APPEALS.values()
        if a["status"] == "pending"
    ]


async def scan(
    session: "AsyncSession | None",
    *,
    now: Any = None,
    pending: list[dict[str, Any]] | None = None,
) -> list[domain.Row]:
    """pending 用于离线自检注入；不传则读内存镜象或数据库。"""
    if session is None:
        raw_rows = pending if pending is not None else _memory_rows()
    else:
        from sqlalchemy import text

        result = await session.execute(text(sql.PENDING_SQL))
        raw_rows = [dict(row._mapping) for row in result]
    return domain.scan(raw_rows, now)


async def overdue_count(session: "AsyncSession | None", *, now: Any = None) -> int:
    if session is None:
        rows = await scan(None, now=now)
        return sum(1 for row in rows if row.is_overdue)
    from sqlalchemy import text

    return int(
        (
            await session.execute(
                text(sql.OVERDUE_COUNT_SQL), {"cutoff": _cutoff(now, domain.SLA_HOURS)}
            )
        ).scalar_one()
    )


async def run(
    session: "AsyncSession | None",
    *,
    now: Any = None,
    dry_run: bool = False,
    pending: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """扫描待处理申诉，把超过 72 小时的写一条审计；返回统计。"""
    rows = await scan(session, now=now, pending=pending)
    counts = domain.tally(rows)
    pending = [row for row in rows if row.escalate]
    written = 0

    if session is None:
        for row in pending:
            key = domain.escalation_id(row.appeal_id)
            if key in _MEM_AUDITS:
                continue
            if not dry_run:
                _MEM_AUDITS[key] = {
                    "id": key,
                    "action": "escalate",
                    "target_id": row.appeal_id,
                    "note": domain.note_of(row.appeal_id, row.age_hours),
                }
                written += 1
    elif not dry_run:
        from sqlalchemy import text

        stamp = (domain.parse_dt(now) or domain.now_dt()).isoformat(timespec="seconds")
        for row in pending:
            result = await session.execute(
                text(sql.INSERT_ESCALATION_SQL),
                {
                    "id": domain.escalation_id(row.appeal_id),
                    "target_id": row.appeal_id,
                    "note": domain.note_of(row.appeal_id, row.age_hours),
                    "created_at": stamp,
                },
            )
            written += result.rowcount or 0
        await session.commit()

    return {
        "scanned": len(rows),
        "escalated": len(pending),
        "written": written,
        "dry_run": dry_run,
        "counts": counts,
        "summary": domain.summary_line(counts),
        "items": [row.__dict__ for row in pending],
    }


def reset_memory() -> None:
    _MEM_AUDITS.clear()


def audit_count() -> int:
    return len(_MEM_AUDITS)
