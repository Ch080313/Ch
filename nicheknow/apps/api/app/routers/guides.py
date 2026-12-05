"""办事指南：列表 / 搜索 / 详情。

与活动条目的区别：指南没有时间与报名，用户要的是「去哪办、带什么、几步、多久」，
所以列表按办理时长与费用做摘要，详情页把步骤渲染成时间线。
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import guide_repo as repo
from ..db import related_repo
from ..db.seed_data import CATEGORIES_RAW
from ..schemas import Guide, GuideLink, GuideList, RelatedItem
from ..services import guide as svc
from ..db.session import get_session

router = APIRouter(prefix="/guides", tags=["guides"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]

CATEGORY_NAMES = {str(row["slug"]): str(row["name"]) for row in CATEGORIES_RAW}
CAMPUS_NAMES = {
    "sipailou": "四牌楼",
    "jiulonghu": "九龙湖",
    "dingjiaqiao": "丁家桥",
    "wuxi": "无锡",
    "suzhou": "苏州",
    "online": "线上",
    "other": "其他",
}


def present_guide(raw: dict) -> Guide:
    data = dict(raw)
    data["category_name"] = CATEGORY_NAMES.get(str(data.get("category") or ""), "")
    data["campus_name"] = CAMPUS_NAMES.get(str(data.get("campus") or ""), "")
    data["summary"] = svc.summary(data)
    data["faq"] = svc.faq_of(data)
    data["duration_minutes"] = svc.duration_minutes(str(data.get("duration") or ""))
    return Guide(**data)


@router.get("", summary="办事指南列表（支持关键词）", response_model=GuideList)
async def list_guides(
    session: SessionDep,
    q: Annotated[str, Query(max_length=50)] = "",
    category: Annotated[str | None, Query()] = None,
    campus: Annotated[str | None, Query()] = None,
    dept: Annotated[str | None, Query(max_length=40)] = None,
    sort: Annotated[Literal["recent", "fast"], Query()] = "recent",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> GuideList:
    if category is not None and category not in CATEGORY_NAMES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"未知分类：{category}",
        )
    items, total = await repo.list_guides(
        session, q=q, category=category, campus=campus, dept=dept, page=page, page_size=page_size
    )
    items = svc.sort_guides(items, sort)
    return GuideList(
        items=[present_guide(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        query=q.strip(),
    )


@router.get("/depts", summary="办事指南的部门分布")
async def dept_list(session: SessionDep) -> list[dict[str, object]]:
    return await repo.dept_facets(session)

@router.get("/{slug}", summary="办事指南详情", response_model=Guide)
async def get_guide(slug: str, session: SessionDep) -> Guide:
    raw = await repo.get_guide(session, slug)
    if raw is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"没有找到这条指南：{slug}",
        )
    return present_guide(raw)


@router.get(
    "/{slug}/related",
    response_model=list[RelatedItem],
    summary="相关通知与活动（同类目 / 关键词命中）",
)
async def related_items(
    slug: str,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=8)] = 4,
) -> list[RelatedItem]:
    if await repo.get_guide(session, slug) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"没有找到这条指南：{slug}",
        )
    rows = await related_repo.items_for_guide(session, slug, limit=limit)
    return [RelatedItem(**row) for row in rows]

@router.get(
    "/{slug}/siblings",
    response_model=list[GuideLink],
    summary="同一部门 / 同类的其他办事指南",
)
async def siblings(
    slug: str,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=8)] = 3,
) -> list[GuideLink]:
    if await repo.get_guide(session, slug) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"没有找到这条指南：{slug}",
        )
    rows = await repo.siblings(session, slug, limit=limit)
    return [GuideLink(**{**present_guide(row).model_dump(), "reason": row.get("reason", "")}) for row in rows]
