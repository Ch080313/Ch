"""申诉时限与自动升级（纯函数，不依赖 FastAPI / pydantic / SQLAlchemy）。

规则（写进 README 第 18 节，也是后台看板的判定依据）：

- 提交后 24 小时内未处理：`warn`，提示运营尽快看；
- 超过 48 小时仍未处理：`overdue`，列表里红色标记；
- 超过 72 小时仍未处理：`escalated`，由定时任务写一条审计（`action=escalate`）
  并计入后台统计，防止「提了没人管」的申诉沉底。

级别是**时间算出来的**，不落库改状态：状态仍只有 pending / accepted / rejected，
这样「升级」不会污染申诉状态机，也不会让用户以为申诉被处理了。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

TZ = timezone(timedelta(hours=8))

WARN_HOURS = 24
SLA_HOURS = 48
ESCALATE_HOURS = 72

LEVELS = ("none", "warn", "overdue", "escalated")
LEVEL_LABEL = {
    "none": "正常",
    "warn": "临近超时",
    "overdue": "已超时",
    "escalated": "已升级",
}
LEVEL_ORDER = {"escalated": 0, "overdue": 1, "warn": 2, "none": 3}


def now_dt() -> datetime:
    return datetime.now(TZ)


def parse_dt(value: Any) -> datetime | None:
    """把 ISO 字符串 / datetime 统一成带时区的 datetime；无法解析返回 None。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt


def age_hours(created_at: Any, now: Any = None) -> float:
    """已等待小时数；时钟偏差导致的负数按 0 处理。"""
    start = parse_dt(created_at)
    if start is None:
        return 0.0
    current = parse_dt(now) or now_dt()
    return max(0.0, (current - start).total_seconds() / 3600.0)


def level_of(hours: float) -> str:
    if hours >= ESCALATE_HOURS:
        return "escalated"
    if hours >= SLA_HOURS:
        return "overdue"
    if hours >= WARN_HOURS:
        return "warn"
    return "none"


def label(level: str) -> str:
    return LEVEL_LABEL.get(level, "正常")


def should_escalate(hours: float) -> bool:
    return hours >= ESCALATE_HOURS


def escalation_id(appeal_id: str, level: str = "escalated") -> str:
    """同一申诉同一级别只产生一条审计：重复跑定时任务不会刷屏。"""
    digest = hashlib.sha1(f"{appeal_id}|{level}".encode("utf-8")).hexdigest()
    return "esc-" + digest[:12]


def note_of(appeal_id: str, hours: float) -> str:
    return (
        f"申诉 {appeal_id} 已等待 {hours:.0f} 小时仍未处理（时限 {SLA_HOURS} 小时），自动升级提醒"
    )


@dataclass(frozen=True)
class Row:
    appeal_id: str
    item_id: str
    created_at: str | None
    age_hours: float
    level: str

    @property
    def is_overdue(self) -> bool:
        return self.level in ("overdue", "escalated")

    @property
    def escalate(self) -> bool:
        return self.level == "escalated"


def assess(appeal_id: str, item_id: str, created_at: Any, now: Any = None) -> Row:
    hours = age_hours(created_at, now)
    return Row(
        appeal_id=appeal_id,
        item_id=item_id,
        created_at=str(created_at) if created_at else None,
        age_hours=round(hours, 1),
        level=level_of(hours),
    )


def scan(rows: Iterable[Any], now: Any = None) -> list[Row]:
    """rows 是 dict / 行对象，取 id、item_id、created_at 三个字段。"""
    out: list[Row] = []
    for raw in rows:
        get = raw.get if isinstance(raw, dict) else lambda k, _r=raw: _r._mapping[k]  # type: ignore[attr-defined]
        out.append(assess(str(get("id")), str(get("item_id")), get("created_at"), now))
    return out


def tally(rows: Iterable[Row]) -> dict[str, int]:
    counts = {level: 0 for level in LEVELS}
    for row in rows:
        counts[row.level] = counts.get(row.level, 0) + 1
    return counts


def summary_line(counts: dict[str, int]) -> str:
    return " · ".join(f"{LEVEL_LABEL[level]}{counts.get(level, 0)}" for level in LEVELS)
