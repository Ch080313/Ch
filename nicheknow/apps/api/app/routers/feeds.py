"""订阅出口：日历（.ics）与 RSS/Atom 两种机器可读格式。

为什么是 `.ics` 而不是 JSON：用户要的是「一键加进手机日历」，任何日历 App
（iOS/Android/Outlook/Google Calendar）都能订阅一个 https 的 .ics 地址。

为什么还要 RSS/Atom：邮件推送需要 SMTP 账号与发信额度（有成本、易进垃圾箱），
RSS 是零成本的等价物——用户把地址丢进 Feedly/Inoreader/NetNewsWire 就能收更新。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.identity import ClientId
from ..db import feed_repo, repo, seed_data
from ..db.session import get_session
from ..services import ics, reminder, rss

router = APIRouter(tags=["feeds"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]

CATEGORY_NAMES = {row["slug"]: row["name"] for row in seed_data.CATEGORIES_RAW}
# 与 packages/shared 的 CAMPUSES 一致；放这里避免 feeds 依赖前端包
CAMPUS_NAMES = {
    "sipailou": "四牌楼",
    "jiulonghu": "九龙湖",
    "dingjiaqiao": "丁家桥",
    "wuxi": "无锡",
    "suzhou": "苏州",
    "online": "线上",
    "other": "其他",
}
MAX_DAYS = 366
MAX_FEED_ITEMS = 50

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


# ---------------------------------------------------------------------------
# RSS 2.0 / Atom 1.0
# ---------------------------------------------------------------------------

RSS_HEADERS = {"Cache-Control": "public, max-age=300"}


def _feed_title(category: str | None, campus: str | None, q: str | None) -> str:
    parts = ["泥车知道"]
    if category:
        parts.append(CATEGORY_NAMES.get(category, category))
    if campus:
        parts.append(CAMPUS_NAMES.get(campus, campus))
    if q:
        parts.append(f"“{q}”")
    return " · ".join(parts)


def _feed_link(category: str | None, campus: str | None, q: str | None) -> str:
    from urllib.parse import urlencode

    params = {k: v for k, v in (("category", category), ("campus", campus), ("q", q)) if v}
    return f"{rss.SITE_URL}/search" + (f"?{urlencode(params)}" if params else "")


async def _feed_items(
    session: AsyncSession | None,
    *,
    category: str | None,
    campus: str | None,
    q: str | None,
    limit: int,
) -> list[dict[str, object]]:
    """有关键词走搜索（排序更相关），否则按发布时间倒序。"""
    if q:
        result = await repo.search(session, q=q, category=category, campus=campus, page=1, page_size=limit)
    else:
        result = await repo.list_items(session, category=category, campus=campus, page=1, page_size=limit)
    return [item.model_dump() for item in result.items]


@router.get(
    "/feeds/rss.xml",
    summary="RSS 2.0 订阅源（可按分类/校区/关键词过滤）",
    response_class=Response,
    responses={200: {"content": {"application/rss+xml": {}}}},
)
async def rss_feed(
    request: Request,
    session: SessionDep,
    category: str | None = Query(default=None, description="分类 slug，如 lectures"),
    campus: str | None = Query(default=None, description="校区 slug，如 jiulonghu"),
    q: str | None = Query(default=None, description="关键词"),
    limit: int = Query(default=20, ge=1, le=MAX_FEED_ITEMS, description="条目数上限"),
) -> Response:
    items = await _feed_items(session, category=category, campus=campus, q=q, limit=limit)
    body = rss.rss(
        items,
        title=_feed_title(category, campus, q),
        link=_feed_link(category, campus, q),
        self_url=str(request.url),
        category_names=CATEGORY_NAMES,
        campus_names=CAMPUS_NAMES,
    )
    return Response(
        content=body,
        media_type="application/rss+xml; charset=utf-8",
        headers={**RSS_HEADERS, "Content-Disposition": 'inline; filename="nicheknow-rss.xml"'},
    )


@router.get(
    "/feeds/atom.xml",
    summary="Atom 1.0 订阅源（可按分类/校区/关键词过滤）",
    response_class=Response,
    responses={200: {"content": {"application/atom+xml": {}}}},
)
async def atom_feed(
    request: Request,
    session: SessionDep,
    category: str | None = Query(default=None, description="分类 slug，如 lectures"),
    campus: str | None = Query(default=None, description="校区 slug，如 jiulonghu"),
    q: str | None = Query(default=None, description="关键词"),
    limit: int = Query(default=20, ge=1, le=MAX_FEED_ITEMS, description="条目数上限"),
) -> Response:
    items = await _feed_items(session, category=category, campus=campus, q=q, limit=limit)
    body = rss.atom(
        items,
        title=_feed_title(category, campus, q),
        link=_feed_link(category, campus, q),
        self_url=str(request.url),
        category_names=CATEGORY_NAMES,
        campus_names=CAMPUS_NAMES,
    )
    return Response(
        content=body,
        media_type="application/atom+xml; charset=utf-8",
        headers={**RSS_HEADERS, "Content-Disposition": 'inline; filename="nicheknow-atom.xml"'},
    )
