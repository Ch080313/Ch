"""分类列表。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import repo
from ..db.session import get_session
from ..schemas import Category

router = APIRouter(tags=["categories"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("/categories", response_model=list[Category], summary="12 个分类及条目数")
async def list_categories(session: SessionDep) -> list[Category]:
    return await repo.list_categories(session)
