"""按来源批量采集：给 systemd timer / cron 一个入口。

一次只跑一个来源，任何一个失败都不影响其余来源；失败的来源可以再试一轮。
退出码：0 = 至少一个来源成功入库，1 = 全部失败或没有成功入库。
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from . import adapters
from . import run as run_mod

DEFAULT_LIMIT = 5
DEFAULT_RETRIES = 1
DEFAULT_RETRY_DELAY = 15
# 连续失败到这个次数就先别跑了：站点改版时每 6 小时撞一次墙没有意义，
# 等人工看过 last_error 再 --force 重开。
DEFAULT_MAX_FAILURES = 3


def plan(table: dict[str, dict[str, str]] | None = None, *, limit: int = DEFAULT_LIMIT) -> list[tuple[str, str, int]]:
    """要跑哪些来源：返回 (source_id, name, limit)，按 id 排序，保证日志顺序稳定。"""
    sources = table if table is not None else adapters.sources()
    return [(sid, str(sources[sid].get("name", sid)), limit) for sid in sorted(sources)]


def load_failures(db: str) -> dict[str, int]:
    """从库里读每个来源的连续失败次数；没有库、没表都当作 0，不让批量采集因此挂掉。"""
    if not db:
        return {}
    import sqlite3

    try:
        conn = sqlite3.connect(db)
        try:
            cur = conn.execute("SELECT id, consecutive_failures FROM sources")
            return {str(row[0]): int(row[1] or 0) for row in cur.fetchall()}
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - 首轮还没建表是正常情况
        return {}


def split_backoff(
    rows: list[tuple[str, str, int]],
    failures: dict[str, int],
    *,
    max_failures: int = DEFAULT_MAX_FAILURES,
    force: bool = False,
) -> tuple[list[tuple[str, str, int]], list[tuple[str, int]]]:
    """把「连续失败太多」的来源挑出去，返回 (要跑的, [(source_id, 次数)])。"""
    if force or max_failures <= 0:
        return list(rows), []
    run: list[tuple[str, str, int]] = []
    skipped: list[tuple[str, int]] = []
    for row in rows:
        count = int(failures.get(row[0], 0))
        if count >= max_failures:
            skipped.append((row[0], count))
        else:
            run.append(row)
    return run, skipped


def run_round(rows: list[tuple[str, str, int]], *, db: str = "", dry_run: bool = False) -> list[dict[str, object]]:
    """跑一轮，返回每个来源的结果；单源异常也收进结果，不向外抛。"""
    results: list[dict[str, object]] = []
    for source_id, name, limit in rows:
        argv_child = ["--source", source_id, "--limit", str(limit)]
        if db:
            argv_child += ["--db", db]
        if dry_run:
            argv_child.append("--dry-run")
        print(f"\n=== {source_id}（{name}）===", flush=True)
        try:
            code = run_mod.main(argv_child)
        except Exception as exc:  # noqa: BLE001 - 一个来源炸了不能拖垮整轮
            print(f"采集异常：{exc}", file=sys.stderr)
            code = 1
        results.append({"source_id": source_id, "name": name, "rc": code})
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按来源批量采集（systemd timer / cron 用）")
    parser.add_argument("--db", default="", help="数据库路径；留空用默认 dev.db")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="每个来源每轮最多抓几条")
    parser.add_argument("--retries", type=int, default=DEFAULT_RETRIES, help="失败来源再试几轮（0 = 不重试）")
    parser.add_argument("--retry-delay", type=float, default=DEFAULT_RETRY_DELAY, help="重试前等待秒数（dry-run 不等待）")
    parser.add_argument(
        "--max-failures",
        type=int,
        default=DEFAULT_MAX_FAILURES,
        help="连续失败达到 N 次的来源先跳过（0 = 不跳过）",
    )
    parser.add_argument("--force", action="store_true", help="忽略退避，失败过的来源也照跑")
    parser.add_argument("--dry-run", action="store_true", help="只解析不写库")
    parser.add_argument("--json", action="store_true", help="汇总用 JSON 输出")
    args = parser.parse_args(argv)

    rows = plan(limit=max(1, args.limit))
    failures = load_failures(args.db)
    rows, skipped = split_backoff(
        rows, failures, max_failures=args.max_failures, force=args.force
    )
    if skipped:
        detail = "、".join(f"{sid}（连续失败 {n} 次）" for sid, n in skipped)
        print(f"退避跳过：{detail}；确认站点恢复后加 --force 重跑", flush=True)
    if not rows:
        if args.json:
            print(json.dumps({"sources": [], "ok": 0, "total": 0, "failed": [], "skipped": [s for s, _ in skipped], "retried": []}, ensure_ascii=False, indent=2))
        else:
            print("所有来源都在退避中，本轮不跑")
        return 1

    results = run_round(rows, db=args.db, dry_run=args.dry_run)

    retried: list[str] = []
    for attempt in range(1, max(0, args.retries) + 1):
        failed = [r for r in results if r["rc"] != 0]
        if not failed:
            break
        ids = {str(r["source_id"]) for r in failed}
        retry_rows = [row for row in rows if row[0] in ids]
        print(f"\n重试第 {attempt} 轮：{', '.join(sorted(ids))}", flush=True)
        if not args.dry_run and args.retry_delay > 0:
            time.sleep(args.retry_delay)
        retried.extend(sorted(ids))
        again = run_round(retry_rows, db=args.db, dry_run=args.dry_run)
        by_id = {str(r["source_id"]): r for r in again}
        for item in results:
            replacement = by_id.get(str(item["source_id"]))
            if replacement is not None and replacement["rc"] == 0:
                item["rc"] = 0
                item["retried"] = True

    ok = sum(1 for r in results if r["rc"] == 0)
    failed = [str(r["source_id"]) for r in results if r["rc"] != 0]
    if args.json:
        print(
            json.dumps(
                {
                    "sources": results,
                    "ok": ok,
                    "total": len(results),
                    "failed": failed,
                    "skipped": [s for s, _ in skipped],
                    "retried": retried,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"\n本轮完成：{ok}/{len(results)} 个来源成功")
        if skipped:
            print(f"退避跳过 {len(skipped)} 个：{', '.join(s for s, _ in skipped)}")
        if failed:
            print(f"仍失败：{', '.join(failed)}（原因见上方日志与 crawl_runs）")
    return 0 if ok > 0 else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
