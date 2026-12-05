"""个人向数据（收藏 / 订阅 / 举报）的参数化 SQL。

与 `db/sql.py` 同一约定：这里只有**字符串 + 参数字典**，不依赖 SQLAlchemy，
因此 `tools/verify_user.py` 能拿标准库 sqlite3 原样跑一遍，Postgres 上行为一致。
"""

from __future__ import annotations

from typing import Any


def _stmt(query: str, **params: Any) -> tuple[str, dict[str, Any]]:
    return query, params


# ---- 访客身份 ----


def upsert_user(user_id: str, client_id: str, now: str) -> tuple[str, dict[str, Any]]:
    """按 id 幂等建访客用户；重复调用不会报错，也不会覆盖 created_at。"""
    return _stmt(
        """
        INSERT INTO users (id, client_id, email, display_name, digest_opt_in, created_at)
        VALUES (:id, :client_id, NULL, '', 0, :now)
        ON CONFLICT (id) DO NOTHING
        """.strip(),
        id=user_id,
        client_id=client_id,
        now=now,
    )


def get_user_by_client(client_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt("SELECT id, client_id, created_at FROM users WHERE client_id = :client_id", client_id=client_id)


# ---- 收藏 ----


def list_favorites(user_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        SELECT i.id, i.title, i.kind, i.category, i.summary, i.organizer, i.venue, i.campus,
               i.starts_at, i.ends_at, i.published_at, i.need_signup, i.signup_url,
               i.source_name, i.source_url, i.is_official, i.tags,
               f.created_at AS favorited_at
        FROM favorites AS f
        JOIN items AS i ON i.id = f.item_id
        WHERE f.user_id = :user_id
        ORDER BY f.created_at DESC, i.published_at DESC
        """.strip(),
        user_id=user_id,
    )


def add_favorite(user_id: str, item_id: str, now: str) -> tuple[str, dict[str, Any]]:
    """幂等：重复收藏不报错（前端按钮可安全重放）。"""
    return _stmt(
        """
        INSERT INTO favorites (user_id, item_id, created_at)
        VALUES (:user_id, :item_id, :now)
        ON CONFLICT (user_id, item_id) DO NOTHING
        """.strip(),
        user_id=user_id,
        item_id=item_id,
        now=now,
    )


def remove_favorite(user_id: str, item_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt("DELETE FROM favorites WHERE user_id = :user_id AND item_id = :item_id", user_id=user_id, item_id=item_id)


def get_favorite(user_id: str, item_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        "SELECT item_id FROM favorites WHERE user_id = :user_id AND item_id = :item_id",
        user_id=user_id,
        item_id=item_id,
    )


# ---- 订阅（分类 / 校区 / 关键词） ----


def list_subscriptions(user_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        SELECT id, category, campus, keyword, frequency, is_active, created_at
        FROM subscriptions
        WHERE user_id = :user_id
        ORDER BY created_at DESC
        """.strip(),
        user_id=user_id,
    )


def insert_subscription(
    sub_id: str,
    user_id: str,
    *,
    category: str | None,
    campus: str | None,
    keyword: str | None,
    frequency: str,
    now: str,
) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        INSERT INTO subscriptions (id, user_id, category, campus, keyword, frequency, is_active, created_at)
        VALUES (:id, :user_id, :category, :campus, :keyword, :frequency, 1, :now)
        """.strip(),
        id=sub_id,
        user_id=user_id,
        category=category,
        campus=campus,
        keyword=keyword,
        frequency=frequency,
        now=now,
    )


def delete_subscription(user_id: str, sub_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        "DELETE FROM subscriptions WHERE user_id = :user_id AND id = :id",
        user_id=user_id,
        id=sub_id,
    )


def get_subscription(user_id: str, sub_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt("SELECT id FROM subscriptions WHERE user_id = :user_id AND id = :id", user_id=user_id, id=sub_id)


# ---- 举报 ----


def insert_report(
    report_id: str,
    item_id: str,
    *,
    client_id: str | None,
    user_id: str | None,
    reason: str,
    detail: str,
    contact: str | None,
    now: str,
) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        INSERT INTO reports (id, item_id, client_id, user_id, reason, detail, contact, status, created_at)
        VALUES (:id, :item_id, :client_id, :user_id, :reason, :detail, :contact, 'open', :now)
        """.strip(),
        id=report_id,
        item_id=item_id,
        client_id=client_id,
        user_id=user_id,
        reason=reason,
        detail=detail,
        contact=contact,
        now=now,
    )


def list_reports(client_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        SELECT id, item_id, reason, detail, contact, status, created_at
        FROM reports
        WHERE client_id = :client_id
        ORDER BY created_at DESC
        """.strip(),
        client_id=client_id,
    )


# ---- 指南收藏 ----


def list_guide_favorites(user_id: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        SELECT g.slug, g.title, g.dept, g.category, g.campus, g.duration, g.fee,
               f.created_at AS favorited_at
        FROM guide_favorites f
        JOIN guides g ON g.slug = f.guide_slug
        WHERE f.user_id = :user_id AND g.status = 'published'
        ORDER BY f.created_at DESC
        """.strip(),
        user_id=user_id,
    )


def add_guide_favorite(user_id: str, slug: str, now: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        """
        INSERT INTO guide_favorites (user_id, guide_slug, created_at)
        VALUES (:user_id, :slug, :now)
        ON CONFLICT (user_id, guide_slug) DO NOTHING
        """.strip(),
        user_id=user_id,
        slug=slug,
        now=now,
    )


def remove_guide_favorite(user_id: str, slug: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        "DELETE FROM guide_favorites WHERE user_id = :user_id AND guide_slug = :slug",
        user_id=user_id,
        slug=slug,
    )


def get_guide_favorite(user_id: str, slug: str) -> tuple[str, dict[str, Any]]:
    return _stmt(
        "SELECT guide_slug FROM guide_favorites WHERE user_id = :user_id AND guide_slug = :slug",
        user_id=user_id,
        slug=slug,
    )


TRIM_GUIDE_FAVORITES = """
DELETE FROM guide_favorites
WHERE user_id = :user_id
  AND guide_slug NOT IN (
      SELECT guide_slug FROM guide_favorites
      WHERE user_id = :user_id
      ORDER BY created_at DESC
      LIMIT :keep
  )
"""


def trim_guide_favorites(user_id: str, *, keep: int) -> tuple[str, dict[str, Any]]:
    return _stmt(TRIM_GUIDE_FAVORITES, user_id=user_id, keep=keep)


TRIM_FAVORITES = """
DELETE FROM favorites
WHERE user_id = :user_id
  AND item_id NOT IN (
      SELECT item_id FROM favorites
      WHERE user_id = :user_id
      ORDER BY created_at DESC
      LIMIT :keep
  )
"""


def trim_favorites(user_id: str, *, keep: int) -> tuple[str, dict[str, Any]]:
    return _stmt(TRIM_FAVORITES, user_id=user_id, keep=keep)
