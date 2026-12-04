"""站点看板接口：只读，不含任何个人数据。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from ..db import stats_repo
from ..db.session import get_session

router = APIRouter(tags=["stats"])

Session = Annotated[Any, Depends(get_session)]


@router.get("/stats")
async def get_stats(session: Session) -> dict[str, Any]:
    """首页/关于页的公开数字：总量、本周新增、分类分布、校区分布。"""
    return await stats_repo.build(session)
