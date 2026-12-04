"""演示条目：由 `app.db.seed_data` 的静态字典构造，与 seed.sql 同源。

无数据库（未配置 DATABASE_URL）或数据库异常时，仓库层回落到这里，
保证前端、测试、演示在任何环境下都有 12 类数据可看。
"""

from __future__ import annotations

from .db.seed_data import ITEM_SOURCE, ITEMS_RAW
from .schemas import Item

ITEMS: list[Item] = [
    Item(**{**row, "source_id": ITEM_SOURCE.get(row["id"], "")}) for row in ITEMS_RAW
]
BY_ID: dict[str, Item] = {item.id: item for item in ITEMS}

assert len(ITEMS) == len(ITEMS_RAW), "演示数据存在重复 id"
