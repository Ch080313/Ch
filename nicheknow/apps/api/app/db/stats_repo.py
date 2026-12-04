"""看板取数：数据库有就用数据库，没有就用演示种子，口径始终是 stats.build_stats。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from . import guide_repo, repo, source_repo
from .seed_data import CATEGORIES_RAW
from ..services import stats as stats_service

if TYPE_CHECKING:  # pragma: no cover
    from sqlalchemy.ext.asyncio import AsyncSession

CATEGORY_NAMES = {str(c["slug"]): str(c["name"]) for c in CATEGORIES_RAW}


async def build(session: "AsyncSession | None", *, now: Any = None) -> dict[str, Any]:
    items = await repo.pool(session, limit=5000)
    guides, _ = await guide_repo.list_guides(session, page_size=5000)
    source_page = await source_repo.list_sources(session)

    cards = source_page.get("cards", []) if isinstance(source_page, dict) else []
    sources = [
        {
            "id": card.get("id", ""),
            "name": card.get("name", ""),
            "is_active": 1 if card.get("is_active", True) else 0,
            "item_count": card.get("item_count", 0),
        }
        for card in cards
    ]

    return stats_service.build_stats(
        items,
        guides,
        sources,
        now=now,
        category_names=CATEGORY_NAMES,
    )
