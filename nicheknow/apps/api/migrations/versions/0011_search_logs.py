"""搜索词记录表

Revision ID: 0011_search_logs
Revises: 0010_guide_faq
"""

from __future__ import annotations

from alembic import op

revision = "0011_search_logs"
down_revision = "0010_guide_faq"
branch_labels = None
depends_on = None

UP = """
CREATE TABLE IF NOT EXISTS search_logs (
    id TEXT PRIMARY KEY,
    q TEXT NOT NULL,
    hits INTEGER NOT NULL DEFAULT 0,
    zero INTEGER NOT NULL DEFAULT 0,
    origin TEXT NOT NULL DEFAULT 'web',
    created_at TEXT NOT NULL
)
"""


def upgrade() -> None:
    op.execute(UP)
    op.execute("CREATE INDEX IF NOT EXISTS idx_searches_created ON search_logs (created_at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS search_logs")
