"""办事指南仓库：DB 优先，未配置/异常时回落种子数据（演示模式可用）。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..services import guide as svc
from . import guide_sql as sql
from .guide_seed import GUIDES_RAW


def _row(row: Any) -> dict[str, Any]:
    return svc.normalize(dict(row._mapping))  # type: ignore[arg-type]


def _fallback() -> list[dict[str, Any]]:
    return [svc.normalize(dict(g)) for g in GUIDES_RAW]


async def list_guides(
    session: AsyncSession | None,
    *,
    q: str = "",
    category: str | None = None,
    campus: str | None = None,
    dept: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict[str, Any]], int]:
    """返回 (当前页, 总数)。有关键词时在应用层精排（标题权重高于正文）。"""
    offset = (page - 1) * page_size
    if session is None:
        rows = svc.search(_fallback(), q, category=category, campus=campus, limit=10_000)
        if dept:
            rows = [row for row in rows if row.get("dept") == dept]
        return rows[offset : offset + page_size], len(rows)

    params: dict[str, Any] = {"category": category, "campus": campus, "dept": dept}
    try:
        if q.strip():
            params.update({"kw": sql.like_term(q), "limit": page_size, "offset": offset})
            total = int((await session.execute(text(sql.SEARCH_COUNT_SQL), params)).scalar_one())
            result = await session.execute(text(sql.SEARCH_SQL), params)
        else:
            params.update({"limit": page_size, "offset": offset})
            total = int((await session.execute(text(sql.COUNT_SQL), params)).scalar_one())
            result = await session.execute(text(sql.LIST_SQL), params)
        rows = [_row(row) for row in result]
        if q.strip():
            # SQL 只做粗筛，精排与去噪在这里做（与内存回落同一套打分）
            rows = svc.search(rows, q, category=None, campus=None, limit=page_size)
        return rows, total
    except Exception:  # noqa: BLE001 - 演示环境没有建表时回落到种子数据
        rows = svc.search(_fallback(), q, category=category, campus=campus, limit=10_000)
        return rows[offset : offset + page_size], len(rows)


async def get_guide(session: AsyncSession | None, slug: str) -> dict[str, Any] | None:
    if session is None:
        for guide in _fallback():
            if guide["slug"] == slug:
                return guide
        return None
    try:
        result = await session.execute(text(sql.BY_SLUG_SQL), {"slug": slug})
        row = result.first()
        return _row(row) if row else None
    except Exception:  # noqa: BLE001
        for guide in _fallback():
            if guide["slug"] == slug:
                return guide
        return None

async def siblings(session, slug: str, *, limit: int = 3) -> list[dict]:
    """同一部门/类目/校区的其他指南（无库时用种子）。"""
    from ..services import guide as svc

    target = await get_guide(session, slug)
    if target is None:
        return []
    rows, _ = await list_guides(session, page_size=500)
    return svc.siblings(target, rows, limit=limit)

async def dept_facets(session: AsyncSession | None) -> list[dict[str, Any]]:
    """按部门的指南数量，供筛选 chip 用（只给有时效内容的部门）。"""
    if session is None:
        rows = _fallback()
        counts: dict[str, int] = {}
        for row in rows:
            dept = str(row.get("dept") or "")
            if dept:
                counts[dept] = counts.get(dept, 0) + 1
        return [
            {"dept": dept, "count": count}
            for dept, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

    try:
        result = await session.execute(text(sql.DEPT_SQL))
        return [{"dept": str(r._mapping["dept"]), "count": int(r._mapping["n"])} for r in result]
    except Exception:
        return await dept_facets(None)
