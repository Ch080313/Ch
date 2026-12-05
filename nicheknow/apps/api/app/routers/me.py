"""个人中心：收藏、订阅、举报。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.identity import ClientId
from ..db import appeal_repo, user_repo
from ..db.guide_seed import GUIDES_RAW
from ..db.session import get_session
from ..schemas import (
    Appeal,
    AppealIn,
    AppealList,
    FavoriteList,
    FavoriteState,
    GuideFavoriteList,
    GuideFavoriteState,
    MeSummary,
    Notification,
    NotificationList,
    Report,
    ReportIn,
    ReportList,
    Subscription,
    SubscriptionIn,
    SubscriptionList,
)
from ..services import reminder
from ..services import appeal as appeal_domain

router = APIRouter(prefix="/me", tags=["me"])

Session = Annotated[AsyncSession | None, Depends(get_session)]


@router.get("", response_model=MeSummary, summary="我的概览（收藏/订阅/举报计数）")
async def me(client_id: ClientId, session: Session) -> dict[str, object]:
    return await user_repo.summary(session, client_id)


# ---- 收藏 ----


@router.get("/favorites", response_model=FavoriteList, summary="我的收藏")
async def list_favorites(client_id: ClientId, session: Session) -> FavoriteList:
    rows = await user_repo.list_favorites(session, client_id)
    return FavoriteList.model_validate(
        {"items": rows, "total": len(rows), "limit": user_repo.ITEM_FAVORITES_LIMIT}
    )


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


# ---- 提醒（订阅的投递结果） ----


@router.get("/notifications", response_model=NotificationList, summary="我的提醒（站内信）")
async def list_notifications(
    client_id: ClientId, session: Session, limit: int = 50, unread_only: bool = False
) -> NotificationList:
    user_id = user_repo.client_user_id(client_id)
    rows = await reminder.list_for_user(session, user_id, limit=limit)
    if unread_only:
        rows = [row for row in rows if row.get("status") in ("pending", "sent")]
    unread = await reminder.unread_count(session, user_id)
    items = [Notification.model_validate(row) for row in rows]
    return NotificationList(items=items, total=len(items), unread=unread)


@router.post("/notifications/{notification_id}/read", response_model=Notification, summary="标记已读")
async def read_notification(client_id: ClientId, notification_id: str, session: Session) -> Notification:
    user_id = user_repo.client_user_id(client_id)
    ok = await reminder.mark_read(session, user_id, notification_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="提醒不存在或已读")
    rows = await reminder.list_for_user(session, user_id, limit=200)
    row = next((item for item in rows if item["id"] == notification_id), None)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="提醒不存在")
    return Notification.model_validate(row)


@router.post("/notifications/run", summary="立即生成一轮提醒（演示/自检用）")
async def run_notifications(client_id: ClientId, session: Session) -> dict[str, object]:
    result = await reminder.run_digest(session)
    return result


# ---- 申诉（条目被隐藏/下线后的申辩） ----


@router.post(
    "/appeals",
    response_model=Appeal,
    status_code=status.HTTP_201_CREATED,
    summary="对已隐藏/下线的条目提交申诉",
)
async def create_appeal(
    client_id: ClientId, payload: AppealIn, session: Session
) -> Appeal:
    user_id = user_repo.client_user_id(client_id)
    try:
        row = await appeal_repo.create_appeal(
            session,
            user_id=user_id,
            client_id=client_id,
            item_id=payload.item_id,
            reason=payload.reason,
            evidence=payload.evidence,
        )
    except appeal_domain.AppealNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except appeal_domain.AppealBlocked as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return row


@router.get("/appeals", response_model=AppealList, summary="我的申诉")
async def list_my_appeals(
    client_id: ClientId, session: Session, page: int = 1, page_size: int = 20
) -> AppealList:
    user_id = user_repo.client_user_id(client_id)
    return await appeal_repo.list_for_user(
        session, user_id=user_id, page=max(page, 1), page_size=min(max(page_size, 1), 100)
    )


# ---- 指南收藏 ----


@router.get("/guide-favorites", response_model=GuideFavoriteList, summary="我收藏的办事指南")
async def list_guide_favorites(client_id: ClientId, session: Session) -> GuideFavoriteList:
    rows = await user_repo.guide_favorites(session, client_id)
    return GuideFavoriteList.model_validate(
        {"items": rows, "total": len(rows), "limit": user_repo.MAX_GUIDE_FAVORITES}
    )


@router.put("/guide-favorites/{slug}", response_model=GuideFavoriteState, summary="收藏指南（幂等）")
async def add_guide_favorite(client_id: ClientId, slug: str, session: Session) -> GuideFavoriteState:
    found = any(g["slug"] == slug for g in GUIDES_RAW)
    if not found:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"没有这条指南：{slug}")
    await user_repo.set_guide_favorite(session, client_id, slug, True)
    return GuideFavoriteState(slug=slug, favorited=True)


@router.delete("/guide-favorites/{slug}", response_model=GuideFavoriteState, summary="取消收藏指南")
async def remove_guide_favorite(client_id: ClientId, slug: str, session: Session) -> GuideFavoriteState:
    await user_repo.set_guide_favorite(session, client_id, slug, False)
    return GuideFavoriteState(slug=slug, favorited=False)
