"""管理后台：反馈处理 + 审计日志。

鉴权走 `X-Admin-Token`（`app/core/admin.py`）；`ADMIN_TOKEN` 未配置时整组接口 503。
所有写操作都是「状态机 + 审计」：先判合法，再落库，最后返回处理后的反馈。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.admin import AdminUser
from ..db import moderation_repo as repo
from ..db.session import get_session
from ..schemas import (
    AdminReport,
    AdminReportList,
    AdminStats,
    AuditList,
    ResolveIn,
    ResolveResult,
)

router = APIRouter(prefix="/admin", tags=["admin"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]

REPORT_STATUSES = ("open", "handled", "rejected")


@router.get("/reports", summary="反馈列表（待处理优先）", response_model=AdminReportList)
async def list_reports(
    _: AdminUser,
    session: SessionDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AdminReportList:
    if status_filter is not None and status_filter not in REPORT_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"status 只能是 {' / '.join(REPORT_STATUSES)}",
        )
    items, total = await repo.list_reports(session, status=status_filter, page=page, page_size=page_size)
    return AdminReportList(items=items, total=total, page=page, page_size=page_size)


@router.get("/reports/{report_id}", summary="反馈详情", response_model=AdminReport)
async def get_report(report_id: str, _: AdminUser, session: SessionDep) -> AdminReport:
    report = await repo.get_report(session, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"反馈不存在：{report_id}")
    return report


@router.post("/reports/{report_id}/resolve", summary="处理反馈（下线 / 隐藏 / 驳回）", response_model=ResolveResult)
async def resolve_report(
    report_id: str,
    payload: ResolveIn,
    actor: AdminUser,
    session: SessionDep,
) -> ResolveResult:
    try:
        return await repo.resolve(
            session,
            report_id=report_id,
            action=payload.action,
            note=payload.note,
            actor=actor,
        )
    except repo.ReportNotFound:
        raise HTTPException(status_code=404, detail=f"反馈不存在：{report_id}") from None
    except repo.ReportClosed as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except repo.TransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.get("/audit", summary="审计日志", response_model=AuditList)
async def list_audit(
    _: AdminUser,
    session: SessionDep,
    target_type: Annotated[str | None, Query()] = None,
    target_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditList:
    if target_type is not None and target_type not in ("report", "item"):
        raise HTTPException(status_code=422, detail="target_type 只能是 report 或 item")
    items, total = await repo.list_audit(
        session, target_type=target_type, target_id=target_id, limit=limit, offset=offset
    )
    return AuditList(items=items, total=total)


@router.get("/stats", summary="待办概览", response_model=AdminStats)
async def stats(_: AdminUser, session: SessionDep) -> AdminStats:
    data = await repo.stats(session)
    return AdminStats(**data)
