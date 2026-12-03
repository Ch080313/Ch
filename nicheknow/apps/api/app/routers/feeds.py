"""日历订阅出口：整站日历、单条活动、我的订阅合并日历。

为什么是 `.ics` 而不是 JSON：用户要的是「一键加进手机日历」，任何日历 App
（iOS/Android/Outlook/Google Calendar）都能订阅一个 https 的 .ics 地址。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.identity import ClientId
from ..db import feed_repo, seed_data
from ..db.session import get_session
from ..db.user_repo import client_user_id
from ..services import ics, reminder

router = APIRouter(tags=["feeds"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]

CATEGORY_NAMES = {row["slug"]: row["name"] for row in seed_data.CATEGORIES_RAW}
MAX_DAYS = 366

ICS_HEADERS = {
    "Content-Disposition": 'inline; filename="nicheknow.ics"',
    "Cache-Control": "public, max-age=300",
}


def _validate_range(start: str | None, end: str | None) -> tuple[str, str]:
    today = date.today()
    try:
        start_date = date.fromisoformat(start) if start else today
        end_date = date.fromisoformat(end) if end else start_date + timedelta(days=60)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="start/end 需为 YYYY-MM-DD") from exc
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="start 不能晚于 end")
    if (end_date - start_date).days > MAX_DAYS:
        raise HTTPException(status_code=422, detail=f"区间最大 {MAX_DAYS} 天")
    return start_date.isoformat(), end_date.isoformat()


def _to_events(rows: list[dict[str, str | None]], *, name: str = "") -> list[ics.CalendarEvent]:
    events: list[ics.CalendarEvent] = []
    for row in rows:
        event = ics.make_event(
            event_id=str(row["event_id"]),
            item_id=str(row["item_id"]),
            start_at=row.get("start_at"),
            end_at=row.get("end_at"),
            title=str(row.get("title") or ""),
            summary=str(row.get("summary") or ""),
            venue=str(row.get("venue") or ""),
            campus=str(row.get("campus") or ""),
            organizer=str(row.get("organizer") or ""),
            category_name=CATEGORY_NAMES.get(str(row.get("category") or ""), ""),
            source_url=str(row.get("source_url") or ""),
        )
        if event is not None:
            events.append(event)
    return events


def _response(events: list[ics.CalendarEvent], name: str) -> Response:
    if not events:
        raise HTTPException(status_code=404, detail="该区间没有可导出的活动")
    return Response(content=ics.calendar(events, name=name), media_type="text/calendar; charset=utf-8", headers=ICS_HEADERS)


@router.get(
    "/calendar.ics",
    summary="整站活动日历（可被日历 App 订阅）",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}}},
)
async def calendar_feed(
    session: SessionDep,
    start: str | None = Query(default=None, description="起始日期 YYYY-MM-DD，默认今天"),
    end: str | None = Query(default=None, description="结束日期，默认起始 +60 天"),
    category: str | None = Query(default=None, description="分类 slug，如 lectures"),
    campus: str | None = Query(default=None, description="校区 slug，如 jiulonghu"),
    q: str | None = Query(default=None, description="关键词（标题/摘要/标签）"),
) -> Response:
    start_date, end_date = _validate_range(start, end)
    rows = await feed_repo.events(
        session, start_date=start_date, end_date=end_date, category=category, campus=campus, keyword=q
    )
    label = CATEGORY_NAMES.get(category or "", "全部")
    return _response(_to_events(rows), f"泥车知道 · {label}")


@router.get(
    "/items/{item_id}.ics",
    summary="单条活动的日历文件（详情页「加入日历」）",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}}},
)
async def item_feed(session: SessionDep, item_id: str) -> Response:
    item, rows = await feed_repo.item_events(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"条目不存在：{item_id}")
    events = _to_events(rows)
    return _response(events, f"泥车知道 · {item.get('title', '')}")


@router.get(
    "/me/feed.ics",
    summary="我的订阅合并日历（按 X-Client-Id 识别）",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}}},
)
async def my_feed(
    session: SessionDep,
    client_id: ClientId,
    days: int = Query(default=60, ge=1, le=MAX_DAYS, description="从今天起的天数"),
) -> Response:
    subscriptions = await _active_subscriptions(session, client_id)
    if not subscriptions:
        raise HTTPException(status_code=404, detail="还没有订阅，先订阅一个分类或校区")

    today = date.today()
    start_date = today.isoformat()
    end_date = (today + timedelta(days=days - 1)).isoformat()
    rows = await feed_repo.events(session, start_date=start_date, end_date=end_date)

    seen: set[str] = set()
    merged: list[ics.CalendarEvent] = []
    for row in rows:
        if not any(reminder.matches(sub, row) for sub in subscriptions):
            continue
        if row["event_id"] in seen:
            continue
        seen.add(str(row["event_id"]))
        merged.extend(_to_events([row]))

    return _response(merged, "泥车知道 · 我的订阅")


async def _active_subscriptions(session: AsyncSession | None, client_id: str) -> list[dict[str, object]]:
    from ..db import user_repo

    return await user_repo.list_subscriptions(session, client_id)
