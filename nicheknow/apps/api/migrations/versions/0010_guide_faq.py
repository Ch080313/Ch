"""guides.faq：办事指南的常见问题

Revision ID: 0010_guide_faq
Revises: 0009_runs
"""

from __future__ import annotations

from alembic import op

revision = "0010_guide_faq"
down_revision = "0009_runs"
branch_labels = None
depends_on = None

STATEMENTS = [
    "ALTER TABLE guides ADD COLUMN IF NOT EXISTS faq TEXT NOT NULL DEFAULT ''",
]


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    op.execute("ALTER TABLE guides DROP COLUMN IF EXISTS faq")
