"""采集 CLI（第二阶段的核心闭环）。

用法：
    python -m app.ingest.run --fixture --db ../../dev.db     # 用本地夹具跑通全流程
    python -m app.ingest.run --fixture --dry-run             # 只看报告，不写库

真实来源适配器（官网/机构号爬取）在第三、四阶段接入；本文件的职责是
"拿到 RawDoc 之后"的一切：合规校验、解析、分类、去重、入库。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from ..db import health_sql
from ..db.schema import statements
from ..db.seed_data import SOURCES_RAW
from ..db.seed_rows import SEED_PLAN
from ..db import run_repo
from ..services import runs as run_svc
from ..services import health as health_svc
from . import fixtures
from .pipeline import (
    UPSERT_EVENT,
    UPSERT_ITEM,
    UPSERT_SOURCE_LINK,
    RawDoc,
    process,
    source_links,
)

API_DIR = Path(__file__).resolve().parents[2]


def sources_map() -> dict[str, dict[str, object]]:
    return {str(src["id"]): dict(src) for src in SOURCES_RAW}


def open_db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    existing = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='items'"
    ).fetchone()
    if existing is None:
        for statement in statements():
            conn.execute(statement)

    # 采集依赖 categories / sources 两张基础表；空库先灌基线数据
    if conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0:
        for name, insert_sql, rows_fn in SEED_PLAN:
            if name in ("categories", "sources"):
                conn.executemany(insert_sql, rows_fn())

    conn.commit()
    return conn


def existing_titles(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    rows = conn.execute("SELECT id, title FROM items").fetchall()
    return [(str(r["id"]), str(r["title"])) for r in rows]


def report_source_health(
    conn: sqlite3.Connection,
    raws: list[RawDoc],
    rows: list[dict[str, object]],
    rejected: list[tuple[str, str]],
) -> dict[str, int]:
    """把本轮采集结果写回 sources（成功清零失败计数，失败累加并在阈值处自动暂停）。

    判定：该来源只要产出了入库条目或「重复跳过」就算成功；整批都被拒绝才算失败。
    返回各状态的来源数，供 CLI 打印。
    """
    now = datetime.now(health_svc.TZ)
    doc_source = {raw.url: raw.source_id for raw in raws}
    produced = Counter(str(row["source_id"]) for row in rows)
    failures: dict[str, str] = {}
    for url, reason in rejected:
        source_id = doc_source.get(url)
        if source_id:
            failures[str(source_id)] = reason

    touched = {str(sid) for sid in doc_source.values()}
    for source_id in sorted(touched):
        current = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        if current is None:
            continue
        source = dict(current)
        if source_id in failures and produced.get(source_id, 0) == 0:
            patch = health_svc.after_failure(source, failures[source_id], now=now)
            conn.execute(
                health_sql.TOUCH_FAILURE_SQL,
                {
                    "id": patch["id"],
                    "last_tried_at": patch["last_tried_at"],
                    "last_error": patch["last_error"],
                    "consecutive_failures": patch["consecutive_failures"],
                    "paused": 1 if patch["paused"] else 0,
                },
            )
        else:
            patch = health_svc.after_success(source, now=now, items=produced.get(source_id, 0))
            conn.execute(
                health_sql.TOUCH_SUCCESS_SQL,
                {
                    "id": patch["id"],
                    "last_ok_at": patch["last_ok_at"],
                    "last_tried_at": patch["last_tried_at"],
                    "last_item_count": patch["last_item_count"],
                },
            )
    return health_svc.summarize(
        [dict(row) for row in conn.execute(health_sql.LIST_SQL).fetchall()]
    )["counts"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="泥车知道采集流水线（夹具 / 真实官网适配器）")
    parser.add_argument("--db", default=str(API_DIR / "dev.db"), help="sqlite 目标库路径")
    parser.add_argument("--fixture", action="store_true", help="使用 tests/fixtures 下的本地页面")
    parser.add_argument("--source", default="", help="真实来源适配器 id（如 seu_jwc），需要联网")
    parser.add_argument("--limit", type=int, default=5, help="真实来源每轮最多抓几条")
    parser.add_argument("--dry-run", action="store_true", help="只打印报告，不写库")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出报告")
    args = parser.parse_args(argv)

    rejected: list[tuple[str, str]] = []
    started_at = run_svc.now_iso()
    if args.source:
        from . import adapters

        table = adapters.sources()
        if args.source not in table:
            print(f"未知适配器：{args.source}（可选：{', '.join(table)}）", file=sys.stderr)
            return 2
        raws, rejected = adapters.collect(args.source, limit=max(1, args.limit))
        if not raws:
            print(f"抓取失败，没有拿到条目：{rejected[:1]}", file=sys.stderr)
            return 1
    elif args.fixture:
        raws = fixtures.load_docs()
    else:
        print("请指定 --fixture 或 --source seu_jwc", file=sys.stderr)
        return 2

    if rejected:
        print(f"列表阶段跳过 {len(rejected)} 条（平台限制或抓取失败）", file=sys.stderr)
    db_path = Path(args.db)

    conn = None if args.dry_run else open_db(db_path)
    existing = existing_titles(conn) if conn else []

    rows, events, report = process(raws, sources_map(), existing)
    report.rejected.extend(rejected)

    if conn is not None:
        with conn:
            conn.executemany(UPSERT_ITEM, rows)
            conn.executemany(UPSERT_EVENT, events)
            conn.executemany(UPSERT_SOURCE_LINK, source_links(rows))
            health_counts = report_source_health(conn, raws, rows, report.rejected)
    else:
        health_counts = {status: 0 for status in health_svc.HEALTH_STATUSES}

    finished_at = run_svc.now_iso()
    run_row = run_repo.build_row(
        source_id=args.source or "fixture",
        trigger="cli",
        started_at=started_at,
        finished_at=finished_at,
        fetched=len(raws),
        inserted=len(rows),
        duplicates=len(report.duplicates),
        rejected=len(report.rejected),
        error="; ".join(t for t, _ in report.rejected[:1]) if not rows else "",
    )
    if conn is not None:
        with conn:
            run_repo.record(conn, run_row)

    payload = {
        "raw": len(raws),
        "accepted": report.accepted,
        "drafts": report.drafts,
        "duplicates": report.duplicates,
        "rejected": report.rejected,
        "source_health": health_counts,
        "db": "dry-run" if args.dry_run else str(db_path),
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        verb = "解析" if args.dry_run else "入库"
        tail = "，dry-run 未写库" if args.dry_run else ""
        print(f"读到 {len(raws)} 篇，{verb} {len(rows)} 条（发布 {len(report.accepted)}，草稿 {len(report.drafts)}），"
              f"去重 {len(report.duplicates)}，拒绝 {len(report.rejected)}{tail}")
        for item_id in report.accepted:
            row = next(r for r in rows if r["id"] == item_id)
            print(f"  ✓ {row['category']:<12} {row['kind']:<7} {row['title'][:36]}")
        for title, dup in report.duplicates:
            print(f"  = 重复跳过：{title[:30]} → {dup}")
        for url, reason in report.rejected:
            print(f"  ✗ {url}：{reason}")
        print(f"来源健康度：{health_svc.counts_line(health_counts)}")

    return 0 if not report.rejected else 1


if __name__ == "__main__":
    raise SystemExit(main())
