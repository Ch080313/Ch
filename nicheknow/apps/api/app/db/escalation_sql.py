"""申诉时限相关的 SQL（纯字符串，可被标准库 sqlite3 直接执行）。"""

from __future__ import annotations

PENDING_SQL = """
SELECT a.id, a.item_id, a.user_id, a.created_at
FROM appeals a
WHERE a.status = 'pending'
ORDER BY a.created_at ASC
"""

# 审计 id 是「申诉 id + 级别」的哈希，重复跑定时任务不会产生重复记录。
INSERT_ESCALATION_SQL = """
INSERT INTO audit_logs (id, actor, action, target_type, target_id, from_status, to_status, note, created_at)
VALUES (:id, 'system', 'escalate', 'appeal', :target_id, 'pending', 'pending', :note, :created_at)
ON CONFLICT (id) DO NOTHING
"""

OVERDUE_COUNT_SQL = """
SELECT COUNT(*) AS n FROM appeals
WHERE status = 'pending' AND created_at < :cutoff
"""

ESCALATED_COUNT_SQL = """
SELECT COUNT(*) AS n FROM audit_logs
WHERE action = 'escalate' AND target_type = 'appeal'
"""
