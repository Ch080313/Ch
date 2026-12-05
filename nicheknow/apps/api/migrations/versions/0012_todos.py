"""content_todos：把零结果搜索词转成内容待办。"""

from __future__ import annotations

from alembic import op

revision = "0012_todos"
down_revision = "0011_search_logs"
branch_labels = None
depends_on = None

UP = [
    """
    CREATE TABLE IF NOT EXISTS content_todos (
        id TEXT PRIMARY KEY,
        term TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'missing' CHECK (kind IN ('missing', 'thin')),
        note TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'ignored')),
        hits INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        resolved_at TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_todos_status ON content_todos (status, created_at DESC)",
]

DOWN = ["DROP TABLE IF EXISTS content_todos"]


def upgrade() -> None:
    for sql in UP:
        op.execute(sql)


def downgrade() -> None:
    for sql in DOWN:
        op.execute(sql)
