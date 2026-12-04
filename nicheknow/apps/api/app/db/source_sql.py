"""公开来源页的 SQL（纯字符串，可被 sqlite3 / asyncpg 原样执行）。"""

from __future__ import annotations

PUBLIC_COLUMNS = (
    "s.id, s.name, s.org_type, s.tier, s.platform, s.url, s.is_active, "
    "s.sort_order, s.last_ok_at, s.consecutive_failures"
)

# 只统计已发布条目：草稿不计入「已收录」
PUBLIC_LIST_SQL = f"""
SELECT {PUBLIC_COLUMNS},
       (SELECT COUNT(*)
          FROM item_sources l
          JOIN items i ON i.id = l.item_id
         WHERE l.source_id = s.id AND i.status = 'published') AS item_count
FROM sources s
ORDER BY s.sort_order, s.id
"""
