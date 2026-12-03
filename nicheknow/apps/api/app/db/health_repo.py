"""来源健康度仓库：数据库优先，未配置/异常时回落内存演示数据。

与 user_repo / appeal_repo 同一套路：不 import pydantic，SQL 放在 health_sql，
这样 `verify_health.py` 能在无 FastAPI 依赖的机器上真跑。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from ..db import health_sql
from ..db.seed_data import SOURCES_RAW
from ..services import health

if TYPE_CHECKING:  # pragma: no cover - 仅类型检查时导入
    from sqlalchemy.ext.asyncio import AsyncSession

_MEM: dict[str, dict[str, Any]] = {}


def _iso_days_ago(days: float, now: datetime) -> str:
    return health.iso(now - timedelta(days=days))


def reset_memory(now: datetime | None = None) -> None:
    """演示数据：覆盖 5 种状态，便于离线跑通看板与筛选。"""
    now = now or datetime.now(health.TZ)
    _MEM.clear()
    for index, raw in enumerate(SOURCES_RAW):
        row = {
            "id": str(raw["id"]),
            "name": str(raw["name"]),
            "tier": str(raw.get("tier") or "C"),
            "platform": str(raw.get("platform") or "website"),
            "url": raw.get("url") or "",
            "is_active": 1,
            "last_ok_at": _iso_days_ago(1 + index % 3, now),
            "last_tried_at": _iso_days_ago(0.2, now),
            "last_error": "",
            "consecutive_failures": 0,
            "item_count": 1 + index % 4,
        }
        if index == 1:
            row.update(last_ok_at=_iso_days_ago(11, now), consecutive_failures=1, last_error="HTTP 502")
        elif index == 2:
            row.update(consecutive_failures=3, last_error="页面结构变化：找不到列表容器")
        elif index == 3:
            row.update(is_active=0)
        elif index == 4:
            row.update(last_ok_at=None, last_tried_at=None)
        _MEM[row["id"]] = row


def memory_rows() -> list[dict[str, Any]]:
    if not _MEM:
        reset_memory()
    return [dict(row) for row in _MEM.values()]


async def _fetch(session: Any) -> list[dict[str, Any]] | None:
    """执行列表 SQL；没有 session 或出错返回 None（调用方回落内存）。"""
    if session is None:
        return None
    try:
        from sqlalchemy import text

        result = await session.execute(text(health_sql.LIST_SQL))
        return [dict(row._mapping) for row in result]
    except Exception as exc:  # noqa: BLE001 - 数据库不可用就降级
        print(f"[warn] 来源健康度查询失败，回落演示数据：{exc}")
        return None


async def list_sources(session: "AsyncSession | None", *, now: datetime | None = None) -> list[dict[str, Any]]:
    rows = await _fetch(session)
    if rows is None:
        rows = memory_rows()
    cards = [health.assess(row, now=now) for row in rows]
    # 越该处理越靠前：连续失败 → 已暂停 → 长期未更新 → 从未成功 → 正常
    severity = {"failing": 0, "paused": 1, "stale": 2, "unknown": 3, "healthy": 4}
    cards.sort(key=lambda card: (severity.get(card["status"], 9), card["score"], card["id"]))
    return cards


async def stats(session: "AsyncSession | None", *, now: datetime | None = None) -> dict[str, Any]:
    rows = await _fetch(session) or memory_rows()
    return health.summarize(rows, now=now)


async def set_active(session: "AsyncSession | None", source_id: str, active: bool) -> bool:
    memory_rows()  # 确保内存演示数据就位
    row = _MEM.get(source_id)
    if row is None:
        return False
    row["is_active"] = 1 if active else 0
    if active:
        row["consecutive_failures"] = 0
    if session is not None:
        try:
            from sqlalchemy import text

            await session.execute(
                text(health_sql.SET_ACTIVE_SQL),
                {"id": source_id, "is_active": 1 if active else 0},
            )
            await session.commit()
        except Exception:  # noqa: BLE001 - 写库失败不影响演示态
            pass
    return True


def existing_ids() -> set[str]:
    return {row["id"] for row in memory_rows()}
