"""办事指南表：guides。

Revision ID: 0006_guides
Revises: 0005_audit
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0006_guides"
down_revision = "0005_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS guides (
            id         TEXT PRIMARY KEY,
            slug       TEXT NOT NULL UNIQUE,
            title      TEXT NOT NULL,
            dept       TEXT NOT NULL,
            category   TEXT REFERENCES categories (slug),
            campus     TEXT,
            venue      TEXT NOT NULL DEFAULT '',
            hours      TEXT NOT NULL DEFAULT '',
            phone      TEXT NOT NULL DEFAULT '',
            duration   TEXT NOT NULL DEFAULT '',
            fee        TEXT NOT NULL DEFAULT '',
            materials  TEXT NOT NULL DEFAULT '',
            steps      TEXT NOT NULL DEFAULT '',
            keywords   TEXT NOT NULL DEFAULT '',
            url        TEXT,
            status     TEXT NOT NULL DEFAULT 'published'
                        CHECK (status IN ('published', 'draft', 'archived')),
            updated_at TEXT,
            created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_guides_category ON guides (category, status)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_guides_campus ON guides (campus, status)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_guides_campus")
    op.execute("DROP INDEX IF EXISTS idx_guides_category")
    op.execute("DROP TABLE IF EXISTS guides")
