"""初始表结构：直接复用 app/db/schema.sql。

Revision ID: 0002_init
Revises:
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

from app.db.seed import schema_statements

revision = "0002_init"
down_revision = None
branch_labels = None
depends_on = None

TABLES = (
    "reports",
    "subscriptions",
    "favorites",
    "users",
    "events",
    "item_sources",
    "items",
    "sources",
    "categories",
)


def upgrade() -> None:
    for statement in schema_statements():
        op.execute(statement)


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
