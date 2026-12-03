"""反馈处理的状态机与鉴权判定（纯标准库，可离线自检）。

放在 services 而不是 router 里，是为了让「谁能操作、什么状态能变成什么」这套规则
在没有 FastAPI / pydantic 的机器上也能被真实执行和断言——路由层只做 HTTP 映射。
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field

REPORT_STATUSES = ("open", "handled", "rejected")
ITEM_STATUSES = ("draft", "published", "hidden", "removed")
ACTIONS = ("remove", "hide", "reject")

ACTION_LABEL = {"remove": "下线", "hide": "隐藏", "reject": "驳回"}

# 条目状态机：只能单向收紧，不能从 removed 复活
ITEM_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"hidden", "removed"},
    "published": {"hidden", "removed"},
    "hidden": {"removed"},
    "removed": set(),
}


class DomainError(Exception):
    """业务规则拒绝（路由层映射成 409/404）。"""


class ReportNotFound(DomainError):
    pass


class ReportClosed(DomainError):
    pass


class TransitionError(DomainError):
    pass


def authorize(provided: str | None, expected: str) -> tuple[int, str] | None:
    """返回 None 表示通过；否则 (HTTP 状态码, 中文提示)。

    - 未配置口令 → 503（后台整体关闭）
    - 未带口令 → 401
    - 口令错误 → 403
    """
    if not expected:
        return 503, "管理后台未启用：请先在环境变量中配置 ADMIN_TOKEN"
    if not provided:
        return 401, "缺少管理口令"
    if not hmac.compare_digest(provided, expected):
        return 403, "管理口令不正确"
    return None


def report_transition(action: str) -> str | None:
    return {"remove": "handled", "hide": "handled", "reject": "rejected"}.get(action)


def item_transition(current: str, target: str) -> str | None:
    """合法则返回目标状态；`current == target` 视为幂等成立；否则 None。"""
    if current == target:
        return target
    if target in ITEM_TRANSITIONS.get(current, set()):
        return target
    return None


def audit_id(actor: str, target_type: str, target_id: str, action: str, created_at: str) -> str:
    raw = "|".join((actor, target_type, target_id, action, created_at))
    return "aud-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


@dataclass
class Plan:
    report_from: str
    report_to: str
    item_from: str | None
    item_to: str | None
    audits: list[dict[str, object]] = field(default_factory=list)


def plan_resolution(
    report: dict[str, object],
    *,
    action: str,
    note: str = "",
    actor: str = "admin",
    created_at: str,
) -> Plan:
    """把一次「处理反馈」展开成要写的状态与审计行；不合法就抛 DomainError。"""
    if action not in ACTIONS:
        raise TransitionError(f"未知操作：{action}")
    status = str(report.get("status") or "open")
    if status != "open":
        raise ReportClosed(f"该反馈已处理（当前状态：{status}）")

    report_to = report_transition(action)
    assert report_to is not None

    item_to: str | None = None
    item_from: str | None = None
    if action in ("remove", "hide"):
        item_from = str(report.get("item_status") or "published")
        item_to = item_transition(item_from, "removed" if action == "remove" else "hidden")
        if item_to is None:
            raise TransitionError(f"条目状态 {item_from} 不能变更为 {action}")

    audits: list[dict[str, object]] = [
        {
            "id": audit_id(actor, "report", str(report["id"]), action, created_at),
            "actor": actor,
            "action": action,
            "target_type": "report",
            "target_id": str(report["id"]),
            "from_status": status,
            "to_status": report_to,
            "note": note,
            "created_at": created_at,
        }
    ]
    if item_to is not None and item_from is not None:
        audits.append(
            {
                "id": audit_id(actor, "item", str(report["item_id"]), action, created_at),
                "actor": actor,
                "action": action,
                "target_type": "item",
                "target_id": str(report["item_id"]),
                "from_status": item_from,
                "to_status": item_to,
                "note": note,
                "created_at": created_at,
            }
        )

    return Plan(report_from=status, report_to=report_to, item_from=item_from, item_to=item_to, audits=audits)
