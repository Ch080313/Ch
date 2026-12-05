"""相关推荐：条目 ↔ 条目、条目 ↔ 指南 的互链规则（纯函数，可离线断言）。

为什么单独一层：推荐是产品规则（同类目优先、标签次之、校区兜底），
不应该散落在两个路由里；这里同时给前端提供「为什么推荐」的理由文案。
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Iterable

# 打分权重：同类目最重要，其次是共同标签，校区/来源只做微弱加分
W_SAME_CATEGORY = 3.0
W_TAG = 2.0
W_BIGRAM = 0.5
W_CAMPUS = 1.0
W_SOURCE = 0.5

MAX_TAG_BONUS = 6.0
MAX_BIGRAM_BONUS = 2.0
LIMIT_MIN = 1
LIMIT_MAX = 8

_SPLIT = re.compile(r"[,，、;；|\s]+")
_ASCII_WORD = re.compile(r"[a-z0-9]{2,}")


def _get(row: Any, key: str, default: Any = "") -> Any:
    if isinstance(row, dict):
        return row.get(key, default)
    return getattr(row, key, default)


def tags_of(row: Any) -> set[str]:
    """标签统一成小写集合，兼容 DB 的逗号文本与内存里的数组。"""
    value = _get(row, "tags", [])
    if isinstance(value, str):
        parts = _SPLIT.split(value)
    else:
        parts = [str(part) for part in value or []]
    return {part.strip().lower() for part in parts if part.strip()}


def _bigrams(text: str) -> set[str]:
    """中文按二元组切、英文按词切，用于标题/摘要的弱相关。"""
    lowered = str(text or "").lower()
    grams = set(_ASCII_WORD.findall(lowered))
    han = re.sub(r"[^\u4e00-\u9fff]", "", lowered)
    grams.update(han[i : i + 2] for i in range(len(han) - 1))
    return grams


def text_of(row: Any) -> str:
    return " ".join(
        [
            str(_get(row, "title", "")),
            str(_get(row, "summary", "")),
            " ".join(sorted(tags_of(row))),
        ]
    )


def _when(raw: Any) -> datetime | None:
    """ISO 文本 → datetime（带时区）；解析不出来返回 None。"""
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _stamp(row: Any) -> float:
    """排序用时间戳：优先活动开始时间，其次是发布时间。"""
    raw = _get(row, "starts_at", None) or _get(row, "published_at", None)
    if isinstance(raw, datetime):
        moment = raw
    elif raw:
        try:
            moment = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            moment = datetime.min
    else:
        moment = datetime.min
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()


def limit_of(value: int, default: int = 4) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(LIMIT_MIN, min(LIMIT_MAX, number))


def reason_for(target: Any, candidate: Any) -> str:
    """给用户看的推荐理由（空字符串表示只有弱相关）。"""
    if _get(target, "category") and _get(target, "category") == _get(candidate, "category"):
        return "同类目"
    shared = tags_of(target) & tags_of(candidate)
    if shared:
        return f"同标签 · {sorted(shared)[0]}"
    if _get(target, "campus") and _get(target, "campus") == _get(candidate, "campus"):
        return "同校区"
    return ""


def score(target: Any, candidate: Any) -> float:
    """条目之间的相关度：同类目 3 + 共同标签（每个 2，封顶 6）+ 标题弱相关 + 校区 1 + 来源 0.5。"""
    if _get(target, "id") == _get(candidate, "id"):
        return -1.0
    total = 0.0
    if _get(target, "category") and _get(target, "category") == _get(candidate, "category"):
        total += W_SAME_CATEGORY
    shared = tags_of(target) & tags_of(candidate)
    if shared:
        total += min(MAX_TAG_BONUS, W_TAG * len(shared))
    if not shared:
        grams = _bigrams(str(_get(target, "title", ""))) & _bigrams(str(_get(candidate, "title", "")))
        # 二元组太容易撞（如「大学」），至少 2 个才算弱相关
        if len(grams) >= 2:
            total += min(MAX_BIGRAM_BONUS, W_BIGRAM * len(grams))
    if _get(target, "campus") and _get(target, "campus") == _get(candidate, "campus"):
        total += W_CAMPUS
    if _get(target, "source_name") and _get(target, "source_name") == _get(candidate, "source_name"):
        total += W_SOURCE
    return total


def rank_items(
    target: Any,
    pool: Iterable[Any],
    *,
    limit: int = 4,
    same_kind: bool = False,
) -> list[dict[str, Any]]:
    """按相关度排序候选条目，附上推荐理由；分数为 0 的不返回（宁缺毋滥）。"""
    size = limit_of(limit)
    scored: list[tuple[float, float, dict[str, Any]]] = []
    for row in pool:
        if _get(row, "id") == _get(target, "id"):
            continue
        status = _get(row, "status", "published")
        if status and status != "published":
            continue
        if same_kind and _get(row, "kind") and _get(row, "kind") != _get(target, "kind"):
            continue
        value = score(target, row)
        if value <= 0:
            continue
        data = dict(row) if isinstance(row, dict) else dict(row.model_dump())
        data["reason"] = reason_for(target, row)
        scored.append((value, _stamp(row), data))
    scored.sort(key=lambda row: (-row[0], -row[1]))
    return [row[2] for row in scored[:size]]


def guide_score(item: Any, guide: Any) -> float:
    """条目 → 指南：同类目 3，指南关键词命中条目标题/标签每个 2（封顶 6）。

    注意这里**不给校区加分**：同一校区的指南几乎覆盖所有条目，加了会变成「谁都能推荐」。
    """
    total = 0.0
    if _get(item, "category") and _get(item, "category") == _get(guide, "category"):
        total += W_SAME_CATEGORY
    haystack = text_of(item)
    hits = 0
    for keyword in guide_keywords(guide):
        if keyword and keyword.lower() in haystack:
            hits += 1
    if hits:
        total += min(MAX_TAG_BONUS, W_TAG * hits)
    return total


def guide_keywords(guide: Any) -> list[str]:
    value = _get(guide, "keywords", [])
    if isinstance(value, str):
        return [part.strip() for part in _SPLIT.split(value) if part.strip()]
    return [str(part).strip() for part in value or [] if str(part).strip()]


def rank_guides(item: Any, guides: Iterable[Any], *, limit: int = 3) -> list[dict[str, Any]]:
    """条目详情页的「相关办事指南」：只保留真正相关（分数 > 0）的，最多 3 条。"""
    size = limit_of(limit, default=3)
    scored: list[tuple[float, dict[str, Any]]] = []
    for guide in guides:
        value = guide_score(item, guide)
        if value <= 0:
            continue
        data = dict(guide) if isinstance(guide, dict) else dict(guide.model_dump())
        data["reason"] = "同类目" if _get(item, "category") == _get(guide, "category") else "关键词相关"
        scored.append((value, data))
    scored.sort(key=lambda row: -row[0])
    return [row[1] for row in scored[:size]]


def rank_items_for_guide(
    guide: Any, pool: Iterable[Any], *, limit: int = 4
) -> list[dict[str, Any]]:
    """指南详情页的「相关通知与活动」：同类目优先，其次指南关键词命中条目。"""
    size = limit_of(limit)
    words = [word.lower() for word in guide_keywords(guide)]
    scored: list[tuple[float, float, dict[str, Any]]] = []
    for row in pool:
        status = _get(row, "status", "published")
        if status and status != "published":
            continue
        value = 0.0
        if _get(row, "category") and _get(row, "category") == _get(guide, "category"):
            value += W_SAME_CATEGORY
        haystack = text_of(row)
        hits = sum(1 for word in words if word and word in haystack)
        if hits:
            value += min(MAX_TAG_BONUS, W_TAG * hits)
        if value <= 0:
            continue
        data = dict(row) if isinstance(row, dict) else dict(row.model_dump())
        data["reason"] = "同类目" if _get(row, "category") == _get(guide, "category") else "关键词相关"
        scored.append((value, _stamp(row), data))
    scored.sort(key=lambda row: (-row[0], -row[1]))
    return [row[2] for row in scored[:size]]

def nearby(
    target: Any,
    pool: Iterable[Any],
    *,
    limit: int = 3,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """同一校区还有什么可去：先给还没开始的活动（按开始时间升序），不够再用同校区通知补。

    与 `rank_items` 的区别：这里**不要求同类目**。用户站在某个校区，
    「这附近还有什么」才是问题；同校区的讲座与社团活动都应该出现。
    """
    size = max(LIMIT_MIN, min(LIMIT_MAX, int(limit)))
    moment = now or datetime.now(timezone.utc)
    campus = _get(target, "campus", "")
    target_id = _get(target, "id", "")
    if not campus:
        return []

    events: list[tuple[float, dict[str, Any]]] = []
    notices: list[tuple[float, dict[str, Any]]] = []
    for row in pool:
        if _get(row, "id", "") == target_id:
            continue
        if _get(row, "campus", "") != campus:
            continue
        status = _get(row, "status", "published")
        if status and status != "published":
            continue
        starts = _when(_get(row, "starts_at", ""))
        data = dict(row) if isinstance(row, dict) else dict(row.model_dump())
        data["reason"] = "同校区 · " + ("即将开始" if starts and starts >= moment else "近期")
        if _get(row, "kind", "notice") == "event" and starts and starts >= moment:
            events.append((starts.timestamp(), data))
        else:
            notices.append((_stamp(row), data))

    events.sort(key=lambda row: row[0])
    notices.sort(key=lambda row: -row[0])
    picked = [data for _, data in events[:size]]
    if len(picked) < size:
        picked.extend(data for _, data in notices[: size - len(picked)])
    return picked
