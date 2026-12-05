"""条目浏览与详情。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import related_repo
from ..db import repo
from ..db.session import get_session
from ..schemas import CampusSlug, CategorySlug, Item, RelatedGuide, RelatedItem, SearchResult
from .guides import present_guide

router = APIRouter(tags=["items"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("/items", response_model=SearchResult, summary="按分类/校区/是否报名浏览")
async def list_items(
    session: SessionDep,
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    kind: str | None = Query(default=None, pattern="^(event|notice)$"),
    source: str | None = Query(default=None, max_length=40, description="来源 id"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
) -> SearchResult:
    return await repo.list_items(
        session,
        category=category,
        campus=campus,
        need_signup=need_signup,
        kind=kind,
        source=source,
        page=page,
        page_size=page_size,
    )


@router.get("/items/{item_id}", response_model=Item, summary="条目详情")
async def get_item(item_id: str, session: SessionDep) -> Item:
    item = await repo.get_item(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    return item


@router.get(
    "/items/{item_id}/related",
    response_model=list[RelatedItem],
    summary="相关条目（同类目 / 同标签 / 同校区）",
)
async def related_items(
    item_id: str,
    session: SessionDep,
    limit: int = Query(default=4, ge=1, le=8),
) -> list[RelatedItem]:
    if await repo.get_item(session, item_id) is None:
        raise HTTPException(status_code=404, detail="item not found")
    rows = await related_repo.related_items(session, item_id, limit=limit)
    return [RelatedItem(**row) for row in rows]


@router.get(
    "/items/{item_id}/guides",
    response_model=list[RelatedGuide],
    summary="相关办事指南（同类目 / 关键词命中）",
)
async def related_guides(
    item_id: str,
    session: SessionDep,
    limit: int = Query(default=3, ge=1, le=8),
) -> list[RelatedGuide]:
    if await repo.get_item(session, item_id) is None:
        raise HTTPException(status_code=404, detail="item not found")
    rows = await related_repo.related_guides(session, item_id, limit=limit)
    return [
        RelatedGuide(**{**present_guide(row).model_dump(), "reason": row.get("reason", "")})
        for row in rows
    ]

@router.get(
    "/items/{item_id}/nearby",
    response_model=list[RelatedItem],
    summary="同一校区的其他安排（未开始的优先）",
)
async def nearby_items(
    item_id: str,
    session: SessionDep,
    limit: int = Query(default=3, ge=1, le=8),
) -> list[RelatedItem]:
    if await repo.get_item(session, item_id) is None:
        raise HTTPException(status_code=404, detail="item not found")
    rows = await related_repo.nearby_items(session, item_id, limit=limit)
    return [RelatedItem(**row) for row in rows]
