"""Alembic 环境：URL 取自 settings.database_url（.env 的 DATABASE_URL）。

用法：
    alembic upgrade head
    alembic revision -m "xxx"      # 本项目以 schema.sql 为准，新增迁移请手写

表结构不通过 SQLAlchemy 模型反射，而是由 migrations/versions/*.py 执行
`app/db/seed.py::schema_statements()` 返回的 SQL —— 与 `python -m app.db.seed` 完全同源。
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def get_url() -> str:
    url = settings.database_url or config.get_main_option("sqlalchemy.url") or ""
    if not url:
        raise SystemExit("未配置 DATABASE_URL，无法执行迁移")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:  # noqa: ANN001 - alembic 回调签名
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(get_url(), pool_pre_ping=True)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
