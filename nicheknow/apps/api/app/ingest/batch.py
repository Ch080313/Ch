"""按来源批量采集：给 systemd timer / cron 一个入口。

一次只跑一个来源，任何一个失败都不影响其余来源；退出码用于告警：
0 = 至少一个来源成功入库，1 = 全部失败或没有成功入库。
"""

from __future__ import annotations

import argparse
import sys

from . import adapters
from . import run as run_mod

DEFAULT_LIMIT = 5


def plan(table: dict[str, dict[str, str]] | None = None, *, limit: int = DEFAULT_LIMIT) -> list[tuple[str, str, int]]:
    """要跑哪些来源：返回 (source_id, name, limit)，按 id 排序，保证日志顺序稳定。"""
    sources = table if table is not None else adapters.sources()
    return [(sid, str(sources[sid].get("name", sid)), limit) for sid in sorted(sources)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按来源批量采集（systemd timer / cron 用）")
    parser.add_argument("--db", default="", help="数据库路径；留空用默认 dev.db")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="每个来源每轮最多抓几条")
    parser.add_argument("--dry-run", action="store_true", help="只解析不写库")
    parser.add_argument("--json", action="store_true", help="汇总用 JSON 输出")
    args = parser.parse_args(argv)

    rows = plan(limit=max(1, args.limit))
    results: list[dict[str, object]] = []
    for source_id, name, limit in rows:
        argv_child = ["--source", source_id, "--limit", str(limit)]
        if args.db:
            argv_child += ["--db", args.db]
        if args.dry_run:
            argv_child.append("--dry-run")
        print(f"\n=== {source_id}（{name}）===", flush=True)
        code = run_mod.main(argv_child)
        results.append({"source_id": source_id, "name": name, "rc": code})

    ok = sum(1 for r in results if r["rc"] == 0)
    if args.json:
        import json

        print(json.dumps({"sources": results, "ok": ok, "total": len(results)}, ensure_ascii=False, indent=2))
    else:
        print(f"\n本轮完成：{ok}/{len(results)} 个来源成功")
    return 0 if ok > 0 else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
