"""申诉的状态机与恢复规则（纯标准库，可离线自检）。

背景：条目被「隐藏 / 下线」是管理员单方面的动作，被处理方应有申辩的机会。
这里只回答三个问题：
1. 什么时候可以申诉——条目处于 hidden / removed 才有意义（published 的条目没人拦你）；
2. 申诉怎么流转——pending 只能出边到 accepted / rejected，出边后不可再改；
3. 受理后恢复到什么状态——按审计日志里「被处理前的状态」回滚，而不是无脑 published。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

APPEAL_STATUSES = ("pending", "accepted", "rejected")
APPEAL_ACTIONS = ("accept", "reject")
ACTION_LABEL = {"accept": "受理", "reject": "驳回"}

# 只有这两个状态的条目才「被拦过」，才谈得上申诉
APPEALABLE_ITEMS = {"hidden", "removed"}

# 回滚目标：hidden 之前通常是 published；removed 之前可能是 hidden 或 published
RESTORE_TARGETS: dict[str, set[str]] = {
    "hidden": {"published"},
    "removed": {"hidden", "published"},
}

MIN_REASON = 10
MAX_REASON = 500


class DomainError(Exception):
    """业务规则拒绝（路由层映射成 404/409/422）。"""


class AppealNotFound(DomainError):
    pass


class AppealClosed(DomainError):
    pass


class AppealBlocked(DomainError):
    pass


class RestoreError(DomainError):
    pass


def can_appeal(item_status: str) -> bool:
    """条目当前状态是否允许申诉。"""
    return item_status in APPEALABLE_ITEMS


def validate_reason(reason: str) -> list[str]:
    """申诉理由的校验：既不能敷衍（太短），也不能当留言板（太长）。"""
    text = (reason or "").strip()
    problems: list[str] = []
    if len(text) < MIN_REASON:
        problems.append(f"申诉理由至少 {MIN_REASON} 个字，把情况说清楚才好处理")
    if len(text) > MAX_REASON:
        problems.append(f"申诉理由最多 {MAX_REASON} 个字")
    return problems


def appeal_id(user_id: str, item_id: str, created_at: str) -> str:
    raw = "|".join((user_id, item_id, created_at))
    return "app-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def audit_id(actor: str, target_type: str, target_id: str, action: str, created_at: str) -> str:
    raw = "|".join((actor, target_type, target_id, action, created_at))
    return "aud-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def restore_target(current: str, previous: str | None) -> str | None:
    """受理后条目该回到哪个状态；不合法的组合返回 None。

    previous 来自审计日志的 from_status（被隐藏/下线之前的真实状态）。
    取不到历史时给一个保守默认：hidden → published，removed → hidden。
    """
    allowed = RESTORE_TARGETS.get(current, set())
    if previous and previous in allowed:
        return previous
    if not previous:
        return "published" if current == "hidden" else "hidden"
    return None


@dataclass
class Decision:
    appeal_from: str
    appeal_to: str
    item_id: str
    item_from: str | None
    item_to: str | None
    audits: list[dict[str, object]] = field(default_factory=list)


def plan_decision(
    appeal: dict[str, object],
    *,
    action: str,
    note: str = "",
    actor: str = "admin",
    created_at: str,
    item_status: str,
    previous_status: str | None = None,
) -> Decision:
    """把「处理申诉」展开成要写的状态与审计行；不合法直接抛 DomainError。"""
    if action not in APPEAL_ACTIONS:
        raise RestoreError(f"未知操作：{action}")
    status = str(appeal.get("status") or "pending")
    if status != "pending":
        raise AppealClosed(f"该申诉已处理（当前状态：{status}）")

    appeal_to = "accepted" if action == "accept" else "rejected"
    item_to: str | None = None
    item_from: str | None = None

    if action == "accept":
        item_from = item_status
        if not can_appeal(item_from):
            raise RestoreError(f"条目当前状态为 {item_from}，无需恢复")
        item_to = restore_target(item_from, previous_status)
        if item_to is None:
            raise RestoreError(f"无法从 {item_from} 恢复到 {previous_status}")

    audits: list[dict[str, object]] = [
        {
            "id": audit_id(actor, "appeal", str(appeal["id"]), action, created_at),
            "actor": actor,
            "action": f"appeal_{action}",
            "target_type": "appeal",
            "target_id": str(appeal["id"]),
            "from_status": status,
            "to_status": appeal_to,
            "note": note,
            "created_at": created_at,
        }
    ]
    if item_to is not None and item_from is not None:
        audits.append(
            {
                "id": audit_id(actor, "item", str(appeal["item_id"]), action, created_at),
                "actor": actor,
                "action": f"appeal_{action}",
                "target_type": "item",
                "target_id": str(appeal["item_id"]),
                "from_status": item_from,
                "to_status": item_to,
                "note": note,
                "created_at": created_at,
            }
        )

    return Decision(
        appeal_from=status,
        appeal_to=appeal_to,
        item_id=str(appeal["item_id"]),
        item_from=item_from,
        item_to=item_to,
        audits=audits,
    )
