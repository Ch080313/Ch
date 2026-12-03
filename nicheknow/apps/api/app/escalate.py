"""申诉超时扫描 CLI：把等待过久的待处理申诉升级并写审计。

用法：
    python -m app.escalate --once                 # 扫一轮，超时的写审计
    python -m app.escalate --once --dry-run       # 只看会升级谁
    python -m app.escalate --once --json          # 机器可读

生产环境用 systemd timer 每小时跑一次即可；任务幂等（审计 id 由申诉 id 派生），
重复跑不会刷出重复记录。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .core.config import settings
from .db import escalation_repo
from .db import appeal_repo
from .services import escalation


async def _run(*, dry_run: bool) -> dict[str, object]:
    appeal_repo.reset_memory()
    if not settings.database_url:
        return await escalation_repo.run(None, dry_run=dry_run)

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = create_async_engine(settings.database_url, future=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            return await escalation_repo.run(session, dry_run=dry_run)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="泥车知道申诉超时升级")
    parser.add_argument("--once", action="store_true", help="只跑一轮（当前唯一的模式）")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写库")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    args = parser.parse_args(argv)

    if not args.once:
        print("目前只支持 --once（常驻调度交给 systemd timer）", file=sys.stderr)
        return 2

    result = asyncio.run(_run(dry_run=args.dry_run))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"待处理 {result['scanned']} 条（时限 {escalation.SLA_HOURS} 小时，"
            f"{escalation.ESCALATE_HOURS} 小时升级）：{result['summary']}"
        )
        for row in result["items"]:
            print(f"  · {row['appeal_id']} 已等 {row['age_hours']:.0f} 小时")
        if args.dry_run:
            print("dry-run：未写审计")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
