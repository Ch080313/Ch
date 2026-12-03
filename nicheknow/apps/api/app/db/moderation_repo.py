"""管理后台仓库：有数据库走 SQL，没有就回落进程内内存（演示模式可点）。

状态机与审计内容由 `app/services/moderation.plan_resolution` 决定（纯函数、可离线断言），
这里只负责把 plan 落成 SQL / 内存写入。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..schemas import AdminReport, AdminStats, AuditLog, ResolveResult
from ..services import moderation as domain
from . import moderation_sql as sql
from . import seed_data

TZ = timezone(timedelta(hours=8))

# 兼容路由层的 except 写法
ReportNotFound = domain.ReportNotFound
ReportClosed = domain.ReportClosed
TransitionError = domain.TransitionError

# ---------------------------------------------------------------- 内存态

_MEM_REPORTS: dict[str, dict[str, Any]] = {}
_MEM_ITEMS: dict[str, str] = {}
_MEM_AUDIT: list[dict[str, Any]] = []


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _title_of(item_id: str) -> str:
    for row in seed_data.ITEMS_RAW:
        if row["id"] == item_id:
            return str(row["title"])
    return ""


def _category_of(item_id: str) -> str:
    for row in seed_data.ITEMS_RAW:
        if row["id"] == item_id:
            return str(row["category"])
    return ""


def reset_memory() -> None:
    _MEM_REPORTS.clear()
    _MEM_ITEMS.clear()
    _MEM_AUDIT.clear()
    # 演示数据：3 条待处理反馈，覆盖「过期 / 信息有误 / 重复」三种类型
    demo = [
        ("rep-demo-001", "evt-1002", "expired", "活动已结束，页面仍显示为即将开始", "2026-12-02T09:10:00+08:00"),
        ("rep-demo-002", "ntc-2003", "wrong", "报名链接指向了去年的通知", None, "2026-12-02T14:32:00+08:00"),
        ("rep-demo-003", "evt-1005", "duplicate", "与 evt-1004 是同一场活动", None, "2026-12-03T08:05:00+08:00"),
    ]
    for report_id, item_id, reason, detail, contact, created in demo:
        _MEM_REPORTS[report_id] = {
            "id": report_id,
            "item_id": item_id,
            "item_title": _title_of(item_id),
            "item_status": "published",
            "category": _category_of(item_id),
            "reason": reason,
            "detail": detail,
            "contact": contact,
            "status": "open",
            "created_at": created,
        }
        _MEM_ITEMS[item_id] = "published"


def _row(row: Any) -> AdminReport:
    m = row._mapping  # type: ignore[attr-defined]
    return AdminReport(
        id=m["id"],
        item_id=m["item_id"],
        item_title=m["item_title"] or "",
        item_status=m["item_status"] or "published",
        category=m["category"] or "",
        reason=m["reason"],
        detail=m["detail"] or "",
        contact=m["contact"],
        status=m["status"],
        created_at=str(m["created_at"]) if m["created_at"] else None,
    )


# ---------------------------------------------------------------- 读

async def list_reports(
    session: AsyncSession | None,
    *,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AdminReport], int]:
    if session is None:
        rows = [r for r in _MEM_REPORTS.values() if status is None or r["status"] == status]
        rows.sort(key=lambda r: r["created_at"] or "", reverse=True)
        rows.sort(key=lambda r: r["status"] != "open")  # 待处理置顶
        total = len(rows)
        start = (page - 1) * page_size
        return [AdminReport(**r) for r in rows[start : start + page_size]], total

    total = int(
        (await session.execute(text(sql.REPORT_COUNT_SQL), {"status": status})).scalar_one()
    )
    result = await session.execute(
        text(sql.REPORT_LIST_SQL),
        {"status": status, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return [_row(row) for row in result], total


async def get_report(session: AsyncSession | None, report_id: str) -> AdminReport | None:
    if session is None:
        raw = _MEM_REPORTS.get(report_id)
        return AdminReport(**raw) if raw else None
    result = await session.execute(text(sql.REPORT_BY_ID_SQL), {"report_id": report_id})
    row = result.first()
    return _row(row) if row else None


async def stats(session: AsyncSession | None) -> AdminStats:
    if session is None:
        return AdminStats(
            open_reports=sum(1 for r in _MEM_REPORTS.values() if r["status"] == "open"),
            handled_reports=sum(1 for r in _MEM_REPORTS.values() if r["status"] == "handled"),
            rejected_reports=sum(1 for r in _MEM_REPORTS.values() if r["status"] == "rejected"),
            hidden_items=sum(1 for s in _MEM_ITEMS.values() if s == "hidden"),
            removed_items=sum(1 for s in _MEM_ITEMS.values() if s == "removed"),
        )
    values: dict[str, int] = {}
    for key, statement in sql.STATS_SQL.items():
        values[key] = int((await session.execute(text(statement))).scalar_one())
    return AdminStats(**values)


# ---------------------------------------------------------------- 写

async def resolve(
    session: AsyncSession | None,
    *,
    report_id: str,
    action: str,
    note: str = "",
    actor: str = "admin",
) -> ResolveResult:
    report = await get_report(session, report_id)
    if report is None:
        raise domain.ReportNotFound(report_id)

    plan = domain.plan_resolution(
        report.model_dump(),
        action=action,
        note=note,
        actor=actor,
        created_at=now_iso(),
    )

    if session is None:
        _MEM_REPORTS[report.id]["status"] = plan.report_to
        if plan.item_to is not None:
            _MEM_ITEMS[report.item_id] = plan.item_to
            _MEM_REPORTS[report.id]["item_status"] = plan.item_to
        _MEM_AUDIT.extend(plan.audits)
    else:
        await session.execute(
            text(sql.SET_REPORT_STATUS_SQL),
            {"report_id": report.id, "from_status": plan.report_from, "to_status": plan.report_to},
        )
        if plan.item_to is not None and plan.item_from is not None:
            await session.execute(
                text(sql.SET_ITEM_STATUS_SQL),
                {"item_id": report.item_id, "from_status": plan.item_from, "to_status": plan.item_to},
            )
        for row in plan.audits:
            await session.execute(text(sql.INSERT_AUDIT_SQL), row)
        await session.commit()

    updated = await get_report(session, report.id)
    assert updated is not None
    return ResolveResult(
        report=updated,
        item_status=updated.item_status,
        audit_ids=[str(a["id"]) for a in plan.audits],
    )


async def list_audit(
    session: AsyncSession | None,
    *,
    target_type: str | None = None,
    target_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AuditLog], int]:
    if session is None:
        rows = [
            a
            for a in _MEM_AUDIT
            if (target_type is None or a["target_type"] == target_type)
            and (target_id is None or a["target_id"] == target_id)
        ]
        rows.sort(key=lambda a: str(a["created_at"]), reverse=True)
        return [AuditLog(**a) for a in rows[offset : offset + limit]], len(rows)

    params = {"target_type": target_type, "target_id": target_id}
    total = int((await session.execute(text(sql.AUDIT_COUNT_SQL), params)).scalar_one())
    result = await session.execute(
        text(sql.AUDIT_LIST_SQL), {**params, "limit": limit, "offset": offset}
    )
    items = [
        AuditLog(
            id=row._mapping["id"],
            actor=row._mapping["actor"],
            action=row._mapping["action"],
            target_type=row._mapping["target_type"],
            target_id=row._mapping["target_id"],
            from_status=row._mapping["from_status"],
            to_status=row._mapping["to_status"],
            note=row._mapping["note"] or "",
            created_at=str(row._mapping["created_at"]),
        )
        for row in result
    ]
    return items, total
