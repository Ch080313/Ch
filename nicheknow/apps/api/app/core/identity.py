"""访客身份依赖。

站点没有登录体系（PRD 里账号体系在 V1.1 之后），但收藏/订阅/举报必须能区分人：
前端首次访问生成 `crypto.randomUUID()` 存进 localStorage，之后每个请求带
`X-Client-Id` 头。服务端只用它派生不可反推的 `user_id`（见 `db/user_repo.py`），
不落原始指纹、不写 cookie，符合 PRD 第 8.4 节的隐私要求。
"""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

CLIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


async def client_id_header(
    x_client_id: Annotated[str | None, Header(alias="X-Client-Id")] = None,
) -> str:
    if not x_client_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="缺少 X-Client-Id 请求头：请先在前端生成本地标识",
        )
    if not CLIENT_ID_PATTERN.match(x_client_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Client-Id 只接受 8–64 位字母、数字、下划线或短横线",
        )
    return x_client_id


ClientId = Annotated[str, Depends(client_id_header)]
