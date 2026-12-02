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
from pathlib import Path

from ..db.schema import statements
from ..db.seed_data import SOURCES_RAW
from ..db.seed_rows import SEED_PLAN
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="泥车知道采集流水线（离线夹具模式）")
    parser.add_argument("--db", default=str(API_DIR / "dev.db"), help="sqlite 目标库路径")
    parser.add_argument("--fixture", action="store_true", help="使用 tests/fixtures 下的本地页面")
    parser.add_argument("--dry-run", action="store_true", help="只打印报告，不写库")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出报告")
    args = parser.parse_args(argv)

    if not args.fixture:
        print("目前只实现了离线夹具模式，请加 --fixture（真实来源适配器在后续阶段）", file=sys.stderr)
        return 2

    raws: list[RawDoc] = fixtures.load_docs()
    db_path = Path(args.db)

    conn = None if args.dry_run else open_db(db_path)
    existing = existing_titles(conn) if conn else []

    rows, events, report = process(raws, sources_map(), existing)

    if conn is not None:
        with conn:
            conn.executemany(UPSERT_ITEM, rows)
            conn.executemany(UPSERT_EVENT, events)
            conn.executemany(UPSERT_SOURCE_LINK, source_links(rows))

    payload = {
        "raw": len(raws),
        "accepted": report.accepted,
        "drafts": report.drafts,
        "duplicates": report.duplicates,
        "rejected": report.rejected,
        "db": "dry-run" if args.dry_run else str(db_path),
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"读到 {len(raws)} 篇，入库 {len(rows)} 条（发布 {len(report.accepted)}，草稿 {len(report.drafts)}），"
              f"去重 {len(report.duplicates)}，拒绝 {len(report.rejected)}")
        for item_id in report.accepted:
            row = next(r for r in rows if r["id"] == item_id)
            print(f"  ✓ {row['category']:<12} {row['kind']:<7} {row['title'][:36]}")
        for title, dup in report.duplicates:
            print(f"  = 重复跳过：{title[:30]} → {dup}")
        for url, reason in report.rejected:
            print(f"  ✗ {url}：{reason}")

    return 0 if not report.rejected else 1


if __name__ == "__main__":
    raise SystemExit(main())
