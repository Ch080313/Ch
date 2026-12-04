"""crawl_runs：采集运行记录

Revision ID: 0009_runs
Revises: 0008_source_health
"""

from __future__ import annotations

from alembic import op

revision = "0009_runs"
down_revision = "0008_source_health"
branch_labels = None
depends_on = None

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS crawl_runs (
        id TEXT PRIMARY KEY,
        source_id TEXT,
        trigger TEXT NOT NULL DEFAULT 'cli',
        started_at TEXT NOT NULL,
        finished_at TEXT NOT NULL,
        duration_ms INTEGER NOT NULL DEFAULT 0,
        fetched INTEGER NOT NULL DEFAULT 0,
        inserted INTEGER NOT NULL DEFAULT 0,
        duplicates INTEGER NOT NULL DEFAULT 0,
        rejected INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL CHECK (status IN ('ok', 'empty', 'failed')),
        error TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_runs_started ON crawl_runs (started_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_runs_source ON crawl_runs (source_id, started_at DESC)",
]


def upgrade() -> None:
    for stmt in STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS crawl_runs")
