"""泥车知道 API 入口。

启动：uv run uvicorn app.main:app --reload --port 8000
文档：http://localhost:8000/docs
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .db.session import dispose, is_configured
from .routers import (
    admin,
    categories,
    discovery,
    feeds,
    guides,
    items,
    me,
    search,
    seo,
    sources,
    stats,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not is_configured():
        # 未配置数据库时仍可启动，路由层会回落到演示数据
        yield
        return
    try:
        yield
    finally:
        await dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="东南大学校园信息聚合：12 类活动与通知的浏览、检索与详情接口。",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

for router in (
    categories.router,
    items.router,
    search.router,
    discovery.router,
    me.router,
    feeds.router,
    seo.router,
    sources.router,
    stats.router,
    admin.router,
    guides.router,
):
    app.include_router(router, prefix=settings.api_prefix)


@app.get("/health", tags=["meta"], summary="健康检查")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "nicheknow-api",
        "version": "0.2.0",
        "db": "configured" if is_configured() else "demo",
    }


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"name": "泥车知道 API", "docs": "/docs", "health": "/health"}
