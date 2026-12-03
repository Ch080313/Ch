"""管理后台 SQL（纯字符串 + 参数字典，可被标准库 sqlite3 原样执行）。"""

from __future__ import annotations

REPORT_LIST_SQL = """
SELECT r.id, r.item_id, r.reason, r.detail, r.contact, r.status, r.created_at,
       i.title AS item_title, i.status AS item_status, i.category
FROM reports r
JOIN items i ON i.id = r.item_id
WHERE (:status IS NULL OR r.status = :status)
ORDER BY CASE r.status WHEN 'open' THEN 0 ELSE 1 END, r.created_at DESC
LIMIT :limit OFFSET :offset
"""

REPORT_COUNT_SQL = """
SELECT COUNT(*) AS n FROM reports r WHERE (:status IS NULL OR r.status = :status)
"""

REPORT_BY_ID_SQL = """
SELECT r.id, r.item_id, r.reason, r.detail, r.contact, r.status, r.created_at,
       i.title AS item_title, i.status AS item_status, i.category
FROM reports r
JOIN items i ON i.id = r.item_id
WHERE r.id = :report_id
"""

# 带 from_status 条件：并发下第二次点击不会把状态改回去
SET_REPORT_STATUS_SQL = """
UPDATE reports SET status = :to_status WHERE id = :report_id AND status = :from_status
"""

SET_ITEM_STATUS_SQL = """
UPDATE items SET status = :to_status WHERE id = :item_id AND status = :from_status
"""

INSERT_AUDIT_SQL = """
INSERT INTO audit_logs (id, actor, action, target_type, target_id, from_status, to_status, note, created_at)
VALUES (:id, :actor, :action, :target_type, :target_id, :from_status, :to_status, :note, :created_at)
"""

AUDIT_LIST_SQL = """
SELECT id, actor, action, target_type, target_id, from_status, to_status, note, created_at
FROM audit_logs
WHERE (:target_type IS NULL OR target_type = :target_type)
  AND (:target_id IS NULL OR target_id = :target_id)
ORDER BY created_at DESC, id DESC
LIMIT :limit OFFSET :offset
"""

AUDIT_COUNT_SQL = """
SELECT COUNT(*) AS n FROM audit_logs
WHERE (:target_type IS NULL OR target_type = :target_type)
  AND (:target_id IS NULL OR target_id = :target_id)
"""

STATS_SQL = {
    "open_reports": "SELECT COUNT(*) AS n FROM reports WHERE status = 'open'",
    "handled_reports": "SELECT COUNT(*) AS n FROM reports WHERE status = 'handled'",
    "rejected_reports": "SELECT COUNT(*) AS n FROM reports WHERE status = 'rejected'",
    "hidden_items": "SELECT COUNT(*) AS n FROM items WHERE status = 'hidden'",
    "removed_items": "SELECT COUNT(*) AS n FROM items WHERE status = 'removed'",
}
