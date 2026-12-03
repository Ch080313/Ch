"""来源健康度（PRD §2.2「来源健康度 / 单源降级」）。

后台巡检要回答三个问题：
1. 这个来源最近一次成功是什么时候？——`age_days`
2. 它连续失败了几次？要不要自动降级？——`consecutive_failures` / `AUTO_PAUSE_AFTER`
3. 现在还该不该信它？——`status`（healthy / stale / failing / paused / unknown）

全部是纯函数，不依赖 FastAPI / pydantic / SQLAlchemy，方便在无依赖的机器上直接断言。
阈值取「按等级分档」：A 级（学校/教务官网）3 天不更新就该看，C 级（学生组织）14 天也算正常。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence

TZ = timezone(timedelta(hours=8))

HEALTH_STATUSES = ("healthy", "stale", "failing", "paused", "unknown")

STATUS_LABEL = {
    "healthy": "正常",
    "stale": "长期未更新",
    "failing": "连续失败",
    "paused": "已暂停",
    "unknown": "从未成功",
}

# 各等级允许的「最长无成功采集天数」，超过即 stale
STALE_DAYS = {"A": 3, "B": 7, "C": 14}

# 连续失败达到该次数即判 failing；再达到 AUTO_PAUSE_AFTER 自动暂停
FAILING_AFTER = 3
AUTO_PAUSE_AFTER = 5

# 提醒文案：不同状态给运营一句可执行的话
ADVICE = {
    "healthy": "按计划巡检即可",
    "stale": "检查页面是否改版或停更，必要时改用备份来源",
    "failing": "查看最后一次错误，确认是网络、反爬还是页面结构变化",
    "paused": "确认恢复条件后手动恢复采集",
    "unknown": "先手动跑一次采集，确认解析规则可用",
}


def parse_dt(value: Any) -> datetime | None:
    """把库里的 ISO-8601 文本转成 datetime；解析不了返回 None（脏数据不炸）。"""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=TZ)
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=TZ)


def iso(moment: datetime | None = None) -> str:
    moment = moment or datetime.now(TZ)
    return moment.astimezone(TZ).isoformat(timespec="seconds")


def age_days(last_ok_at: Any, *, now: datetime) -> float | None:
    """距离上次成功采集多少天；从未成功返回 None。"""
    parsed = parse_dt(last_ok_at)
    if parsed is None:
        return None
    return max(0.0, (now - parsed).total_seconds() / 86400.0)


def stale_after(tier: str) -> int:
    return STALE_DAYS.get(str(tier).upper(), STALE_DAYS["C"])


def is_failing(failures: int) -> bool:
    return int(failures) >= FAILING_AFTER


def should_auto_pause(failures: int) -> bool:
    return int(failures) >= AUTO_PAUSE_AFTER


def score(*, failures: int, age: float | None, stale_days: int, active: bool) -> int:
    """0–100 的粗分：连续失败扣得最狠，其次是长期未更新。"""
    if not active:
        return 0
    value = 100.0
    value -= min(60.0, 20.0 * int(failures))
    if age is None:
        value -= 50.0
    elif age > stale_days:
        value -= 40.0
    else:
        # 只惩罚「过半窗口仍未更新」的部分：刚更新过的来源不该掉分
        half = stale_days * 0.5
        if age > half:
            value -= min(30.0, 30.0 * (age - half) / max(half, 0.1))
    return int(round(max(0.0, min(100.0, value))))


def assess(source: Mapping[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """给单个来源算健康档案。字段名与 `SourceHealth` 响应模型一致。"""
    now = now or datetime.now(TZ)
    failures = int(source.get("consecutive_failures") or 0)
    active = bool(int(source.get("is_active", 1)))
    tier = str(source.get("tier") or "C")
    stale_days = stale_after(tier)
    age = age_days(source.get("last_ok_at"), now=now)

    if not active:
        status = "paused"
    elif is_failing(failures):
        status = "failing"
    elif age is None:
        status = "unknown"
    elif age > stale_days:
        status = "stale"
    else:
        status = "healthy"

    return {
        "id": str(source.get("id") or ""),
        "name": str(source.get("name") or ""),
        "tier": tier,
        "platform": str(source.get("platform") or ""),
        "url": source.get("url") or "",
        "is_active": active,
        "status": status,
        "label": STATUS_LABEL[status],
        "age_days": None if age is None else round(age, 1),
        "score": score(failures=failures, age=age, stale_days=stale_days, active=active),
        "failures": failures,
        "last_ok_at": source.get("last_ok_at") or None,
        "last_error": str(source.get("last_error") or "")[:200],
        "item_count": int(source.get("item_count") or 0),
        "advice": ADVICE[status],
    }


def summarize(rows: Sequence[Mapping[str, Any]], *, now: datetime | None = None) -> dict[str, Any]:
    """看板顶部的汇总：各状态计数 + 正常率 + 需要人工处理的前 5 条。"""
    cards = [assess(row, now=now) for row in rows]
    counts = {status: 0 for status in HEALTH_STATUSES}
    for card in cards:
        counts[card["status"]] += 1
    total = len(cards)
    ratio = round(counts["healthy"] / total, 3) if total else 0.0
    attention = sorted(
        (card for card in cards if card["status"] in {"failing", "paused", "stale", "unknown"}),
        key=lambda card: (card["score"], card["failures"]),
    )[:5]
    return {
        "total": total,
        "counts": counts,
        "healthy_ratio": ratio,
        "attention": [card["id"] for card in attention],
    }


def after_success(source: Mapping[str, Any], *, now: datetime | None = None, items: int = 0) -> dict[str, Any]:
    """一次成功采集后的写库字段（调用方负责 UPDATE）。"""
    stamp = iso(now)
    return {
        "id": str(source.get("id") or ""),
        "last_ok_at": stamp,
        "last_tried_at": stamp,
        "last_error": "",
        "consecutive_failures": 0,
        "last_item_count": int(items),
    }


def after_failure(
    source: Mapping[str, Any], error: str, *, now: datetime | None = None
) -> dict[str, Any]:
    """一次失败采集后的写库字段；`paused` 表示已触发自动暂停。"""
    stamp = iso(now)
    failures = int(source.get("consecutive_failures") or 0) + 1
    return {
        "id": str(source.get("id") or ""),
        "last_tried_at": stamp,
        "last_error": str(error or "未知错误")[:200],
        "consecutive_failures": failures,
        "paused": should_auto_pause(failures),
    }


def counts_line(counts: Mapping[str, int]) -> str:
    """给 CLI / 日志用的一行摘要。"""
    parts = [f"{STATUS_LABEL[status]}{int(counts.get(status, 0))}" for status in HEALTH_STATUSES]
    return " · ".join(parts)
