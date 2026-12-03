"""订阅提醒：notifications 表（站内信 + 唯一去重索引）。

Revision ID: 0004_notifications
Revises: 0003_guest_identity
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0004_notifications"
down_revision = "0003_guest_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS notifications (
            id              TEXT PRIMARY KEY,
            user_id         TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            subscription_id TEXT REFERENCES subscriptions (id) ON DELETE CASCADE,
            event_id        TEXT,
            item_id         TEXT NOT NULL,
            occur_date      TEXT,
            title           TEXT NOT NULL,
            body            TEXT NOT NULL DEFAULT '',
            channel         TEXT NOT NULL DEFAULT 'inapp' CHECK (channel IN ('inapp', 'email')),
            status          TEXT NOT NULL DEFAULT 'pending'
                            CHECK (status IN ('pending', 'sent', 'failed', 'read')),
            created_at      TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00',
            sent_at         TEXT
        )
        """
    )
    # 同一订阅 + 同一场次只投递一次：任务可安全重跑
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedupe "
        "ON notifications (subscription_id, event_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_notifications_user "
        "ON notifications (user_id, status, created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_notifications_user")
    op.execute("DROP INDEX IF NOT EXISTS idx_notifications_dedupe")
    op.execute("DROP TABLE IF EXISTS notifications")
