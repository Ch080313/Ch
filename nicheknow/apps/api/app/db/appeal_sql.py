"""申诉相关的 SQL（纯字符串，可被标准库 sqlite3 直接执行）。"""

from __future__ import annotations

APPEAL_COLUMNS = (
    "a.id, a.item_id, a.report_id, a.client_id, a.user_id, a.reason, a.evidence, "
    "a.status, a.created_at, a.handled_at, a.handled_by, a.resolution_note, "
    "i.title AS item_title, i.status AS item_status"
)

LIST_SQL = f"""
SELECT {APPEAL_COLUMNS}
FROM appeals a
JOIN items i ON i.id = a.item_id
WHERE (:status IS NULL OR a.status = :status)
ORDER BY CASE a.status WHEN 'pending' THEN 0 ELSE 1 END, a.created_at DESC
LIMIT :limit OFFSET :offset
"""

COUNT_SQL = """
SELECT COUNT(*) AS n FROM appeals a
WHERE (:status IS NULL OR a.status = :status)
"""

BY_ID_SQL = f"""
SELECT {APPEAL_COLUMNS}
FROM appeals a
JOIN items i ON i.id = a.item_id
WHERE a.id = :appeal_id
"""

BY_USER_SQL = f"""
SELECT {APPEAL_COLUMNS}
FROM appeals a
JOIN items i ON i.id = a.item_id
WHERE a.user_id = :user_id
ORDER BY a.created_at DESC
LIMIT :limit OFFSET :offset
"""

BY_USER_COUNT_SQL = "SELECT COUNT(*) AS n FROM appeals WHERE user_id = :user_id"

OPEN_EXISTS_SQL = """
SELECT COUNT(*) FROM appeals
WHERE item_id = :item_id AND user_id = :user_id AND status = 'pending'
"""

INSERT_APPEAL_SQL = """
INSERT INTO appeals
    (id, item_id, report_id, client_id, user_id, reason, evidence, status, created_at)
VALUES
    (:id, :item_id, :report_id, :client_id, :user_id, :reason, :evidence, 'pending', :created_at)
ON CONFLICT (id) DO NOTHING
"""

SET_APPEAL_STATUS_SQL = """
UPDATE appeals
SET status = :to_status, handled_at = :handled_at, handled_by = :handled_by,
    resolution_note = :note
WHERE id = :appeal_id AND status = :from_status
"""

SET_ITEM_STATUS_SQL = """
UPDATE items SET status = :to_status WHERE id = :item_id AND status = :from_status
"""

# 被隐藏/下线之前的真实状态：取最近一条「把条目改坏」的审计
PREVIOUS_STATUS_SQL = """
SELECT from_status FROM audit_logs
WHERE target_type = 'item' AND target_id = :item_id
  AND to_status IN ('hidden', 'removed')
ORDER BY created_at DESC, id DESC
LIMIT 1
"""

ITEM_STATUS_SQL = "SELECT status FROM items WHERE id = :item_id"

INSERT_AUDIT_SQL = """
INSERT INTO audit_logs
    (id, actor, action, target_type, target_id, from_status, to_status, note, created_at)
VALUES
    (:id, :actor, :action, :target_type, :target_id, :from_status, :to_status, :note, :created_at)
"""

STATS_SQL = {
    "pending_appeals": "SELECT COUNT(*) FROM appeals WHERE status = 'pending'",
    "accepted_appeals": "SELECT COUNT(*) FROM appeals WHERE status = 'accepted'",
    "rejected_appeals": "SELECT COUNT(*) FROM appeals WHERE status = 'rejected'",
}
