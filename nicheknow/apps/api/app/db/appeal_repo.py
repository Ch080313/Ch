"""申诉仓库：有数据库走 SQL，没有就回落进程内内存（演示模式可点）。

规则全部在 `app/services/appeal.py`（纯函数），这里只负责落库与内存镜像。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..schemas import Appeal, AppealList, AppealStats, ResolveAppealResult
from ..services import appeal as domain
from ..services import escalation
from . import appeal_sql as sql
from . import seed_data

TZ = timezone(timedelta(hours=8))

# 兼容路由层的 except 写法
AppealNotFound = domain.AppealNotFound
AppealClosed = domain.AppealClosed
AppealBlocked = domain.AppealBlocked
RestoreError = domain.RestoreError

# ---------------------------------------------------------------- 内存态

_MEM_APPEALS: dict[str, dict[str, Any]] = {}


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _title_of(item_id: str) -> str:
    for row in seed_data.ITEMS_RAW:
        if row["id"] == item_id:
            return str(row["title"])
    return ""


def reset_memory() -> None:
    _MEM_APPEALS.clear()
    # 演示：一条待处理（条目已被隐藏）、一条已受理
    _MEM_APPEALS["app-demo-001"] = {
        "id": "app-demo-001",
        "item_id": "evt-1004",
        "report_id": "rep-demo-001",
        "client_id": "demo-client-0001",
        "user_id": "u-demo0000000001",
        "reason": "这条活动通知是学院官方发布的，时间地点都正确，请复核后恢复。",
        "evidence": "https://www.seu.edu.cn/",
        "status": "pending",
        "created_at": "2026-12-02T18:20:00+08:00",
        "handled_at": None,
        "handled_by": None,
        "resolution_note": "",
        "item_title": _title_of("evt-1004"),
        "item_status": "hidden",
    }
    _MEM_APPEALS["app-demo-002"] = {
        "id": "app-demo-002",
        "item_id": "ntc-2003",
        "report_id": None,
        "client_id": "demo-client-0002",
        "user_id": "u-demo0000000002",
        "reason": "原文链接已修复，麻烦重新上线。",
        "evidence": "",
        "status": "accepted",
        "created_at": "2026-12-01T10:00:00+08:00",
        "handled_at": "2026-12-01T15:30:00+08:00",
        "handled_by": "admin",
        "resolution_note": "已恢复为 published",
        "item_title": _title_of("ntc-2003"),
        "item_status": "published",
    }


def _with_sla(appeal: Appeal) -> Appeal:
    """时限等级是算出来的（不落库），所以读的时候统一补上。"""
    row = escalation.assess(appeal.id, appeal.item_id, appeal.created_at)
    return appeal.model_copy(
        update={"age_hours": row.age_hours, "sla_level": row.level}
    )


def _row(raw: Any) -> Appeal:
    m = raw._mapping  # type: ignore[attr-defined]
    return _with_sla(Appeal(
        id=m["id"],
        item_id=m["item_id"],
        item_title=m["item_title"] or "",
        item_status=m["item_status"] or "published",
        report_id=m["report_id"],
        reason=m["reason"],
        evidence=m["evidence"] or "",
        status=m["status"],
        created_at=str(m["created_at"]) if m["created_at"] else None,
        handled_at=str(m["handled_at"]) if m["handled_at"] else None,
        handled_by=m["handled_by"],
        resolution_note=m["resolution_note"] or "",
    ))


def _mem_sorted(status: str | None) -> list[dict[str, Any]]:
    rows = [a for a in _MEM_APPEALS.values() if status is None or a["status"] == status]
    rows.sort(key=lambda a: str(a["created_at"]), reverse=True)
    rows.sort(key=lambda a: a["status"] != "pending")  # 待处理置顶
    return rows


# ---------------------------------------------------------------- 读

async def list_appeals(
    session: AsyncSession | None,
    *,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Appeal], int]:
    if session is None:
        rows = _mem_sorted(status)
        start = (page - 1) * page_size
        return [_with_sla(Appeal(**r)) for r in rows[start : start + page_size]], len(rows)

    total = int(
        (await session.execute(text(sql.COUNT_SQL), {"status": status})).scalar_one()
    )
    result = await session.execute(
        text(sql.LIST_SQL),
        {"status": status, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return [_row(row) for row in result], total


async def get_appeal(session: AsyncSession | None, appeal_id: str) -> Appeal | None:
    if session is None:
        raw = _MEM_APPEALS.get(appeal_id)
        return _with_sla(Appeal(**raw)) if raw else None
    row = (await session.execute(text(sql.BY_ID_SQL), {"appeal_id": appeal_id})).first()
    return _row(row) if row else None


async def list_for_user(
    session: AsyncSession | None,
    *,
    user_id: str,
    page: int = 1,
    page_size: int = 20,
) -> AppealList:
    if session is None:
        rows = [a for a in _MEM_APPEALS.values() if a["user_id"] == user_id]
        rows.sort(key=lambda a: str(a["created_at"]), reverse=True)
        start = (page - 1) * page_size
        return AppealList(items=[_with_sla(Appeal(**r)) for r in rows[start : start + page_size]], total=len(rows), page=page, page_size=page_size)

    total = int(
        (await session.execute(text(sql.BY_USER_COUNT_SQL), {"user_id": user_id})).scalar_one()
    )
    result = await session.execute(
        text(sql.BY_USER_SQL),
        {"user_id": user_id, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return AppealList(
        items=[_row(row) for row in result],
        total=total,
        page=page,
        page_size=page_size,
    )


async def stats(session: AsyncSession | None) -> AppealStats:
    if session is None:
        return AppealStats(
            pending_appeals=sum(1 for a in _MEM_APPEALS.values() if a["status"] == "pending"),
            accepted_appeals=sum(1 for a in _MEM_APPEALS.values() if a["status"] == "accepted"),
            rejected_appeals=sum(1 for a in _MEM_APPEALS.values() if a["status"] == "rejected"),
        )
    values: dict[str, int] = {}
    for key, statement in sql.STATS_SQL.items():
        values[key] = int((await session.execute(text(statement))).scalar_one())
    return AppealStats(**values)


# ---------------------------------------------------------------- 写

async def _item_status(session: AsyncSession | None, item_id: str) -> str | None:
    if session is None:
        for raw in _MEM_APPEALS.values():
            if raw["item_id"] == item_id:
                return str(raw["item_status"])
        return "published"
    row = (await session.execute(text(sql.ITEM_STATUS_SQL), {"item_id": item_id})).first()
    return str(row._mapping["status"]) if row else None


async def _previous_status(session: AsyncSession | None, item_id: str) -> str | None:
    """被隐藏/下线之前的真实状态；内存态用演示数据近似（hidden 之前是 published）。"""
    if session is None:
        return "published"
    row = (await session.execute(text(sql.PREVIOUS_STATUS_SQL), {"item_id": item_id})).first()
    return str(row._mapping["from_status"]) if row and row._mapping["from_status"] else None


async def create_appeal(
    session: AsyncSession | None,
    *,
    user_id: str,
    client_id: str,
    item_id: str,
    reason: str,
    evidence: str = "",
) -> Appeal:
    problems = domain.validate_reason(reason)
    if problems:
        raise domain.AppealBlocked("；".join(problems))

    item_status = await _item_status(session, item_id)
    if item_status is None:
        raise domain.AppealNotFound(f"条目不存在：{item_id}")
    if not domain.can_appeal(item_status):
        raise domain.AppealBlocked(f"该条目当前状态为 {item_status}，没有可申诉的处理")

    if session is None:
        existing = [a for a in _MEM_APPEALS.values() if a["item_id"] == item_id and a["user_id"] == user_id and a["status"] == "pending"]
        if existing:
            raise domain.AppealBlocked("已有一条待处理的申诉，请等待处理结果")
    else:
        count = int(
            (
                await session.execute(
                    text(sql.OPEN_EXISTS_SQL), {"item_id": item_id, "user_id": user_id}
                )
            ).scalar_one()
        )
        if count:
            raise domain.AppealBlocked("已有一条待处理的申诉，请等待处理结果")

    created_at = now_iso()
    appeal_id = domain.appeal_id(user_id, item_id, created_at)
    payload = {
        "id": appeal_id,
        "item_id": item_id,
        "report_id": None,
        "client_id": client_id,
        "user_id": user_id,
        "reason": reason.strip(),
        "evidence": (evidence or "").strip(),
        "status": "pending",
        "created_at": created_at,
        "handled_at": None,
        "handled_by": None,
        "resolution_note": "",
        "item_title": _title_of(item_id),
        "item_status": item_status,
    }

    if session is None:
        _MEM_APPEALS[appeal_id] = payload
    else:
        await session.execute(
            text(sql.INSERT_APPEAL_SQL),
            {
                "id": appeal_id,
                "item_id": item_id,
                "report_id": None,
                "client_id": client_id,
                "user_id": user_id,
                "reason": payload["reason"],
                "evidence": payload["evidence"],
                "created_at": created_at,
            },
        )
        await session.commit()

    created = await get_appeal(session, appeal_id)
    assert created is not None
    return created


async def resolve(
    session: AsyncSession | None,
    *,
    appeal_id: str,
    action: str,
    note: str = "",
    actor: str = "admin",
) -> ResolveAppealResult:
    appeal = await get_appeal(session, appeal_id)
    if appeal is None:
        raise domain.AppealNotFound(appeal_id)

    item_status = await _item_status(session, appeal.item_id) or appeal.item_status
    previous = await _previous_status(session, appeal.item_id)

    decision = domain.plan_decision(
        appeal.model_dump(),
        action=action,
        note=note,
        actor=actor,
        created_at=now_iso(),
        item_status=item_status,
        previous_status=previous,
    )

    handled_at = now_iso()
    if session is None:
        raw = _MEM_APPEALS[appeal.id]
        raw["status"] = decision.appeal_to
        raw["handled_at"] = handled_at
        raw["handled_by"] = actor
        raw["resolution_note"] = note
        if decision.item_to is not None:
            raw["item_status"] = decision.item_to
    else:
        await session.execute(
            text(sql.SET_APPEAL_STATUS_SQL),
            {
                "appeal_id": appeal.id,
                "from_status": decision.appeal_from,
                "to_status": decision.appeal_to,
                "handled_at": handled_at,
                "handled_by": actor,
                "note": note,
            },
        )
        if decision.item_to is not None and decision.item_from is not None:
            await session.execute(
                text(sql.SET_ITEM_STATUS_SQL),
                {
                    "item_id": appeal.item_id,
                    "from_status": decision.item_from,
                    "to_status": decision.item_to,
                },
            )
        for row in decision.audits:
            await session.execute(text(sql.INSERT_AUDIT_SQL), row)
        await session.commit()

    updated = await get_appeal(session, appeal.id)
    assert updated is not None
    return ResolveAppealResult(
        appeal=updated,
        item_status=updated.item_status,
        audit_ids=[str(a["id"]) for a in decision.audits],
    )
