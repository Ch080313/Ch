"""关键词检索：混合召回（BM25 + 语义向量 + RRF），见 app/search/engine.py。"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import guide_repo, repo, searchlog_repo
from ..db.session import get_session
from ..schemas import CampusSlug, CategorySlug, GuideHit, SearchResult, SuggestResponse
from ..search import get_engine
from ..search import meili

router = APIRouter(tags=["search"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("/search", response_model=SearchResult, summary="关键词检索")
async def search(
    session: SessionDep,
    q: str = "",
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    signup: Literal["yes", "no"] | None = Query(
        default=None, description="yes 需报名 / no 免报名（有开始时间、直接能去）"
    ),
    source: str | None = Query(default=None, max_length=40, description="来源 id"),
    since_days: int | None = Query(
        default=None, ge=1, le=90, description="只看最近 N 天发布/开始的内容（1–90）"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    sort: Literal["relevance", "latest", "upcoming"] = Query(
        default="relevance", description="relevance 相关度 / latest 最新 / upcoming 即将开始"
    ),
) -> SearchResult:
    items = await repo.pool(session)
    engine = get_engine(items)
    result = engine.search(
        q,
        category=category,
        campus=campus,
        need_signup=need_signup,
        signup=signup,
        source=source,
        since_days=since_days,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    # 本地引擎零结果时，试一次 Meilisearch 的宽松召回（拼写容错）。
    # 只在「确实没结果」且「主动搜了词」时尝试，正常搜索不会多付一次网络往返。
    if q.strip() and result.total == 0 and meili.is_enabled():
        ids = meili.candidate_ids(q, limit=20)
        if ids:
            hit = set(ids)
            subset = [i for i in items if i.id in hit]
            if subset:
                retry = get_engine(subset).search(
                    q,
                    category=category,
                    campus=campus,
                    need_signup=need_signup,
                    signup=signup,
                    source=source,
                    since_days=since_days,
                    page=page,
                    page_size=page_size,
                    sort=sort,
                )
                if retry.total:
                    result = retry

    # 只带 3 条：搜索结果的主体仍是条目，指南是「顺手给一个入口」
    if q.strip():
        rows, _ = await guide_repo.list_guides(session, q=q, page_size=3)
        result.guides = [GuideHit(**{k: row.get(k, "") for k in GuideHit.model_fields}) for row in rows]
    # 记录搜索词：用于看「没人搜到」的需求；失败不影响搜索
    if q.strip():
        await searchlog_repo.record_async(session, q, hits=result.total)
    return result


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
