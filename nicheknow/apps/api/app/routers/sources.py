"""公开的来源页接口。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import run_repo, source_repo as repo
from ..db.session import get_session
from ..schemas import SourceList, SourceRunList

router = APIRouter(prefix="/sources", tags=["sources"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("", summary="数据来源清单（公开）", response_model=SourceList)
async def list_sources(session: SessionDep) -> SourceList:
    data = await repo.list_sources(session)
    return SourceList(**data)


@router.get(
    "/{source_id}/runs",
    summary="某个来源最近的采集记录（公开）",
    response_model=SourceRunList,
)
async def source_runs(
    source_id: str,
    session: SessionDep,
    limit: int = 5,
) -> SourceRunList:
    if not 1 <= limit <= 20:
        raise HTTPException(status_code=422, detail="limit 需在 1–20 之间")
    data = await repo.list_sources(session)
    known = {str(card.get("id")) for card in data.get("items", [])}
    if source_id not in known:
        raise HTTPException(status_code=404, detail=f"没有这个来源：{source_id}")
    rows = await run_repo.list_runs_for_async(session, source_id, limit=limit)
    return SourceRunList(
        source_id=source_id,
        items=[repo.present_run(row) for row in rows],
    )
