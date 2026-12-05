"""内容待办的读写：sqlite / 数据库同一条 SQL，无库时进内存。"""

from __future__ import annotations

from typing import Any

from ..services import todos as todo_svc

CREATE_TODOS = """
CREATE TABLE IF NOT EXISTS content_todos (
    id TEXT PRIMARY KEY,
    term TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'missing' CHECK (kind IN ('missing', 'thin')),
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'ignored')),
    hits INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    resolved_at TEXT NOT NULL DEFAULT ''
);
"""

LIST_SQL = """
SELECT id, term, kind, note, status, hits, created_at, resolved_at
FROM content_todos
ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END, created_at DESC, id DESC
"""

BY_ID_SQL = "SELECT id, term, kind, note, status, hits, created_at, resolved_at FROM content_todos WHERE id = :id"

INSERT_SQL = """
INSERT INTO content_todos (id, term, kind, note, status, hits, created_at, resolved_at)
VALUES (:id, :term, :kind, :note, :status, :hits, :created_at, :resolved_at)
ON CONFLICT (id) DO NOTHING
"""

RESOLVE_SQL = """
UPDATE content_todos
SET status = :status, resolved_at = :resolved_at
WHERE id = :id AND status = 'open'
"""

_MEM: list[dict[str, Any]] = []

FIELDS = ("id", "term", "kind", "note", "status", "hits", "created_at", "resolved_at")


def reset_memory() -> None:
    _MEM.clear()


def seed_demo() -> None:
    if _MEM:
        return
    _MEM.append(
        {
            "id": "todo-demo-001",
            "term": "雅思",
            "kind": "missing",
            "note": "留学类目已下线，若确有人搜再评估",
            "status": "open",
            "hits": 12,
            "created_at": "2026-12-02T10:00:00+08:00",
            "resolved_at": "",
        }
    )


def build_row(*, term: str, note: str = "", kind: str = "missing", hits: int = 0, created_at: str | None = None) -> dict[str, Any]:
    at = created_at or todo_svc.now_iso()
    clean = todo_svc.normalize_term(term)
    return {
        "id": todo_svc.todo_id(clean, at),
        "term": clean,
        "kind": kind if kind in todo_svc.KINDS else "missing",
        "note": (note or "")[: todo_svc.MAX_NOTE],
        "status": "open",
        "hits": int(hits),
        "created_at": at,
        "resolved_at": "",
    }


def _rows(conn: Any) -> list[dict[str, Any]]:
    if conn is None:
        return [dict(r) for r in _MEM]
    return [dict(r) for r in conn.execute(LIST_SQL).fetchall()]


def list_todos(conn: Any, *, status: str | None = None) -> list[dict[str, Any]]:
    rows = _rows(conn)
    if status:
        rows = [r for r in rows if r.get("status") == status]
    return todo_svc.sort_todos(rows)


def get_todo(conn: Any, todo_id: str) -> dict[str, Any] | None:
    if conn is None:
        return next((dict(r) for r in _MEM if r["id"] == todo_id), None)
    row = conn.execute(BY_ID_SQL, {"id": todo_id}).fetchone()
    return dict(row) if row else None


def create_todo(conn: Any, *, term: str, note: str = "", kind: str = "missing", hits: int = 0) -> tuple[dict[str, Any], bool]:
    existing = todo_svc.is_duplicate(_rows(conn), term)
    if existing is not None:
        return existing, False
    row = build_row(term=term, note=note, kind=kind, hits=hits)
    if conn is None:
        _MEM.insert(0, row)
    else:
        conn.execute(INSERT_SQL, row)
    return row, True


def bulk_resolve(conn: Any, ids: list[str], *, status: str) -> int:
    """批量处理：只动 open 的，返回实际改动条数（已处理过的不算）。"""
    clean = [str(i) for i in ids if str(i).strip()]
    if not clean:
        return 0
    now = todo_svc.now_iso()
    if conn is None:
        changed = 0
        for row in _MEM:
            if row["id"] in clean and row.get("status") == "open":
                row["status"] = status
                row["resolved_at"] = now
                changed += 1
        return changed
    params: dict[str, Any] = {"status": status, "resolved_at": now}
    placeholders = []
    for idx, todo_id in enumerate(clean):
        key = f"id{idx}"
        params[key] = todo_id
        placeholders.append(f":{key}")
    sql = (
        "UPDATE content_todos SET status = :status, resolved_at = :resolved_at "
        f"WHERE status = 'open' AND id IN ({', '.join(placeholders)})"
    )
    cur = conn.execute(sql, params)
    return int(cur.rowcount or 0)


def resolve(conn: Any, todo_id: str, *, status: str) -> dict[str, Any] | None:
    at = todo_svc.now_iso()
    if conn is None:
        for row in _MEM:
            if row["id"] == todo_id and row["status"] == "open":
                row["status"] = status
                row["resolved_at"] = at
                return dict(row)
        return None
    cur = conn.execute(RESOLVE_SQL, {"id": todo_id, "status": status, "resolved_at": at})
    if cur.rowcount == 0:
        return None
    return get_todo(conn, todo_id)

async def bulk_resolve_async(session: Any, ids: list[str], *, status: str) -> int:
    """路由层用：有库走 SQL，无库/异常回落内存实现。"""
    clean = [str(i) for i in ids if str(i).strip()]
    if not clean:
        return 0
    if session is None:
        return bulk_resolve(None, clean, status=status)
    try:
        from sqlalchemy import text as _text

        now = todo_svc.now_iso()
        params: dict[str, Any] = {"status": status, "resolved_at": now}
        placeholders = []
        for idx, todo_id in enumerate(clean):
            key = f"id{idx}"
            params[key] = todo_id
            placeholders.append(f":{key}")
        sql = _text(
            "UPDATE content_todos SET status = :status, resolved_at = :resolved_at "
            f"WHERE status = 'open' AND id IN ({', '.join(placeholders)})"
        )
        result = await session.execute(sql, params)
        await session.commit()
        return int(result.rowcount or 0)
    except Exception:  # noqa: BLE001
        return bulk_resolve(None, clean, status=status)
