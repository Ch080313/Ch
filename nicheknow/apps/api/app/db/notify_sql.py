"""订阅提醒（站内信）的参数化 SQL。"""

from __future__ import annotations

from typing import Any


def _stmt(query: str, **params: Any) -> tuple[str, dict[str, Any]]:
    return query, params


def active_subscriptions() -> tuple[str, dict[str, Any]]:
    """所有开启中的订阅（提醒任务按此扫描候选场次）。"""
    return _stmt(
        """
        SELECT id, user_id, category, campus, keyword, frequency
        FROM subscriptions
        WHERE is_active = 1
        ORDER BY created_at
        """.strip()
    )


def insert_notification(
    *,
    notification_id: str,
    user_id: str,
    subscription_id: str,
    event_id: str,
    item_id: str,
    occur_date: str | None,
    title: str,
    body: str,
    channel: str,
    now: str,
) -> tuple[str, dict[str, Any]]:
    """幂等：同一订阅 + 同一场次只写一次（唯一索引兜底）。"""
    return _stmt(
        """
        INSERT INTO notifications
            (id, user_id, subscription_id, event_id, item_id, occur_date,
             title, body, channel, status, created_at)
        VALUES
            (:id, :user_id, :subscription_id, :event_id, :item_id, :occur_date,
             :title, :body, :channel, 'pending', :now)
        ON CONFLICT (subscription_id, event_id) DO NOTHING
        """.strip(),
        id=notification_id,
        user_id=user_id,
        subscription_id=subscription_id,
        event_id=event_id,
        item_id=item_id,
        occur_date=occur_date,
        title=title,
        body=body,
        channel=channel,
        now=now,
    )


def list_notifications(user_id: str, limit: int = 50) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        SELECT id, subscription_id, event_id, item_id, occur_date, title, body,
               channel, status, created_at, sent_at
        FROM notifications
        WHERE user_id = :user_id
        ORDER BY created_at DESC, id DESC
        LIMIT :limit
        """.strip(),
        user_id=user_id,
        limit=max(1, min(limit, 200)),
    )


def unread_count(user_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        "SELECT COUNT(*) AS total FROM notifications WHERE user_id = :user_id AND status IN ('pending', 'sent')",
        user_id=user_id,
    )


def mark_read(user_id: str, notification_id: str, now: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        UPDATE notifications
        SET status = 'read', sent_at = COALESCE(sent_at, :now)
        WHERE id = :id AND user_id = :user_id AND status IN ('pending', 'sent')
        """.strip(),
        id=notification_id,
        user_id=user_id,
        now=now,
    )


def mark_all_read(user_id: str, now: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        "UPDATE notifications SET status = 'read', sent_at = COALESCE(sent_at, :now) WHERE user_id = :user_id AND status IN ('pending', 'sent')",
        user_id=user_id,
        now=now,
    )
