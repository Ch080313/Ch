"""管理后台：反馈处理 + 审计日志。

鉴权走 `X-Admin-Token`（`app/core/admin.py`）；`ADMIN_TOKEN` 未配置时整组接口 503。
所有写操作都是「状态机 + 审计」：先判合法，再落库，最后返回处理后的反馈。
"""

from __future__ import annotations


from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.admin import AdminUser
from ..db import appeal_repo
from ..db import escalation_repo
from ..db import health_repo
from ..db import moderation_repo
from ..db import todo_repo
from ..services import todos as todo_svc, searchlog_repo
from ..services import searchlog as searchlog_svc
from ..db import run_repo
from ..db.session import get_session
from ..schemas import (
    AdminReport,
    AdminReportList,
    AdminStats,
    AppealList,
    AppealStats,
    AuditList,
    ResolveAppealIn,
    ResolveAppealResult,
    ResolveIn,
    ResolveResult,
    ContentTodo,
    ContentTodoList,
    SearchTermList,
    SourceHealth,
    SourceHealthList,
    SourceHealthStats,
    SourceToggleIn,
    TodoBulkIn,
    TodoBulkResult,
    TodoCreateResult,
    TodoIn,
    TodoResolveIn,
)
from ..services import appeal as appeal_domain
from ..services import escalation
from ..services import health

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



def _present_todo(row: dict) -> ContentTodo:
    data = {k: row.get(k, "") for k in ("id", "term", "kind", "note", "status", "created_at", "resolved_at")}
    data["hits"] = int(row.get("hits") or 0)
    data["status_label"] = todo_svc.STATUS_LABEL.get(str(data["status"]), "")
    return ContentTodo(**data)


async def _load_todos(session, status):
    rows = todo_repo.list_todos(None, status=status)
    if session is None:
        return rows
    try:
        from sqlalchemy import text

        sql = todo_repo.LIST_SQL
        params = {}
        if status:
            sql = sql.replace("ORDER BY", "WHERE status = :status ORDER BY")
            params["status"] = status
        result = await session.execute(text(sql), params)
        return [dict(r._mapping) for r in result.fetchall()]
    except Exception:
        return rows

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
    if target_type is not None and target_type not in ("report", "item", "appeal"):
        raise HTTPException(status_code=422, detail="target_type 只能是 report、item 或 appeal")
    items, total = await repo.list_audit(
        session, target_type=target_type, target_id=target_id, limit=limit, offset=offset
    )
    return AuditList(items=items, total=total)


@router.get("/searches", response_model=SearchTermList, summary="搜索词与零结果")
async def search_terms(
    _: AdminUser,
    session: SessionDep,
    days: int = Query(default=7, ge=1, le=90),
    limit: int = Query(default=10, ge=1, le=50),
) -> SearchTermList:
    data = await searchlog_repo.summary_async(session, days=days, limit=limit)
    return SearchTermList(**data)


@router.get("/searches.csv", summary="导出搜索词 CSV（带 BOM，Excel 直接打开不乱码）")
async def export_searches(
    _: AdminUser,
    session: SessionDep,
    days: int = Query(default=7, ge=1, le=90),
    limit: int = Query(default=50, ge=1, le=200),
) -> PlainTextResponse:
    data = await searchlog_repo.summary_async(session, days=days, limit=limit)
    body = searchlog_svc.csv_text(list(data.get("terms", [])))
    return PlainTextResponse(
        body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="searches.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/stats", summary="待办概览", response_model=AdminStats)
async def stats(_: AdminUser, session: SessionDep) -> AdminStats:
    data = await repo.stats(session)
    return AdminStats(**data)


# ---- 申诉（被隐藏/下线条目的复核） ----


@router.get("/appeals/stats", summary="申诉概览", response_model=AppealStats)
async def appeal_stats(_: AdminUser, session: SessionDep) -> AppealStats:
    stats = await appeal_repo.stats(session)
    overdue = await escalation_repo.overdue_count(session)
    return stats.model_copy(update={"overdue_appeals": overdue})


@router.get("/appeals", summary="申诉列表（待处理优先）", response_model=AppealList)
async def list_appeals(
    _: AdminUser,
    session: SessionDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AppealList:
    if status_filter is not None and status_filter not in appeal_domain.APPEAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"status 只能是 {' / '.join(appeal_domain.APPEAL_STATUSES)}",
        )
    items, total = await appeal_repo.list_appeals(
        session, status=status_filter, page=page, page_size=page_size
    )
    return AppealList(items=items, total=total, page=page, page_size=page_size)


@router.post("/appeals/escalate", summary="扫描超时申诉并升级（可重复执行）")
async def escalate_appeals(
    _: AdminUser,
    session: SessionDep,
    dry_run: Annotated[bool, Query()] = False,
) -> dict[str, object]:
    """把等待超过 72 小时的待处理申诉写一条审计；同一条申诉重复扫描不会重复写。"""
    result = await escalation_repo.run(session, dry_run=dry_run)
    return {
        "scanned": result["scanned"],
        "escalated": result["escalated"],
        "written": result["written"],
        "dry_run": result["dry_run"],
        "counts": result["counts"],
        "summary": result["summary"],
        "sla_hours": escalation.SLA_HOURS,
        "escalate_hours": escalation.ESCALATE_HOURS,
    }


@router.post(
    "/appeals/{appeal_id}/resolve",
    summary="处理申诉（受理恢复 / 驳回）",
    response_model=ResolveAppealResult,
)
async def resolve_appeal(
    appeal_id: str,
    payload: ResolveAppealIn,
    actor: AdminUser,
    session: SessionDep,
) -> ResolveAppealResult:
    try:
        return await appeal_repo.resolve(
            session,
            appeal_id=appeal_id,
            action=payload.action,
            note=payload.note,
            actor=actor,
        )
    except appeal_domain.AppealNotFound:
        raise HTTPException(status_code=404, detail=f"申诉不存在：{appeal_id}") from None
    except (appeal_domain.AppealClosed, appeal_domain.RestoreError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.get("/sources", summary="来源健康度列表", response_model=SourceHealthList)
async def list_sources(
    _: AdminUser,
    session: SessionDep,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> SourceHealthList:
    if status_filter is not None and status_filter not in health.HEALTH_STATUSES:
        raise HTTPException(status_code=422, detail=f"未知状态：{status_filter}")
    cards = await health_repo.list_sources(session)
    if status_filter:
        cards = [card for card in cards if card["status"] == status_filter]
    summary = health.summarize(cards) if cards else {"counts": {s: 0 for s in health.HEALTH_STATUSES}, "healthy_ratio": 0.0}
    return SourceHealthList(
        items=[SourceHealth(**card) for card in cards],
        total=len(cards),
        counts=summary["counts"],
        healthy_ratio=summary["healthy_ratio"],
    )


@router.get("/sources/stats", summary="来源健康度汇总", response_model=SourceHealthStats)
async def source_stats(_: AdminUser, session: SessionDep) -> SourceHealthStats:
    data = await health_repo.stats(session)
    return SourceHealthStats(**data)


@router.post("/sources/{source_id}/active", summary="暂停 / 恢复某个来源", response_model=SourceHealth)
async def toggle_source(
    source_id: str,
    payload: SourceToggleIn,
    _: AdminUser,
    session: SessionDep,
) -> SourceHealth:
    ok = await health_repo.set_active(session, source_id, payload.active)
    if not ok:
        raise HTTPException(status_code=404, detail=f"来源不存在：{source_id}")
    cards = await health_repo.list_sources(session)
    card = next((item for item in cards if item["id"] == source_id), None)
    if card is None:
        raise HTTPException(status_code=404, detail=f"来源不存在：{source_id}")
    return SourceHealth(**card)


@router.get("/runs")
async def list_runs(session: Session, limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
    """最近几轮采集：什么时候跑的、抓到多少、入了几条、为什么失败。"""
    rows = await run_repo.list_runs_async(session, limit=limit)
    return {"items": rows, "total": len(rows), "stats": await run_repo.stats_async(session)}

@router.get("/todos", response_model=TodoList)
async def list_todos(
    _: AdminUser,
    session: SessionDep,
    status: Annotated[Literal["open", "done", "ignored"] | None, Query()] = None,
) -> TodoList:
    todo_repo.seed_demo()
    rows = await _load_todos(session, status)
    items = [_present_todo(row) for row in rows]
    return TodoList(items=items, total=len(items), counts=todo_svc.summarize(rows))


@router.post("/todos", response_model=TodoCreateResult, status_code=201)
async def create_todo(payload: TodoIn, _: AdminUser, session: SessionDep) -> TodoCreateResult:
    problems = todo_svc.validate(payload.term, payload.note)
    if problems:
        raise HTTPException(status_code=422, detail="；".join(problems))
    conn = await _sqlite_conn()
    if conn is None:
        row, created = todo_repo.create_todo(None, term=payload.term, note=payload.note, kind=payload.kind, hits=payload.hits)
    else:
        row, created = todo_repo.create_todo(conn, term=payload.term, note=payload.note, kind=payload.kind, hits=payload.hits)
        conn.commit()
    return TodoCreateResult(todo=_present_todo(row), created=created)


@router.post("/todos/bulk", summary="批量处理待办（已补齐 / 不做）", response_model=TodoBulkResult)
async def bulk_todos(_: AdminUser, session: SessionDep, body: TodoBulkIn) -> TodoBulkResult:
    ids = [str(i).strip() for i in body.ids if str(i).strip()]
    if not ids:
        raise HTTPException(status_code=422, detail="至少选一条待办")
    if len(ids) > 50:
        raise HTTPException(status_code=422, detail="一次最多处理 50 条")
    changed = await todo_repo.bulk_resolve_async(session, ids, status=body.status)
    return TodoBulkResult(changed=changed, status=body.status)


@router.post("/todos/{todo_id}/resolve", response_model=ContentTodo)
async def resolve_todo(todo_id: str, payload: TodoResolveIn, _: AdminUser, session: SessionDep) -> ContentTodo:
    conn = await _sqlite_conn()
    row = todo_repo.resolve(conn, todo_id, status=payload.status)
    if row is None:
        raise HTTPException(status_code=404, detail=f"没有这条待办：{todo_id}")
    if conn is not None:
        conn.commit()
    return _present_todo(row)
