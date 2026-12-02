"""读取 schema.sql 并拆成单条语句（纯标准库，供 seed / alembic / 采集 CLI 共用）。"""

from __future__ import annotations

from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def statements() -> list[str]:
    raw = SCHEMA_PATH.read_text(encoding="utf-8")
    body = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("--"))
    return [chunk.strip() for chunk in body.split(";") if chunk.strip()]
