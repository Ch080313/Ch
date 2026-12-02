"""条目浏览与详情。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import repo
from ..db.session import get_session
from ..schemas import CampusSlug, CategorySlug, Item, SearchResult

router = APIRouter(tags=["items"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("/items", response_model=SearchResult, summary="按分类/校区/是否报名浏览")
async def list_items(
    session: SessionDep,
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    kind: str | None = Query(default=None, pattern="^(event|notice)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
) -> SearchResult:
    return await repo.list_items(
        session,
        category=category,
        campus=campus,
        need_signup=need_signup,
        kind=kind,
        page=page,
        page_size=page_size,
    )


@router.get("/items/{item_id}", response_model=Item, summary="条目详情")
async def get_item(item_id: str, session: SessionDep) -> Item:
    item = await repo.get_item(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    return item
