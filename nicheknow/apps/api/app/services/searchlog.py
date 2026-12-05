"""搜索词统计：把「没人搜到」的需求变成可看的清单。

设计取舍：
- 只记关键词、命中数与是否零结果，不记 IP / 客户端 id / 时间戳以外的任何东西——
  够用来做内容运营，又不足以拼出「谁在搜什么」；
- 去重键把大小写、全半角、多余空格归一，否则「讲座」「 讲座 」「Ｌecture」会算成三条；
- 聚合只算最近 N 天，不保留长期历史（内存模式更是固定窗口）。
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Any

TZ = timezone(timedelta(hours=8))
DEFAULT_DAYS = 7
MAX_TERM = 40
MIN_TERM = 1

_SPACES = re.compile(r"\s+")


def normalize_term(raw: str) -> str:
    """归一化：全角转半角、去首尾空白、压空格、小写。"""
    text = (raw or "").replace("\u3000", " ")
    text = _SPACES.sub(" ", text).strip().lower()
    return text[:MAX_TERM]


def term_key(raw: str) -> str:
    return normalize_term(raw)


def is_loggable(raw: str) -> bool:
    term = normalize_term(raw)
    return MIN_TERM <= len(term) <= MAX_TERM and not term.startswith("/")


def _value(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def log_id(term: str, created_at: str) -> str:
    digest = hashlib.sha1(f"{term}|{created_at}".encode("utf-8")).hexdigest()
    return "sl-" + digest[:16]


def build_row(raw: str, *, hits: int, now: str | None = None, origin: str = "web") -> dict[str, Any]:
    term = normalize_term(raw)
    stamp = now or datetime.now(TZ).isoformat(timespec="seconds")
    return {
        "id": log_id(term, stamp),
        "q": term,
        "hits": max(0, int(hits)),
        "zero": 1 if int(hits) <= 0 else 0,
        "origin": origin,
        "created_at": stamp,
    }


def _moments(rows: list[Any]) -> list[datetime]:
    out: list[datetime] = []
    for row in rows:
        raw = str(_value(row, "created_at", "") or "")
        try:
            at = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if at.tzinfo is None:
            at = at.replace(tzinfo=TZ)
        out.append(at)
    return out


def _within(rows: list[Any], *, days: int, now: datetime) -> list[Any]:
    since = now - timedelta(days=days)
    kept = []
    for row in rows:
        raw = str(_value(row, "created_at", "") or "")
        try:
            at = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if at.tzinfo is None:
            at = at.replace(tzinfo=TZ)
        if since <= at <= now:
            kept.append(row)
    return kept


def summarize(
    rows: list[Any],
    *,
    days: int = DEFAULT_DAYS,
    now: datetime | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """按词聚合：次数、零结果次数、最后一次时间。"""
    moment = now or datetime.now(TZ)
    window = _within(rows, days=days, now=moment)
    buckets: dict[str, dict[str, Any]] = {}
    for row in window:
        term = str(_value(row, "q", "") or "")
        if not term:
            continue
        slot = buckets.setdefault(term, {"q": term, "count": 0, "zero": 0, "last_at": ""})
        slot["count"] += 1
        if int(_value(row, "zero", 0) or 0) == 1:
            slot["zero"] += 1
        stamp = str(_value(row, "created_at", "") or "")
        if stamp > slot["last_at"]:
            slot["last_at"] = stamp

    terms = sorted(buckets.values(), key=lambda item: (-item["count"], item["q"]))[: max(1, limit)]
    total = sum(item["count"] for item in buckets.values())
    zero_total = sum(item["zero"] for item in buckets.values())
    return {
        "days": days,
        "total": total,
        "zero": zero_total,
        "zero_rate": round(zero_total / total, 4) if total else 0.0,
        "unique": len(buckets),
        "terms": terms,
        "generated_at": moment.isoformat(timespec="seconds"),
    }

# ---- CSV 导出（纯函数，便于离线自检） ----

CSV_HEADER = ("关键词", "搜索次数", "零结果次数", "零结果率", "最后搜索时间")


def _rate(zero: int, total: int) -> str:
    if total <= 0:
        return "0%"
    return f"{zero / total:.0%}"


def _cell(value: object) -> str:
    text = str(value if value is not None else "")
    if any(ch in text for ch in [",", '"', "\n", "\r"]):
        return '"' + text.replace('"', '""') + '"'
    return text


def csv_text(terms: list[dict[str, object]], *, bom: bool = True) -> str:
    """把搜索词统计导成 CSV；默认加 BOM，Excel 打开中文不乱码。"""
    lines = [",".join(CSV_HEADER)]
    for row in terms:
        count = int(row.get("count", 0) or 0)
        zero = int(row.get("zero", 0) or 0)
        lines.append(
            ",".join(
                [
                    _cell(row.get("q", "")),
                    _cell(count),
                    _cell(zero),
                    _cell(_rate(zero, count)),
                    _cell(row.get("last_at", "")),
                ]
            )
        )
    body = "\r\n".join(lines) + "\r\n"
    return ("\ufeff" + body) if bom else body
