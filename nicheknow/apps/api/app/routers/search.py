"""关键词检索：混合召回（BM25 + 语义向量 + RRF），见 app/search/engine.py。"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import repo
from ..db.session import get_session
from ..schemas import CampusSlug, CategorySlug, SearchResult, SuggestResponse
from ..search import get_engine

router = APIRouter(tags=["search"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("/search", response_model=SearchResult, summary="关键词检索")
async def search(
    session: SessionDep,
    q: str = "",
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    source: str | None = Query(default=None, max_length=40, description="来源 id"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    sort: Literal["relevance", "latest", "upcoming"] = Query(
        default="relevance", description="relevance 相关度 / latest 最新 / upcoming 即将开始"
    ),
) -> SearchResult:
    items = await repo.pool(session)
    engine = get_engine(items)
    return engine.search(
        q,
        category=category,
        campus=campus,
        need_signup=need_signup,
        source=source,
        page=page,
        page_size=page_size,
        sort=sort,
    )


@router.get("/suggest", response_model=SuggestResponse, summary="搜索下拉建议")
async def suggest(
    session: SessionDep,
    q: str = "",
    limit: int = Query(default=8, ge=1, le=10),
) -> SuggestResponse:
    """输入建议：空 q 返回热词；有 q 时按前缀/包含/模糊给出分类、校区、词条与标题建议。"""
    items = await repo.pool(session)
    engine = get_engine(items)
    return SuggestResponse(q=q, suggestions=engine.suggest_many(q, limit=limit))
