"""管理后台鉴权：单一口令 + 定长比较。

设计约束（来自 PRD §8.4 与 AGENTS.md 硬约束）：
- **默认关闭**：`ADMIN_TOKEN` 为空时整个 `/v1/admin/*` 返回 503，演示环境不会因为忘记配口令而裸奔；
- **不落库**：口令只从环境变量读，不进数据库、不进日志（审计日志里也不写）；
- **定长比较**：用 `hmac.compare_digest`，避免逐字节比较泄漏前缀；
- 只认 `X-Admin-Token` 请求头，不认 query（query 会进访问日志与浏览器历史）。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from ..services.moderation import authorize
from .config import settings

ADMIN_HEADER = "X-Admin-Token"


def admin_enabled() -> bool:
    return bool(settings.admin_token)


async def require_admin(
    x_admin_token: Annotated[str | None, Header(alias=ADMIN_HEADER)] = None,
) -> str:
    """返回操作者标识（MVP 只有 `admin` 一个角色，后续接账号体系再扩展）。"""
    verdict = authorize(x_admin_token, settings.admin_token)
    if verdict is None:
        return "admin"
    code, detail = verdict
    headers = {"WWW-Authenticate": ADMIN_HEADER} if code == status.HTTP_401_UNAUTHORIZED else None
    raise HTTPException(status_code=code, detail=detail, headers=headers)


AdminUser = Annotated[str, Depends(require_admin)]
