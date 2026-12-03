"""订阅提醒：把「订阅条件」与「即将开始的活动」做匹配，生成站内信。

设计取舍：
- **不做真正的推送**：邮件/微信模板消息需要账号与备案，MVP 先落「站内信 + 未读数」，
  这是所有渠道的上游；`channel` 字段已经预留 `email`，接 SMTP 时只改投递函数。
- **幂等**：同一订阅对同一场次只生成一条，靠 `notifications` 的唯一索引
  `(subscription_id, event_id)` 兜底，任务可安全重跑。
- **窗口**：默认 24 小时内开始的活动；频率字段（instant/daily/weekly）先只影响投递节奏，
  不影响匹配逻辑，避免过早引入调度复杂度。
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from ..db import notify_sql
from ..db.feed_repo import upcoming

if TYPE_CHECKING:  # 仅类型检查时导入：离线自检环境没有 SQLAlchemy
    from sqlalchemy.ext.asyncio import AsyncSession

WINDOW_HOURS = 24

# 进程内回落：未配置数据库时，「我的提醒」仍要有内容可看
_MEM: dict[str, list[dict[str, Any]]] = {}


def _now() -> datetime:
    return datetime.now().astimezone()


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _notification_id(subscription_id: str, event_id: str) -> str:
    return "ntf-" + hashlib.sha1(f"{subscription_id}|{event_id}".encode()).hexdigest()[:14]


def describe(event: dict[str, Any]) -> str:
    """提醒正文：时间 + 地点 + 需要报名的提示。"""
    parts: list[str] = []
    start = (event.get("start_at") or "").replace("T", " ")[:16]
    if start:
        parts.append(start)
    if event.get("campus") or event.get("venue"):
        parts.append(" · ".join(part for part in (event.get("campus"), event.get("venue")) if part))
    if event.get("need_signup"):
        parts.append("需要报名")
    return " ｜ ".join(parts) or "时间地点以原公告为准"


def matches(subscription: dict[str, Any], event: dict[str, Any]) -> bool:
    if subscription.get("category") and event.get("category") != subscription["category"]:
        return False
    if subscription.get("campus") and event.get("campus") != subscription["campus"]:
        return False
    keyword = (subscription.get("keyword") or "").strip().lower()
    if keyword:
        haystack = " ".join(
            str(event.get(field, "")) for field in ("title", "summary", "venue", "organizer")
        ).lower()
        if keyword not in haystack:
            return False
    return True


async def collect(
    session: AsyncSession | None, *, now: datetime | None = None
) -> list[dict[str, Any]]:
    """返回待投递列表（不写库），便于 CLI `--dry-run` 与测试。"""
    moment = now or _now()
    start_at = _iso(moment)
    until = _iso(moment + timedelta(hours=WINDOW_HOURS))
    events = await upcoming(session, start_at, until)

    subscriptions = await _active_subscriptions(session)
    pending: list[dict[str, Any]] = []
    for subscription in subscriptions:
        for event in events:
            if matches(subscription, event):
                pending.append({"subscription": subscription, "event": event})
    return pending


async def _active_subscriptions(session: AsyncSession | None) -> list[dict[str, Any]]:
    if session is not None:
        try:
            from sqlalchemy import text

            sql, params = notify_sql.active_subscriptions()
            result = await session.execute(text(sql), params)
            return [dict(row._mapping) for row in result]
        except Exception:  # noqa: BLE001
            pass
    # 回落：演示模式下用内存里已创建的订阅（若没有就基于种子造一条「讲座」订阅）
    from ..db import user_memory

    return user_memory.all_subscriptions()


async def run_digest(
    session: AsyncSession | None, *, now: datetime | None = None, dry_run: bool = False
) -> dict[str, Any]:
    """执行一轮提醒：返回 {created, skipped, window, items}。"""
    moment = now or _now()
    pending = await collect(session, now=moment)

    created = 0
    skipped = 0
    created_rows: list[dict[str, Any]] = []
    for entry in pending:
        subscription = entry["subscription"]
        event = entry["event"]
        notification_id = _notification_id(subscription["id"], event["event_id"])
        row = {
            "id": notification_id,
            "subscription_id": subscription["id"],
            "event_id": event["event_id"],
            "item_id": event["item_id"],
            "occur_date": event.get("occur_date"),
            "title": event.get("title", ""),
            "body": describe(event),
            "channel": "inapp",
            "status": "pending",
            "created_at": _iso(moment),
        }
        if dry_run:
            created_rows.append(row)
            created += 1
            continue

        ok = await _insert(session, subscription, row, moment)
        if ok:
            created += 1
            created_rows.append(row)
        else:
            skipped += 1

    return {
        "created": created,
        "skipped": skipped,
        "window_hours": WINDOW_HOURS,
        "items": created_rows,
    }


async def _insert(
    session: AsyncSession | None, subscription: dict[str, Any], row: dict[str, Any], now: datetime
) -> bool:
    if session is not None:
        try:
            from sqlalchemy import text

            sql, params = notify_sql.insert_notification(
                notification_id=row["id"],
                user_id=subscription["user_id"],
                subscription_id=row["subscription_id"],
                event_id=row["event_id"],
                item_id=row["item_id"],
                occur_date=row["occur_date"],
                title=row["title"],
                body=row["body"],
                channel=row["channel"],
                now=_iso(now),
            )
            result = await session.execute(text(sql), params)
            await session.commit()
            return bool(result.rowcount)
        except Exception:  # noqa: BLE001
            pass
    return _mem_insert(subscription["user_id"], row)


def _mem_insert(user_id: str, row: dict[str, Any]) -> bool:
    bucket = _MEM.setdefault(user_id, [])
    if any(item["subscription_id"] == row["subscription_id"] and item["event_id"] == row["event_id"] for item in bucket):
        return False
    bucket.append(dict(row))
    return True


async def list_for_user(
    session: AsyncSession | None, user_id: str, *, limit: int = 50
) -> list[dict[str, Any]]:
    if session is not None:
        try:
            from sqlalchemy import text

            sql, params = notify_sql.list_notifications(user_id, limit)
            result = await session.execute(text(sql), params)
            return [dict(row._mapping) for row in result]
        except Exception:  # noqa: BLE001
            pass
    return sorted(
        _MEM.get(user_id, []), key=lambda row: (row["created_at"], row["id"]), reverse=True
    )[:limit]


async def unread_count(session: AsyncSession | None, user_id: str) -> int:
    if session is not None:
        try:
            from sqlalchemy import text

            sql, params = notify_sql.unread_count(user_id)
            result = await session.execute(text(sql), params)
            return int(result.scalar_one() or 0)
        except Exception:  # noqa: BLE001
            pass
    return sum(1 for row in _MEM.get(user_id, []) if row["status"] in ("pending", "sent"))


async def mark_read(session: AsyncSession | None, user_id: str, notification_id: str) -> bool:
    if session is not None:
        try:
            from sqlalchemy import text

            sql, params = notify_sql.mark_read(user_id, notification_id, _iso(_now()))
            result = await session.execute(text(sql), params)
            await session.commit()
            return bool(result.rowcount)
        except Exception:  # noqa: BLE001
            pass
    for row in _MEM.get(user_id, []):
        if row["id"] == notification_id and row["status"] in ("pending", "sent"):
            row["status"] = "read"
            return True
    return False


def reset_memory() -> None:
    """自检脚本用：清空进程内提醒。"""
    _MEM.clear()
