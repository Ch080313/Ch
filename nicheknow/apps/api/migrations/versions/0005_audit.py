"""管理后台审计：audit_logs 表。

Revision ID: 0005_audit
Revises: 0004_notifications
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0005_audit"
down_revision = "0004_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_logs (
            id          TEXT PRIMARY KEY,
            actor       TEXT NOT NULL,
            action      TEXT NOT NULL,
            target_type TEXT NOT NULL CHECK (target_type IN ('report', 'item')),
            target_id   TEXT NOT NULL,
            from_status TEXT,
            to_status   TEXT,
            note        TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_target "
        "ON audit_logs (target_type, target_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs (created_at DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_audit_created")
    op.execute("DROP INDEX IF EXISTS idx_audit_target")
    op.execute("DROP TABLE IF EXISTS audit_logs")
