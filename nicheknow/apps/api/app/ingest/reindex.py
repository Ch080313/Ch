"""把已发布条目重建进 Meilisearch。

生产用法：
    python -m app.ingest.reindex            # 全量重建
    python -m app.ingest.reindex --dry-run  # 只统计

设计取舍：没有 Meilisearch 配置时**不报错退出**，而是打印一条说明并返回 0——
演示环境、离线自检、以及「先上线再启检索」的过渡期都会走到这条路径。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any

from ..core.config import settings

BATCH = 500
INDEX = "items"


def _payload(item: dict[str, Any]) -> dict[str, Any]:
    """只推检索需要的字段；正文不推，避免版权风险。"""
    return {
        "id": item.get("id"),
        "title": item.get("title") or "",
        "summary": item.get("summary") or "",
        "tags": item.get("tags") or [],
        "category": item.get("category") or "",
        "campus": item.get("campus") or "",
        "kind": item.get("kind") or "",
        "organizer": item.get("organizer") or "",
        "venue": item.get("venue") or "",
        "source_name": item.get("source_name") or "",
        "published_at": item.get("published_at") or "",
        "starts_at": item.get("starts_at") or "",
    }


async def _rows(limit: int) -> list[dict[str, Any]]:
    """从数据库取已发布条目；没有数据库时回落演示数据。"""
    url = (settings.database_url or "").strip()
    if not url:
        from ..mock import ITEMS

        return [i.model_dump() for i in ITEMS][:limit]

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(
                text(
                    "SELECT id, title, summary, tags, category, campus, kind, organizer,"
                    " venue, source_name, published_at, starts_at"
                    " FROM items WHERE status = 'published'"
                    " ORDER BY COALESCE(published_at, '') DESC LIMIT :limit"
                ),
                {"limit": limit},
            )
            return [dict(r._mapping) for r in result.fetchall()]
    finally:
        await engine.dispose()


async def push(docs: list[dict[str, Any]]) -> str:
    """写入 Meilisearch；未配置时返回跳过原因。"""
    base = (settings.meilisearch_url or "").strip().rstrip("/")
    if not base:
        return "skipped:no-meilisearch"

    import httpx

    headers = {"Authorization": f"Bearer {settings.meilisearch_key}"} if settings.meilisearch_key else {}
    async with httpx.AsyncClient(base_url=base, headers=headers, timeout=20) as client:
        await client.post(
            f"/indexes/{INDEX}/settings",
            json={
                "searchableAttributes": [
                    "title",
                    "title_pinyin",
                    "title_initials",
                    "tags",
                    "summary",
                    "organizer",
                    "venue",
                    "source_name",
                ],
                "filterableAttributes": ["category", "campus", "kind", "need_signup"],
                "sortableAttributes": ["published_at", "starts_at"],
                "pagination": {"maxTotalHits": 1000},
                "typoTolerance": {"minWordSizeForTypos": {"oneTypo": 4, "twoTypos": 8}},
            },
        )
        for start in range(0, len(docs), BATCH):
            chunk = docs[start : start + BATCH]
            res = await client.post(f"/indexes/{INDEX}/documents", json=chunk)
            res.raise_for_status()
        await client.post(f"/indexes/{INDEX}/documents/delete-batch", json=[])
    return f"pushed:{len(docs)}"


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="重建 Meilisearch 索引")
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    items = await _rows(args.limit)
    docs = [_payload(i) for i in items]
    if args.dry_run:
        status = "dry-run"
    else:
        status = await push(docs)

    payload = {"index": INDEX, "documents": len(docs), "status": status}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"索引 {INDEX}：{len(docs)} 条 → {status}")
        if status == "skipped:no-meilisearch":
            print("未配置 MEILISEARCH_URL，跳过写入；站内检索仍由自研引擎提供。")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
