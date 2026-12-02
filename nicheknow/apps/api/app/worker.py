"""采集 worker（第三阶段接入 Celery 前的纯标准库版本）。

职责：按固定间隔跑一轮采集 → 解析 → 去重 → 入库，并打印/返回本轮摘要。
Celery 接入时只需把 `run_once` 注册成任务、把 `run_forever` 换成 beat 调度，
业务逻辑（app/ingest/*）不变。
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from .ingest import fixtures
from .ingest.pipeline import UPSERT_EVENT, UPSERT_ITEM, UPSERT_SOURCE_LINK, process, source_links
from .ingest.run import API_DIR, existing_titles, open_db, sources_map


def run_once(db_path: Path) -> dict[str, Any]:
    """跑一轮（当前数据源为离线夹具，真实适配器在后续阶段替换 fixtures.load_docs）。"""
    raws = fixtures.load_docs()
    conn = open_db(db_path)
    try:
        rows, events, report = process(raws, sources_map(), existing_titles(conn))
        with conn:
            conn.executemany(UPSERT_ITEM, rows)
            conn.executemany(UPSERT_EVENT, events)
            conn.executemany(UPSERT_SOURCE_LINK, source_links(rows))
        return {
            "processed": len(raws),
            "accepted": len(report.accepted),
            "drafts": len(report.drafts),
            "duplicates": len(report.duplicates),
            "rejected": len(report.rejected),
            "items": [row["id"] for row in rows],
        }
    finally:
        conn.close()


def run_forever(db_path: Path, interval: int) -> None:
    while True:
        summary = run_once(db_path)
        print(json.dumps(summary, ensure_ascii=False))
        time.sleep(interval)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="泥车知道采集 worker")
    parser.add_argument("--db", default=str(API_DIR / "dev.db"))
    parser.add_argument("--once", action="store_true", help="只跑一轮")
    parser.add_argument("--interval", type=int, default=3600, help="轮询间隔（秒）")
    args = parser.parse_args(argv)

    if args.once:
        print(json.dumps(run_once(Path(args.db)), ensure_ascii=False))
        return 0
    run_forever(Path(args.db), max(60, args.interval))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
