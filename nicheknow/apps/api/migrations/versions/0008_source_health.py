"""0008：sources 增加健康度字段（第 12 步）。

已有的库通过 ALTER 补齐；新库直接由 schema.sql 建全。
"""

from __future__ import annotations

from alembic import op

revision = "0008_source_health"
down_revision = "0007_appeals"
branch_labels = None
depends_on = None

COLUMNS = (
    ("last_ok_at", "TEXT"),
    ("last_tried_at", "TEXT"),
    ("last_error", "TEXT NOT NULL DEFAULT ''"),
    ("consecutive_failures", "INTEGER NOT NULL DEFAULT 0"),
    ("last_item_count", "INTEGER NOT NULL DEFAULT 0"),
)


def upgrade() -> None:
    for name, ddl in COLUMNS:
        op.execute(f"ALTER TABLE sources ADD COLUMN IF NOT EXISTS {name} {ddl}")


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.execute(f"ALTER TABLE sources DROP COLUMN IF EXISTS {name}")
