"""个人中心：收藏、订阅、举报。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.identity import ClientId
from ..db import user_repo
from ..db.session import get_session
from ..schemas import (
    FavoriteList,
    FavoriteState,
    MeSummary,
    Report,
    ReportIn,
    ReportList,
    Subscription,
    SubscriptionIn,
    SubscriptionList,
)

router = APIRouter(prefix="/me", tags=["me"])

Session = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("", response_model=MeSummary, summary="我的概览（收藏/订阅/举报计数）")
async def me(client_id: ClientId, session: Session) -> dict[str, object]:
    return await user_repo.summary(session, client_id)


# ---- 收藏 ----


@router.get("/favorites", response_model=FavoriteList, summary="我的收藏")
async def list_favorites(client_id: ClientId, session: Session) -> FavoriteList:
    rows = await user_repo.list_favorites(session, client_id)
    return FavoriteList.model_validate({"items": rows, "total": len(rows)})


@router.put("/favorites/{item_id}", response_model=FavoriteState, summary="收藏（幂等）")
async def add_favorite(client_id: ClientId, item_id: str, session: Session) -> FavoriteState:
    try:
        await user_repo.set_favorite(session, client_id, item_id, True)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"条目不存在：{exc}") from exc
    return FavoriteState(item_id=item_id, favorited=True)


@router.delete("/favorites/{item_id}", response_model=FavoriteState, summary="取消收藏（幂等）")
async def remove_favorite(client_id: ClientId, item_id: str, session: Session) -> FavoriteState:
    await user_repo.set_favorite(session, client_id, item_id, False)
    return FavoriteState(item_id=item_id, favorited=False)


# ---- 订阅 ----


@router.get("/subscriptions", response_model=SubscriptionList, summary="我的订阅")
async def list_subscriptions(client_id: ClientId, session: Session) -> SubscriptionList:
    rows = await user_repo.list_subscriptions(session, client_id)
    return SubscriptionList.model_validate({"items": rows})


@router.post(
    "/subscriptions",
    response_model=Subscription,
    status_code=status.HTTP_201_CREATED,
    summary="新建订阅（分类/校区/关键词至少一个）",
)
async def create_subscription(
    client_id: ClientId, payload: SubscriptionIn, session: Session
) -> Subscription:
    if not any((payload.category, payload.campus, payload.keyword and payload.keyword.strip())):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="分类、校区、关键词至少要填一个",
        )
    row = await user_repo.create_subscription(
        session,
        client_id,
        category=payload.category,
        campus=payload.campus,
        keyword=payload.keyword,
        frequency=payload.frequency,
    )
    return Subscription.model_validate(row)


@router.delete(
    "/subscriptions/{sub_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="取消订阅",
)
async def delete_subscription(client_id: ClientId, sub_id: str, session: Session) -> None:
    removed = await user_repo.delete_subscription(session, client_id, sub_id)
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订阅不存在")


# ---- 举报 ----


@router.post(
    "/reports",
    response_model=Report,
    status_code=status.HTTP_201_CREATED,
    summary="提交举报（错误/过期/重复/版权/其他）",
)
async def create_report(client_id: ClientId, payload: ReportIn, session: Session) -> Report:
    try:
        row = await user_repo.create_report(
            session,
            client_id,
            item_id=payload.item_id,
            reason=payload.reason,
            detail=payload.detail,
            contact=payload.contact,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"条目不存在：{exc}") from exc
    return Report.model_validate(row)


@router.get("/reports", response_model=ReportList, summary="我提交的举报")
async def list_reports(client_id: ClientId, session: Session) -> ReportList:
    rows = await user_repo.list_reports(session, client_id)
    return ReportList.model_validate({"items": rows})
