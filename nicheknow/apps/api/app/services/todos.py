"""内容待办：把「搜不到」的词变成一条可跟进的事项（纯函数，无框架依赖）。"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
STATUSES = ("open", "done", "ignored")
STATUS_LABEL = {"open": "待补内容", "done": "已补齐", "ignored": "不打算做"}
KINDS = ("missing", "thin")
KIND_LABEL = {"missing": "完全没有", "thin": "内容太少"}
MAX_TERM = 40
MAX_NOTE = 120


def normalize_term(raw: str) -> str:
    text = re.sub(r"\s+", " ", (raw or "").replace("\u3000", " ")).strip()
    return text[:MAX_TERM]


def validate(term: str, note: str = "") -> list[str]:
    problems: list[str] = []
    if not normalize_term(term):
        problems.append("待办词不能为空")
    if len(note or "") > MAX_NOTE:
        problems.append(f"备注最多 {MAX_NOTE} 字")
    return problems


def todo_id(term: str, created_at: str) -> str:
    return "todo-" + hashlib.sha1(f"{normalize_term(term)}|{created_at}".encode("utf-8")).hexdigest()[:12]


def now_iso(moment: datetime | None = None) -> str:
    at = (moment or datetime.now(TZ)).astimezone(TZ)
    return at.isoformat(timespec="seconds")


def _moment(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value if re.search(r"[+-]\d{2}:?\d{2}$|Z$", value) else f"{value}+08:00"
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def is_duplicate(todos: list[dict[str, object]], term: str) -> dict[str, object] | None:
    """同词已有「待补」记录就复用，避免运营反复点同一行。"""
    key = normalize_term(term)
    for row in todos:
        if row.get("status") == "open" and normalize_term(str(row.get("term") or "")) == key:
            return row
    return None


def sort_todos(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    order = {"open": 0, "done": 1, "ignored": 2}
    return sorted(rows, key=lambda r: (order.get(str(r.get("status")), 3), str(r.get("created_at") or "")), reverse=False)


def summarize(rows: list[dict[str, object]]) -> dict[str, object]:
    counts = {key: 0 for key in STATUSES}
    for row in rows:
        status = str(row.get("status") or "")
        if status in counts:
            counts[status] += 1
    return {"total": len(rows), **counts}
