"""SEO 出口：sitemap.xml 与 robots.txt（薄路由，逻辑在 app/services/seo.py）。

爬虫只认域名根路径的 `/sitemap.xml`、`/robots.txt`，Web 侧在 `next.config.ts`
用 rewrite 把这两个根路径转发到 `/v1/...`，这里只需按 API 前缀暴露。
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import guide_repo, repo
from ..db.session import get_session
from ..services.seo import MAX_URLS, build_robots, build_sitemap

router = APIRouter(tags=["seo"])

SessionDep = Annotated[AsyncSession | None, Depends(get_session)]

SITEMAP_HEADERS = {"Cache-Control": "public, max-age=3600"}


@router.get(
    "/sitemap.xml",
    summary="站点地图（供搜索引擎抓取）",
    response_class=Response,
    responses={200: {"content": {"application/xml": {}}}},
)
async def sitemap(session: SessionDep) -> Response:
    items = await repo.pool(session, limit=MAX_URLS)
    # 指南数量有限（当前 10 条），全量收录；条目用 MAX_URLS 截断，指南不截断
    guides, _ = await guide_repo.list_guides(session, page_size=MAX_URLS)
    body = build_sitemap(items, guides=guides, today=date.today())
    return Response(content=body, media_type="application/xml; charset=utf-8", headers=SITEMAP_HEADERS)


@router.get(
    "/robots.txt",
    summary="爬虫规则",
    response_class=Response,
    responses={200: {"content": {"text/plain": {}}}},
)
async def robots() -> Response:
    return Response(content=build_robots(), media_type="text/plain; charset=utf-8", headers=SITEMAP_HEADERS)
