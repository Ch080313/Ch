"""相关推荐的取数层：只负责拿池子，排序规则在 services/related.py。

两点刻意设计：
1. 顶层不 import SQLAlchemy / pydantic —— 演示模式与自检脚本都能直接 import；
2. `session is None` 时走种子数据（纯 dict），所以没有数据库也有「相关条目」可看。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..services import related as svc
from .guide_seed import GUIDES_RAW
from .seed_data import ITEMS_RAW

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查时导入
    from sqlalchemy.ext.asyncio import AsyncSession


def _seed_items() -> list[dict[str, Any]]:
    return [dict(row) for row in ITEMS_RAW]


def _seed_guides() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw in GUIDES_RAW:
        row = dict(raw)
        for key in ("materials", "steps", "keywords"):
            value = row.get(key)
            row[key] = value if isinstance(value, list) else []
        out.append(row)
    return out


def _find(rows: list[dict[str, Any]], key: str, value: str) -> dict[str, Any] | None:
    for row in rows:
        if str(row.get(key)) == value:
            return row
    return None


async def related_items(
    session: AsyncSession | None, item_id: str, *, limit: int = 4
) -> list[dict[str, Any]]:
    if session is None:
        pool = _seed_items()
        target = _find(pool, "id", item_id)
        return svc.rank_items(target, pool, limit=limit) if target else []

    from . import repo as item_repo  # 延迟导入：避免无 SQLAlchemy 环境 import 失败

    target = await item_repo.get_item(session, item_id)
    if target is None:
        return []
    pool = await item_repo.pool(session, limit=400)
    return svc.rank_items(target, pool, limit=limit)


async def related_guides(
    session: AsyncSession | None, item_id: str, *, limit: int = 3
) -> list[dict[str, Any]]:
    if session is None:
        items = _seed_items()
        target = _find(items, "id", item_id)
        return svc.rank_guides(target, _seed_guides(), limit=limit) if target else []

    from . import repo as item_repo
    from . import guide_repo

    target = await item_repo.get_item(session, item_id)
    if target is None:
        return []
    guides, _ = await guide_repo.list_guides(session, page_size=100)
    return svc.rank_guides(target, guides, limit=limit)


async def items_for_guide(
    session: AsyncSession | None, slug: str, *, limit: int = 4
) -> list[dict[str, Any]]:
    if session is None:
        guide = _find(_seed_guides(), "slug", slug)
        return svc.rank_items_for_guide(guide, _seed_items(), limit=limit) if guide else []

    from . import repo as item_repo
    from . import guide_repo

    guide = await guide_repo.get_guide(session, slug)
    if guide is None:
        return []
    pool = await item_repo.pool(session, limit=400)
    return svc.rank_items_for_guide(guide, pool, limit=limit)

async def nearby_items(
    session: AsyncSession | None, item_id: str, *, limit: int = 3
) -> list[dict[str, Any]]:
    """同校区的其他安排：演示模式与服务模式走同一套规则。"""
    if session is None:
        pool = _seed_items()
        target = _find(pool, "id", item_id)
        return svc.nearby(target, pool, limit=limit) if target else []

    from . import repo as item_repo

    target = await item_repo.get_item(session, item_id)
    if target is None:
        return []
    pool = await item_repo.pool(session, limit=400)
    return svc.nearby(target, pool, limit=limit)
