"""Meilisearch 兜底召回。

定位：**不是主检索**。站内检索由 `app.search.engine`（词法 + 规则精排）负责，
Meilisearch 只在两个场景出场：

1. 本地引擎零结果时的「宽松召回」——Meili 的 typo tolerance 能救回拼错的词；
2. 将来数据量上来后作为候选召回层（V1.x，见 PRD 4.4）。

设计约束：
- 没配置 `MEILISEARCH_URL` 时全部函数立即返回空，不抛异常、不打日志；
- 请求失败进入 **60 秒冷却**，避免每个零结果请求都等一次超时；
- 只回 id 列表，排序仍由本地引擎决定——两套排序混用会让结果变得不可解释。
"""

from __future__ import annotations

import os
import time
from typing import Any

try:  # 离线自检环境没有 pydantic-settings，退回读环境变量
    from ..core.config import settings
except Exception:  # noqa: BLE001
    settings = None  # type: ignore[assignment]

INDEX = "items"
TIMEOUT = 2.5
COOLDOWN_SECONDS = 60.0

_down_until: float = 0.0


def _cfg(name: str, env: str, default: str = "") -> str:
    if settings is not None:
        value = getattr(settings, name, default)
        if value is not None:
            return str(value)
    return os.environ.get(env, default)


def is_enabled() -> bool:
    return bool(_cfg("meilisearch_url", "MEILISEARCH_URL").strip())


def _base() -> str:
    return _cfg("meilisearch_url", "MEILISEARCH_URL").strip().rstrip("/")


def _headers() -> dict[str, str]:
    key = _cfg("meilisearch_key", "MEILISEARCH_KEY").strip()
    return {"Authorization": f"Bearer {key}"} if key else {}


def cooling() -> bool:
    return time.monotonic() < _down_until


def mark_down() -> None:
    global _down_until
    _down_until = time.monotonic() + COOLDOWN_SECONDS


def reset() -> None:
    """测试用：清掉冷却状态。"""
    global _down_until
    _down_until = 0.0


def candidate_ids(query: str, *, limit: int = 40, category: str | None = None) -> list[str]:
    """宽松召回：返回命中的条目 id（按 Meili 自身排序），失败返回空列表。"""
    if not is_enabled() or not query.strip() or cooling():
        return []

    try:
        import httpx

        body: dict[str, Any] = {"q": query, "limit": max(1, min(limit, 100))}
        if category:
            body["filter"] = f"category = {category}"
        with httpx.Client(base_url=_base(), headers=_headers(), timeout=TIMEOUT) as client:
            res = client.post(f"/indexes/{INDEX}/search", json=body)
            res.raise_for_status()
            hits = res.json().get("hits", [])
        return [str(h.get("id")) for h in hits if isinstance(h, dict) and h.get("id")]
    except Exception:  # noqa: BLE001 —— 兜底能力不该把主链路带崩
        mark_down()
        return []


def status() -> dict[str, Any]:
    return {
        "enabled": is_enabled(),
        "cooling_down": cooling(),
        "cooldown_seconds": COOLDOWN_SECONDS,
    }
