"""个人向数据仓库：收藏 / 订阅 / 举报。

与 `db/repo.py` 同一套路：数据库可用时走参数化 SQL，未配置（`DATABASE_URL` 为空）
或查询异常时回落到 `db/user_memory.py` 的进程内实现，让演示模式也能完整交互。
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .. import mock
from . import user_memory
from . import user_sql as usql
from .repo import _dt, _fetch, row_to_item
from .seed_data import CATEGORIES_RAW

logger = logging.getLogger(__name__)

TZ = ZoneInfo("Asia/Shanghai")

_CATEGORY_NAMES = {str(c["slug"]): str(c["name"]) for c in CATEGORIES_RAW}
_CAMPUS_NAMES = {
    "sipailou": "四牌楼",
    "jiulonghu": "九龙湖",
    "dingjiaqiao": "丁家桥",
    "wuxi": "无锡",
    "suzhou": "苏州",
    "online": "线上",
    "other": "其他",
}


def now_iso() -> str:
    return datetime.now(tz=TZ).isoformat(timespec="seconds")


def client_user_id(client_id: str) -> str:
    """访客主键：由 client_id 派生，同一浏览器稳定、且不可反推原始标识。"""
    return "u-" + hashlib.sha1(client_id.encode("utf-8")).hexdigest()[:16]


async def _item_or_none(session: AsyncSession | None, item_id: str) -> Any:
    rows = await _fetch(session, ("SELECT id FROM items WHERE id = :id", {"id": item_id}))
    if rows is None:
        return next((i for i in mock.ITEMS if i.id == item_id), None)
    return rows[0] if rows else None


# ---- 身份 ----


async def ensure_user(session: AsyncSession | None, client_id: str) -> str:
    user_id = client_user_id(client_id)
    user_memory.ensure_user(user_id, client_id, now_iso())
    if session is not None:
        query, params = usql.upsert_user(user_id, client_id, now_iso())
        try:
            await session.execute(text(query), params)
            if on:
                trim_query, trim_params = usql.trim_favorites(user_id, keep=ITEM_FAVORITES_LIMIT)
                await session.execute(text(trim_query), trim_params)
            await session.commit()
        except Exception as exc:  # noqa: BLE001 - 演示模式不阻塞
            logger.warning("访客用户落库失败，使用内存身份：%s", exc)
            await session.rollback()
    return user_id


# ---- 收藏 ----


async def list_favorites(session: AsyncSession | None, client_id: str) -> list[dict[str, Any]]:
    user_id = client_user_id(client_id)
    rows = await _fetch(session, usql.list_favorites(user_id))
    if rows is None:
        out: list[dict[str, Any]] = []
        for item_id in user_memory.favorite_ids(user_id):
            item = next((i for i in mock.ITEMS if i.id == item_id), None)
            if item is not None:
                out.append({"item": item.model_dump(), "favorited_at": now_iso()})
        return out
    return [
        {"item": row_to_item(r).model_dump(), "favorited_at": _dt(r.get("favorited_at"))}
        for r in rows
    ]


async def set_favorite(session: AsyncSession | None, client_id: str, item_id: str, on: bool) -> bool:
    if await _item_or_none(session, item_id) is None:
        raise LookupError(item_id)
    user_id = client_user_id(client_id)
    user_memory.set_favorite(user_id, item_id, on, limit=ITEM_FAVORITES_LIMIT)
    if session is not None:
        query, params = (
            usql.add_favorite(user_id, item_id, now_iso())
            if on
            else usql.remove_favorite(user_id, item_id)
        )
        try:
            await session.execute(text(query), params)
            await session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("收藏写入失败，已保留内存状态：%s", exc)
            await session.rollback()
    return on


async def is_favorite(session: AsyncSession | None, client_id: str, item_id: str) -> bool:
    user_id = client_user_id(client_id)
    rows = await _fetch(session, usql.get_favorite(user_id, item_id))
    if rows is None:
        return user_memory.has_favorite(user_id, item_id)
    return bool(rows)


# ---- 订阅 ----


def _sub_id(client_id: str, category: str | None, campus: str | None, keyword: str | None) -> str:
    raw = "|".join([client_id, category or "", campus or "", keyword or ""])
    return "sub-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _sub_title(category: str | None, campus: str | None, keyword: str | None) -> str:
    """订阅标题用中文名，避免前端展示成 lectures/sipailou 这类 slug。"""
    parts = [
        _CATEGORY_NAMES.get(category, category or ""),
        _CAMPUS_NAMES.get(campus, campus or ""),
        keyword or "",
    ]
    return " · ".join(p for p in parts if p) or "全部更新"


async def list_subscriptions(session: AsyncSession | None, client_id: str) -> list[dict[str, Any]]:
    user_id = client_user_id(client_id)
    rows = await _fetch(session, usql.list_subscriptions(user_id))
    if rows is None:
        return user_memory.subscriptions(user_id)
    out: list[dict[str, Any]] = []
    for r in rows:
        category = r.get("category")
        campus = r.get("campus")
        keyword = r.get("keyword")
        out.append(
            {
                "id": r["id"],
                "category": category,
                "campus": campus,
                "keyword": keyword,
                "frequency": r["frequency"],
                "is_active": bool(r["is_active"]),
                "created_at": _dt(r.get("created_at")),
                "title": _sub_title(category, campus, keyword),
            }
        )
    return out


async def create_subscription(
    session: AsyncSession | None,
    client_id: str,
    *,
    category: str | None,
    campus: str | None,
    keyword: str | None,
    frequency: str = "daily",
) -> dict[str, Any]:
    """同一「分类 + 校区 + 关键词」只保留一条订阅（幂等重放）。"""
    user_id = client_user_id(client_id)
    keyword = (keyword or "").strip() or None
    for sub in await list_subscriptions(session, client_id):
        if sub["category"] == category and sub["campus"] == campus and sub["keyword"] == keyword:
            return sub

    payload = {
        "id": _sub_id(client_id, category, campus, keyword),
        "category": category,
        "campus": campus,
        "keyword": keyword,
        "frequency": frequency,
        "is_active": True,
        "created_at": now_iso(),
        "title": _sub_title(category, campus, keyword),
    }
    user_memory.add_subscription(user_id, payload)
    if session is not None:
        query, params = usql.insert_subscription(
            payload["id"],
            user_id,
            category=category,
            campus=campus,
            keyword=keyword,
            frequency=frequency,
            now=payload["created_at"],
        )
        try:
            await session.execute(text(query), params)
            await session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("订阅写入失败，已保留内存状态：%s", exc)
            await session.rollback()
    return payload


async def delete_subscription(session: AsyncSession | None, client_id: str, sub_id: str) -> bool:
    user_id = client_user_id(client_id)
    removed = user_memory.remove_subscription(user_id, sub_id)
    if session is not None:
        query, params = usql.delete_subscription(user_id, sub_id)
        try:
            result = await session.execute(text(query), params)
            await session.commit()
            removed = bool(result.rowcount)
        except Exception as exc:  # noqa: BLE001
            logger.warning("订阅删除失败：%s", exc)
            await session.rollback()
    return removed


# ---- 举报 ----


async def create_report(
    session: AsyncSession | None,
    client_id: str,
    *,
    item_id: str,
    reason: str,
    detail: str = "",
    contact: str | None = None,
) -> dict[str, Any]:
    if await _item_or_none(session, item_id) is None:
        raise LookupError(item_id)
    report_id = "rep-" + hashlib.sha1(f"{client_id}|{item_id}|{now_iso()}".encode()).hexdigest()[:12]
    payload = {
        "id": report_id,
        "item_id": item_id,
        "reason": reason,
        "detail": detail,
        "contact": contact,
        "status": "open",
        "created_at": now_iso(),
    }
    user_memory.add_report(client_id, payload)
    if session is not None:
        query, params = usql.insert_report(
            report_id,
            item_id,
            client_id=client_id,
            user_id=client_user_id(client_id),
            reason=reason,
            detail=detail,
            contact=contact,
            now=payload["created_at"],
        )
        try:
            await session.execute(text(query), params)
            await session.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("举报写入失败，已保留内存状态：%s", exc)
            await session.rollback()
    return payload


async def list_reports(session: AsyncSession | None, client_id: str) -> list[dict[str, Any]]:
    rows = await _fetch(session, usql.list_reports(client_id))
    if rows is None:
        return user_memory.reports_of(client_id)
    return [
        {
            "id": r["id"],
            "item_id": r["item_id"],
            "reason": r["reason"],
            "detail": r["detail"] or "",
            "contact": r.get("contact"),
            "status": r["status"],
            "created_at": _dt(r.get("created_at")),
        }
        for r in rows
    ]


async def summary(session: AsyncSession | None, client_id: str) -> dict[str, Any]:
    favorites = await list_favorites(session, client_id)
    subscriptions = await list_subscriptions(session, client_id)
    reports = await list_reports(session, client_id)
    return {
        "client_id": client_id,
        "favorites": len(favorites),
        "subscriptions": len(subscriptions),
        "reports": len(reports),
    }


# ---- 指南收藏（数据库或内存回落） ----

try:  # 离线自检环境没有 pydantic-settings，配置读不到就退回默认值
    from ..core.config import settings as _settings

    _GUIDE_LIMIT = int(getattr(_settings, "guide_favorite_limit", 30) or 30)
except Exception:  # noqa: BLE001
    _GUIDE_LIMIT = 30

MAX_GUIDE_FAVORITES = max(1, _GUIDE_LIMIT)

try:  # 同上：离线环境没有配置模块
    ITEM_FAVORITES_LIMIT = max(1, int(getattr(_settings, "item_favorite_limit", 100) or 100))
except Exception:  # noqa: BLE001
    ITEM_FAVORITES_LIMIT = 100

_MEM_GUIDE_FAVS: dict[str, list[str]] = {}


def _guide_card(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "slug": row["slug"],
        "title": row["title"],
        "dept": row.get("dept") or "",
        "category": row.get("category") or "",
        "campus": row.get("campus") or "",
        "duration": row.get("duration") or "",
        "fee": row.get("fee") or "",
        "favorited_at": row.get("favorited_at") or "",
    }


async def guide_favorites(session: Any, client_id: str) -> list[dict[str, Any]]:
    user_id = client_user_id(client_id)
    if session is not None:
        try:
            sql, params = usql.list_guide_favorites(user_id)
            rows = await _rows(session, sql, params)
            return [_guide_card(dict(r)) for r in rows]
        except Exception as exc:  # noqa: BLE001 演示模式不应该 500
            _warn("guide favorites list", exc)
    slugs = _MEM_GUIDE_FAVS.get(user_id, [])
    fallback = []
    for slug in slugs:
        for g in GUIDES_RAW:
            if g["slug"] == slug:
                fallback.append(_guide_card(g | {"favorited_at": ""}))
                break
    return fallback


async def set_guide_favorite(session: Any, client_id: str, slug: str, on: bool) -> bool:
    user_id = client_user_id(client_id)
    if session is not None:
        try:
            if on:
                sql, params = usql.add_guide_favorite(user_id, slug, now_iso())
            else:
                sql, params = usql.remove_guide_favorite(user_id, slug)
            await _exec(session, sql, params)
            if on:
                trim_sql, trim_params = usql.trim_guide_favorites(user_id, keep=MAX_GUIDE_FAVORITES)
                await _exec(session, trim_sql, trim_params)
            await session.commit()
            return on
        except Exception as exc:  # noqa: BLE001
            _warn("guide favorite toggle", exc)
            await session.rollback()
    book = _MEM_GUIDE_FAVS.setdefault(user_id, [])
    if on and slug not in book:
        book.insert(0, slug)
    elif not on and slug in book:
        book.remove(slug)
    del book[MAX_GUIDE_FAVORITES:]
    return on


async def is_guide_favorite(session: Any, client_id: str, slug: str) -> bool:
    user_id = client_user_id(client_id)
    if session is not None:
        try:
            sql, params = usql.get_guide_favorite(user_id, slug)
            rows = await _rows(session, sql, params)
            return bool(rows)
        except Exception as exc:  # noqa: BLE001
            _warn("guide favorite check", exc)
    return slug in _MEM_GUIDE_FAVS.get(user_id, [])
