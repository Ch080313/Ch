"""公开来源页的 SQL（纯字符串，可被 sqlite3 / asyncpg 原样执行）。"""

from __future__ import annotations

PUBLIC_COLUMNS = (
    "s.id, s.name, s.org_type, s.tier, s.platform, s.url, s.is_active, "
    "s.sort_order, s.last_ok_at, s.consecutive_failures"
)

# 最近一次采集的三列：对外只给「什么时候跑过、结果如何」，不给错误原文。
LAST_RUN_AT = (
    "(SELECT r.started_at FROM crawl_runs r WHERE r.source_id = s.id "
    "ORDER BY r.started_at DESC LIMIT 1)"
)
LAST_RUN_STATUS = (
    "(SELECT r.status FROM crawl_runs r WHERE r.source_id = s.id "
    "ORDER BY r.started_at DESC LIMIT 1)"
)
LAST_RUN_INSERTED = (
    "(SELECT r.inserted FROM crawl_runs r WHERE r.source_id = s.id "
    "ORDER BY r.started_at DESC LIMIT 1)"
)

# 只统计已发布条目：草稿不计入「已收录」。
PUBLIC_LIST_SQL = f"""
SELECT {PUBLIC_COLUMNS},
       (SELECT COUNT(*)
          FROM item_sources l
          JOIN items i ON i.id = l.item_id
         WHERE l.source_id = s.id AND i.status = 'published') AS item_count,
       {LAST_RUN_AT} AS last_run_at,
       {LAST_RUN_STATUS} AS last_run_status,
       {LAST_RUN_INSERTED} AS last_run_inserted
FROM sources s
ORDER BY s.sort_order, s.id
"""
