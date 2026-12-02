"""建表 + 灌种子数据。

用法：
    python -m app.db.seed              # 建表并灌入演示数据（幂等，可重复执行）
    python -m app.db.seed --schema     # 只建表
    python -m app.db.seed --reset      # 先删表再建（仅开发环境）

表结构与数据都来自代码仓库内的静态文件/字典，因此本机没有数据库时也能用同一套逻辑初始化；
迁移历史由 Alembic 管理（migrations/versions/0002_seed.py 与本文件共用 schema.sql）。
"""

from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from .schema import statements
from .seed_rows import SEED_PLAN

SCHEMA_VERSION = "0002"


def schema_statements() -> list[str]:
    """兼容旧调用点；实现见 `app/db/schema.py`。"""
    return statements()


async def apply(engine: AsyncEngine, *, with_data: bool = True) -> dict[str, int]:
    """建表（IF NOT EXISTS，幂等）并按外键顺序灌入种子数据。"""
    async with engine.begin() as conn:
        for statement in schema_statements():
            await conn.execute(text(statement))

        counts: dict[str, int] = {}
        if not with_data:
            return counts

        for name, sql_text, rows_fn in SEED_PLAN:
            rows = rows_fn()
            if rows:
                await conn.execute(text(sql_text), rows)
            counts[name] = len(rows)
        return counts


async def main() -> None:
    parser = argparse.ArgumentParser(description="初始化泥车知道的数据库")
    parser.add_argument("--schema", action="store_true", help="只建表，不灌数据")
    parser.add_argument("--reset", action="store_true", help="先 DROP 所有表（仅开发）")
    args = parser.parse_args()

    from .session import dispose, get_engine

    engine = get_engine()
    if engine is None:
        raise SystemExit("未配置 DATABASE_URL，无法初始化数据库")

    if args.reset:
        async with engine.begin() as conn:
            for table in (
                "reports",
                "subscriptions",
                "favorites",
                "users",
                "events",
                "item_sources",
                "items",
                "sources",
                "categories",
            ):
                await conn.execute(text(f"DROP TABLE IF EXISTS {table}"))

    counts = await apply(engine, with_data=not args.schema)
    print("初始化完成：", counts)
    await dispose()


if __name__ == "__main__":
    asyncio.run(main())
