"""公开的来源页数据：谁能被采、采了多少、最近一次成功是什么时候。

这是 `/sources` 页的数据源，面向普通读者而不是管理员，所以：
- 不暴露 `last_error` 的原文（可能含内部地址），只给状态徽标与一句话说明；
- 计数只算 `published` 条目，草稿不算「已收录」；
- 没有数据库时用种子数据回落，保证页面永远打得开。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

from ..db.seed_data import ITEMS_RAW, ITEM_SOURCE, SOURCES_RAW
from ..services import health

TZ = timezone(timedelta(hours=8))

RUN_STATUS_LABEL = {"ok": "入库 {n} 条", "empty": "无新条目", "failed": "抓取失败"}


def run_label(at: Any, status: Any, inserted: Any) -> str:
    """把最近一次采集压成一句人话；没有记录就返回空串（页面上不硬凑）。"""
    if not at:
        return ""
    try:
        moment = datetime.fromisoformat(str(at))
    except ValueError:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=TZ)
    stamp = moment.astimezone(TZ).strftime("%m-%d %H:%M")
    pattern = RUN_STATUS_LABEL.get(str(status or ""))
    if pattern is None:
        return stamp
    return f"{stamp} · " + pattern.format(n=int(inserted or 0))

if TYPE_CHECKING:  # pragma: no cover
    from sqlalchemy.ext.asyncio import AsyncSession

ORG_TYPE_LABEL = {
    "university": "校级",
    "department": "院系/部处",
    "student_org": "学生组织",
    "other": "其他",
}

PLATFORM_LABEL = {
    "website": "官网",
    "wechat_org": "机构公众号",
    "rss": "RSS",
    "manual": "人工录入",
}

STATUS_LABEL = {
    "healthy": "正常更新",
    "stale": "更新变慢",
    "failing": "抓取失败",
    "paused": "已暂停",
    "unknown": "待首次抓取",
}

STATUS_HINT = {
    "healthy": "",
    "stale": "最近一次成功距今超过该来源等级的更新窗口",
    "failing": "连续失败达到阈值，会自动暂停并等待人工检查",
    "paused": "已停止抓取；可能是自动暂停，也可能是人工下线",
    "unknown": "还没有成功抓取过，接入后等待首轮运行",
}


def _seed_rows() -> list[dict[str, Any]]:
    from ..db import run_repo  # 延迟导入：run_repo 只依赖 services.runs，避免顶层成环

    demo_runs = run_repo.latest_by_source()
    counts: dict[str, int] = {}
    published = {str(item["id"]) for item in ITEMS_RAW if item.get("status", "published") == "published"}
    for item_id, source_id in ITEM_SOURCE.items():
        if item_id in published:
            counts[str(source_id)] = counts.get(str(source_id), 0) + 1

    rows: list[dict[str, Any]] = []
    for raw in SOURCES_RAW:
        source_id = str(raw["id"])
        demo = demo_runs.get(source_id) or {}
        rows.append(
            {
                "id": source_id,
                "name": str(raw["name"]),
                "org_type": str(raw.get("org_type") or "department"),
                "tier": str(raw.get("tier") or "C"),
                "platform": str(raw.get("platform") or "website"),
                "url": raw.get("url") or "",
                "is_active": 1,
                "last_ok_at": None,
                "consecutive_failures": 0,
                "item_count": counts.get(source_id, 0),
                "sort_order": int(raw.get("sort_order") or 0),
                "last_run_at": demo.get("started_at"),
                "last_run_status": demo.get("status") or "",
                "last_run_inserted": demo.get("inserted") or 0,
            }
        )
    return rows


def present(row: dict[str, Any]) -> dict[str, Any]:
    card = health.assess(
        {
            "id": row.get("id"),
            "name": row.get("name"),
            "tier": row.get("tier"),
            "platform": row.get("platform"),
            "url": row.get("url"),
            "is_active": row.get("is_active", 1),
            "last_ok_at": row.get("last_ok_at"),
            "consecutive_failures": row.get("consecutive_failures", 0),
        }
    )
    status = str(card["status"])
    return {
        "id": str(row.get("id") or ""),
        "name": str(row.get("name") or ""),
        "org_type": str(row.get("org_type") or "department"),
        "org_type_label": ORG_TYPE_LABEL.get(str(row.get("org_type") or ""), "其他"),
        "tier": str(row.get("tier") or "C"),
        "platform": str(row.get("platform") or "website"),
        "platform_label": PLATFORM_LABEL.get(str(row.get("platform") or ""), "其他"),
        "url": str(row.get("url") or ""),
        "item_count": int(row.get("item_count") or 0),
        "status": status,
        "status_label": STATUS_LABEL.get(status, status),
        "status_hint": STATUS_HINT.get(status, ""),
        "last_ok_at": row.get("last_ok_at") or "",
        "score": int(card.get("score") or 0),
        "sort_order": int(row.get("sort_order") or 0),
        "last_run_at": str(row.get("last_run_at") or ""),
        "last_run_status": str(row.get("last_run_status") or ""),
        "last_run_label": run_label(
            row.get("last_run_at"), row.get("last_run_status"), row.get("last_run_inserted")
        ),
    }


def _tally(cards: list[dict[str, Any]]) -> dict[str, Any]:
    active = [c for c in cards if c["status"] != "paused"]
    by_tier: dict[str, int] = {}
    for card in cards:
        by_tier[card["tier"]] = by_tier.get(card["tier"], 0) + 1
    return {
        "total": len(cards),
        "active": len(active),
        "healthy": sum(1 for c in cards if c["status"] == "healthy"),
        "attention": sum(1 for c in cards if c["status"] in {"stale", "failing", "paused"}),
        "pending": sum(1 for c in cards if c["status"] == "unknown"),
        "items": sum(c["item_count"] for c in cards),
        "by_tier": by_tier,
    }


async def list_sources(session: "AsyncSession | None") -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if session is not None:
        from sqlalchemy import text

        from ..db import source_sql

        try:
            result = await session.execute(text(source_sql.PUBLIC_LIST_SQL))
            rows = [dict(mapping) for mapping in result.mappings().all()]
        except Exception:  # noqa: BLE001 - 读不到就退回演示数据，页面不能白屏
            rows = []

    if not rows:
        rows = _seed_rows()

    cards = sorted((present(row) for row in rows), key=lambda c: (c["sort_order"], c["id"]))
    return {"items": cards, "stats": _tally(cards)}

RUN_STATUS_TEXT = {"ok": "入库成功", "empty": "无新条目", "failed": "抓取失败"}


def present_run(row: dict) -> dict:
    """公开的运行记录：不暴露 error 原文（可能含内网地址或堆栈）。"""
    status = str(row.get("status") or "empty")
    started = str(row.get("started_at") or "")
    label = ""
    if started:
        try:
            label = datetime.fromisoformat(started).astimezone(TZ).strftime("%m-%d %H:%M")
        except ValueError:
            label = ""
    return {
        "id": str(row.get("id") or ""),
        "started_at": started,
        "started_label": label,
        "status": status,
        "status_label": RUN_STATUS_TEXT.get(status, status),
        "fetched": int(row.get("fetched") or 0),
        "inserted": int(row.get("inserted") or 0),
        "duplicates": int(row.get("duplicates") or 0),
        "rejected": int(row.get("rejected") or 0),
        "duration_ms": int(row.get("duration_ms") or 0),
    }
