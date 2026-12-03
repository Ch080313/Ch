"""访客身份：users.client_id 与 reports.client_id（收藏/订阅/举报落地到个人）。

Revision ID: 0003_guest_identity
Revises: 0002_init
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0003_guest_identity"
down_revision = "0002_init"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1) 用户表：允许匿名（无邮箱），增加浏览器侧生成的 client_id
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS client_id TEXT")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS display_name TEXT NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE users ALTER COLUMN email DROP NOT NULL")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_client_id ON users (client_id)")

    # 2) 举报表：记录提交者（游客 client_id / 登录后 user_id 二选一）
    op.execute("ALTER TABLE reports ADD COLUMN IF NOT EXISTS client_id TEXT")
    op.execute("ALTER TABLE reports ADD COLUMN IF NOT EXISTS user_id TEXT")
    op.execute("CREATE INDEX IF NOT EXISTS idx_reports_item ON reports (item_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_reports_status ON reports (status, created_at DESC)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_reports_status")
    op.execute("DROP INDEX IF EXISTS idx_reports_item")
    op.execute("ALTER TABLE reports DROP COLUMN IF EXISTS user_id")
    op.execute("ALTER TABLE reports DROP COLUMN IF EXISTS client_id")
    op.execute("DROP INDEX IF EXISTS idx_users_client_id")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS display_name")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS client_id")
