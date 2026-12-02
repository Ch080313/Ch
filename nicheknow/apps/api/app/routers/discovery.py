"""首页与日历用的轻量接口：最近更新、区间场次。"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import repo
from ..db.session import get_session
from ..schemas import Item

router = APIRouter(tags=["discovery"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("/recent", response_model=list[Item], summary="最近更新的条目")
async def recent(
    session: SessionDep, limit: int = Query(default=6, ge=1, le=30)
) -> list[Item]:
    return await repo.recent(session, limit)


@router.get("/calendar", summary="日期区间内的活动场次")
async def calendar(
    session: SessionDep,
    start: str = Query(description="起始日期 YYYY-MM-DD"),
    end: str = Query(description="结束日期 YYYY-MM-DD"),
) -> list[dict[str, Any]]:
    try:
        if date.fromisoformat(end) < date.fromisoformat(start):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="start/end 需为 YYYY-MM-DD 且 start <= end") from exc

    if (date.fromisoformat(end) - date.fromisoformat(start)).days > 62:
        raise HTTPException(status_code=422, detail="区间最大 62 天")

    return await repo.calendar(session, start, end)
