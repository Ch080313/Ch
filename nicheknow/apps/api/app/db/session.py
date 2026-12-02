"""数据库会话。

设计：**未配置 `DATABASE_URL` 时不创建引擎**，`get_session()` 直接产出 None，
上层仓库函数据此回落演示数据——这样 `pnpm dev` + 空后端也能跑通整条链路，
而一旦部署了 PostgreSQL，只需配置环境变量，不需要改任何路由代码。
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ..core.config import settings

_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def is_configured() -> bool:
    return bool(settings.database_url.strip())


def get_engine():
    global _engine, _session_factory
    if not is_configured():
        return None
    if _engine is None:
        _engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


async def get_session() -> AsyncIterator[AsyncSession | None]:
    """FastAPI 依赖：有数据库给会话，没有就给 None。"""
    if not is_configured():
        yield None
        return

    get_engine()
    assert _session_factory is not None
    async with _session_factory() as session:  # type: ignore[union-attr]
        yield session


async def dispose() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
