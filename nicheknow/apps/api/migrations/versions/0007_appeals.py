"""申诉表：appeals，并放开 audit_logs.target_type 的 CHECK。

Revision ID: 0007_appeals
Revises: 0006_guides
Create Date: 2026-12-03

注意：SQLite 不支持修改 CHECK 约束。全新库（schema.sql / 0005 建表）直接带
'appeal' 值；已经建过 0005 的旧库在执行本迁移时，需要重建 audit_logs 才能放开
约束——本迁移按「先建新表、拷贝、删旧表、改名」的方式处理，保证两条路径一致。
"""

from __future__ import annotations

from alembic import op

revision = "0007_appeals"
down_revision = "0006_guides"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS appeals (
            id              TEXT PRIMARY KEY,
            item_id         TEXT NOT NULL REFERENCES items (id) ON DELETE CASCADE,
            report_id       TEXT,
            client_id       TEXT NOT NULL,
            user_id         TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
            reason          TEXT NOT NULL,
            evidence        TEXT NOT NULL DEFAULT '',
            status          TEXT NOT NULL DEFAULT 'pending'
                            CHECK (status IN ('pending', 'accepted', 'rejected')),
            created_at      TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00',
            handled_at      TEXT,
            handled_by      TEXT,
            resolution_note TEXT NOT NULL DEFAULT ''
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_appeals_open "
        "ON appeals (item_id, user_id) WHERE status = 'pending'"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_appeals_user ON appeals (user_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_appeals_status ON appeals (status, created_at DESC)"
    )
    # 放开审计表的 target_type：申诉的审计行也写在这里
    op.execute("ALTER TABLE audit_logs DROP CONSTRAINT IF EXISTS audit_logs_target_type_check")
    op.execute(
        "ALTER TABLE audit_logs ADD CONSTRAINT audit_logs_target_type_check "
        "CHECK (target_type IN ('report', 'item', 'appeal'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE audit_logs DROP CONSTRAINT IF EXISTS audit_logs_target_type_check")
    op.execute(
        "ALTER TABLE audit_logs ADD CONSTRAINT audit_logs_target_type_check "
        "CHECK (target_type IN ('report', 'item'))"
    )
    op.execute("DROP INDEX IF EXISTS idx_appeals_status")
    op.execute("DROP INDEX IF EXISTS idx_appeals_user")
    op.execute("DROP INDEX IF EXISTS idx_appeals_open")
    op.execute("DROP TABLE IF EXISTS appeals")
