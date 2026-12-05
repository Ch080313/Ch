"""进程内实现（演示模式）。

当 `DATABASE_URL` 为空或数据库不可用时，收藏 / 订阅 / 举报落到这里：
进程重启即清空，但接口行为与数据库版本一致，前端可以完整走一遍交互。

刻意不依赖 SQLAlchemy / pydantic，`tools/verify_user.py` 用标准库直接验证。
"""

from __future__ import annotations

import threading
from typing import Any

_LOCK = threading.Lock()

_USERS: dict[str, dict[str, Any]] = {}
_FAVORITES: dict[str, list[str]] = {}
_SUBSCRIPTIONS: dict[str, list[dict[str, Any]]] = {}
_REPORTS: dict[str, list[dict[str, Any]]] = {}


def reset() -> None:
    """测试用：清空内存状态。"""
    with _LOCK:
        _USERS.clear()
        _FAVORITES.clear()
        _SUBSCRIPTIONS.clear()
        _REPORTS.clear()


def ensure_user(user_id: str, client_id: str, now: str) -> None:
    with _LOCK:
        _USERS.setdefault(user_id, {"id": user_id, "client_id": client_id, "created_at": now})


def user_count() -> int:
    with _LOCK:
        return len(_USERS)


# ---- 收藏 ----


def favorite_ids(user_id: str) -> list[str]:
    with _LOCK:
        return list(_FAVORITES.get(user_id, []))


def set_favorite(user_id: str, item_id: str, on: bool, *, limit: int = 100) -> None:
    with _LOCK:
        bucket = _FAVORITES.setdefault(user_id, [])
        if on and item_id not in bucket:
            bucket.insert(0, item_id)
            del bucket[max(1, limit):]
        elif not on and item_id in bucket:
            bucket.remove(item_id)


def has_favorite(user_id: str, item_id: str) -> bool:
    with _LOCK:
        return item_id in _FAVORITES.get(user_id, [])


# ---- 订阅 ----


def subscriptions(user_id: str) -> list[dict[str, Any]]:
    with _LOCK:
        return [dict(s) for s in _SUBSCRIPTIONS.get(user_id, [])]


def add_subscription(user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        _SUBSCRIPTIONS.setdefault(user_id, []).insert(0, dict(payload))
    return payload


def remove_subscription(user_id: str, sub_id: str) -> bool:
    with _LOCK:
        bucket = _SUBSCRIPTIONS.get(user_id, [])
        kept = [s for s in bucket if s["id"] != sub_id]
        _SUBSCRIPTIONS[user_id] = kept
        return len(kept) != len(bucket)


def all_subscriptions() -> list[dict[str, Any]]:
    """提醒任务用：所有用户的订阅（带 user_id），演示模式也能跑通。"""
    with _LOCK:
        rows: list[dict[str, Any]] = []
        for user_id, bucket in _SUBSCRIPTIONS.items():
            for sub in bucket:
                if sub.get("is_active", 1):
                    rows.append({**dict(sub), "user_id": user_id})
        return rows


# ---- 举报 ----


def add_report(client_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        _REPORTS.setdefault(client_id, []).insert(0, dict(payload))
    return payload


def reports_of(client_id: str) -> list[dict[str, Any]]:
    with _LOCK:
        return [dict(r) for r in _REPORTS.get(client_id, [])]
