"""订阅提醒 CLI：扫一轮「即将开始的活动」，把提醒写进站内信。

用法：
    python -m app.notify --once                 # 跑一轮
    python -m app.notify --once --dry-run       # 只看会生成什么
    python -m app.notify --once --json          # 机器可读

生产环境用 systemd timer / APScheduler 每 15 分钟调用一次即可（见 TECH_DESIGN 第 4.6 节）：
任务幂等，重复跑不会重复投递。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from .core.config import settings
from .services import reminder


async def _run(*, dry_run: bool) -> dict[str, object]:
    if not settings.database_url:
        # 演示模式：没有数据库时直接跑内存回落，便于本地看效果
        return await reminder.run_digest(None, dry_run=dry_run)

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = create_async_engine(settings.database_url, future=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            return await reminder.run_digest(session, dry_run=dry_run)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="泥车知道订阅提醒（站内信）")
    parser.add_argument("--once", action="store_true", help="只跑一轮（当前唯一的模式）")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写库")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = parser.parse_args(argv)

    if not args.once:
        print("目前只支持 --once（常驻调度交给 systemd timer / APScheduler）", file=sys.stderr)
        return 2

    result = asyncio.run(_run(dry_run=args.dry_run))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"提醒窗口 {result['window_hours']} 小时：新增 {result['created']} 条，"
            f"已存在跳过 {result['skipped']} 条"
        )
        for row in result["items"]:
            print(f"  · {row['title'][:32]} ｜ {row['body']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
