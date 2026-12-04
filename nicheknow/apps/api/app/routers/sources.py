"""公开的来源页接口。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import source_repo as repo
from ..db.session import get_session
from ..schemas import SourceList

router = APIRouter(prefix="/sources", tags=["sources"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("", summary="数据来源清单（公开）", response_model=SourceList)
async def list_sources(session: SessionDep) -> SourceList:
    data = await repo.list_sources(session)
    return SourceList(**data)
