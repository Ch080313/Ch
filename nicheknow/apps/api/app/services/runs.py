"""采集运行记录：每次跑采集留一条，出问题时能回答「昨天到底跑了没有」。

判定与 ID 都是纯函数，方便离线断言；真正的落库在 db/run_repo.py。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from hashlib import sha1
from typing import Any

TZ = timezone(timedelta(hours=8))

OK = "ok"
EMPTY = "empty"
FAILED = "failed"
STATUSES = (OK, EMPTY, FAILED)
STATUS_LABEL = {OK: "成功", EMPTY: "无新内容", FAILED: "失败"}


def now_iso(moment: datetime | None = None) -> str:
    value = moment or datetime.now(TZ)
    if value.tzinfo is None:
        value = value.replace(tzinfo=TZ)
    return value.astimezone(TZ).isoformat(timespec="seconds")


def run_id(source_id: str, started_at: str) -> str:
    return "run-" + sha1(f"{source_id}|{started_at}".encode("utf-8")).hexdigest()[:12]


def run_status(*, fetched: int, inserted: int, rejected: int) -> str:
    """入过库算成功；没抓到任何候选、或全被拒，就算失败；抓到了但都是重复，算无新内容。"""
    if inserted > 0:
        return OK
    if fetched <= 0 or rejected >= fetched:
        return FAILED
    return EMPTY


def duration_ms(started_at: str, finished_at: str) -> int:
    try:
        start = datetime.fromisoformat(started_at)
        end = datetime.fromisoformat(finished_at)
    except ValueError:
        return 0
    return max(0, int((end - start).total_seconds() * 1000))


def summarize(runs: list[Any], *, now: datetime | None = None) -> dict[str, Any]:
    """后台顶部的四格：最近一次、24 小时次数、失败次数、平均耗时。"""
    moment = now or datetime.now(TZ)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=TZ)
    day_ago = moment - timedelta(hours=24)

    day = []
    for row in runs:
        started = _value(row, "started_at")
        try:
            parsed = datetime.fromisoformat(str(started))
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=TZ)
        if parsed >= day_ago:
            day.append(row)

    durations = [int(_value(r, "duration_ms", 0) or 0) for r in day]
    return {
        "total": len(runs),
        "last_24h": len(day),
        "failed_24h": sum(1 for r in day if _value(r, "status") == FAILED),
        "avg_ms": int(sum(durations) / len(durations)) if durations else 0,
        "last_run_at": str(_value(runs[0], "started_at", "")) if runs else "",
        "last_status": str(_value(runs[0], "status", "")) if runs else "",
    }


def _value(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)
