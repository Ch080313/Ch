"""办事指南收藏

Revision ID: 0013_guide_favorites
Revises: 0012_todos
"""

from __future__ import annotations

from alembic import op

revision = "0013_guide_favorites"
down_revision = "0012_todos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS guide_favorites (
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            guide_slug TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, guide_slug)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_guide_favs_user ON guide_favorites (created_at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS guide_favorites")
