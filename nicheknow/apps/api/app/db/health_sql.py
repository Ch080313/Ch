"""来源健康度的 SQL（纯字符串，可被 sqlite3 / asyncpg 原样执行）。"""

from __future__ import annotations

SOURCE_COLUMNS = (
    "s.id, s.name, s.tier, s.platform, s.url, s.is_active, "
    "s.last_ok_at, s.last_tried_at, s.last_error, s.consecutive_failures, "
    "s.last_item_count"
)

LIST_SQL = f"""
SELECT {SOURCE_COLUMNS},
       (SELECT COUNT(*) FROM item_sources l WHERE l.source_id = s.id) AS item_count
FROM sources s
ORDER BY s.sort_order, s.id
"""

BY_ID_SQL = f"""
SELECT {SOURCE_COLUMNS},
       (SELECT COUNT(*) FROM item_sources l WHERE l.source_id = s.id) AS item_count
FROM sources s
WHERE s.id = :id
"""

TOUCH_SUCCESS_SQL = """
UPDATE sources
SET last_ok_at = :last_ok_at,
    last_tried_at = :last_tried_at,
    last_error = '',
    consecutive_failures = 0,
    last_item_count = :last_item_count
WHERE id = :id
"""

# 失败累加；达到阈值时顺带把 is_active 置 0（自动暂停）
TOUCH_FAILURE_SQL = """
UPDATE sources
SET last_tried_at = :last_tried_at,
    last_error = :last_error,
    consecutive_failures = :consecutive_failures,
    is_active = CASE WHEN :paused = 1 THEN 0 ELSE is_active END
WHERE id = :id
"""

SET_ACTIVE_SQL = """
UPDATE sources
SET is_active = :is_active,
    consecutive_failures = CASE WHEN :is_active = 1 THEN 0 ELSE consecutive_failures END
WHERE id = :id
"""

COUNT_SQL = "SELECT COUNT(*) AS n FROM sources"
