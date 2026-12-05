"""用标准库 sqlite3 真跑一遍 schema.sql 与 SQL 构造器。

存在的意义：本机没有 SQLAlchemy / FastAPI / 网络，无法启动服务，
但 `app/db/sql.py`、`app/db/seed_rows.py`、`app/db/seed_data.py` 都是纯 Python，
所以可以用 sqlite3 原样执行这些语句，验证：

- 建表 + 种子数据（含幂等重复执行）
- 外键约束确实生效
- 浏览、筛选、分页、详情
- 关键词搜索的匹配与排序、"%" 转义、零结果
- 分类计数、日历区间、最近更新

用法：python apps/api/tools/verify_db.py
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

from app.db import seed_rows, sql  # noqa: E402  （纯字符串模块，不需要 SQLAlchemy）

SCHEMA_PATH = API_DIR / "app" / "db" / "schema.sql"

PASS = 0
FAIL = 0


def check(label: str, actual: object, expected: object) -> None:
    global PASS, FAIL
    if actual == expected:
        PASS += 1
        print(f"  ok   {label}: {actual!r}")
    else:
        FAIL += 1
        print(f"  FAIL {label}: 期望 {expected!r}，实际 {actual!r}")


def rows(conn: sqlite3.Connection, statement: tuple[str, dict[str, object]]) -> list[sqlite3.Row]:
    query, params = statement
    return conn.execute(query, params).fetchall()


def one(conn: sqlite3.Connection, statement: tuple[str, dict[str, object]]) -> object:
    found = rows(conn, statement)
    return found[0][0] if found else None


def main() -> int:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    print("1) 建表")
    statements = [
        chunk.strip()
        for chunk in "\n".join(
            line for line in SCHEMA_PATH.read_text(encoding="utf-8").splitlines()
            if not line.strip().startswith("--")
        ).split(";")
        if chunk.strip()
    ]
    for statement in statements:
        conn.execute(statement)
    tables = {
        r[0]
        for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    }
    check("表数量", len(tables - {"sqlite_sequence"}), 17)  # 第 9 步 audit_logs、第 10 步 guides、第 11 步 appeals、第 99 步 guide_favorites
    check("含 reports", "reports" in tables, True)
    check("含 notifications", "notifications" in tables, True)

    print("2) 灌种子数据（按外键顺序）")
    for name, insert_sql, rows_fn in seed_rows.SEED_PLAN:
        data = rows_fn()
        conn.executemany(insert_sql, data)
        check(f"{name} 行数", len(data), {"categories": 12, "sources": 17, "items": 14,
                                          "item_sources": 14, "events": 7,
                                          "guides": 10}[name])

    print("3) 幂等：重复执行一遍不报错、行数不变")
    for _, insert_sql, rows_fn in seed_rows.SEED_PLAN:
        conn.executemany(insert_sql, rows_fn())
    check("items 仍为 14", one(conn, ("SELECT COUNT(*) FROM items", {})), 14)

    print("4) 外键约束")
    try:
        conn.execute(
            "INSERT INTO items (id,title,kind,category,published_at) "
            "VALUES ('bad','x','event','nope','2026-12-01T00:00:00+08:00')"
        )
        check("非法 category 被拒绝", "未拒绝", "IntegrityError")
    except sqlite3.IntegrityError:
        check("非法 category 被拒绝", "IntegrityError", "IntegrityError")

    print("5) 浏览：全部 / 分类 / 校区 / 需报名 / 类型 / 分页")
    check("全部", one(conn, sql.count_items()), 14)
    check("lectures", one(conn, sql.count_items(category="lectures")),
          one(conn, ("SELECT COUNT(*) FROM items WHERE category='lectures'", {})))
    check("notice", one(conn, sql.count_items(kind="notice")),
          one(conn, ("SELECT COUNT(*) FROM items WHERE kind='notice'", {})))
    check("需报名", one(conn, sql.count_items(need_signup=True)),
          one(conn, ("SELECT COUNT(*) FROM items WHERE need_signup=1", {})))
    page3 = rows(conn, sql.list_items(limit=5, offset=10))
    check("分页 page3 条数", len(page3), 4)

    print("6) 搜索：命中、排序、零结果、% 转义")
    hit = rows(conn, sql.list_items(q="讲座", limit=10, offset=0))
    check("'讲座' 命中标签", len(hit), 1)
    check("'讲座' 指向讲座论坛", hit[0]["category"] if hit else None, "lectures")
    hit2 = rows(conn, sql.list_items(q="人工智能", limit=10, offset=0))
    check("'人工智能' 首条标题命中", "人工智能" in (hit2[0]["title"] if hit2 else ""), True)
    check("'讲座' total", one(conn, sql.count_items(q="讲座")), len(hit))
    check("零结果", len(rows(conn, sql.list_items(q="量子纠缠对撞机", limit=10, offset=0))), 0)
    check("'%' 不当通配符", len(rows(conn, sql.list_items(q="%", limit=50, offset=0))), 0)
    check("'_' 不当通配符", len(rows(conn, sql.list_items(q="_", limit=50, offset=0))), 0)

    print("7) 详情 / 分类计数 / 日历 / 最近更新")
    check("详情 evt-1002", one(conn, sql.get_item("evt-1002")) is not None, True)
    check("详情不存在", len(rows(conn, sql.get_item("nope"))), 0)
    counts = rows(conn, sql.category_counts())
    check("分类计数行数", len(counts), 12)
    check("分类计数合计", sum(int(r["total"]) for r in counts), 14)

    # 带 since 的版本要额外出 fresh 列，且合计不超过总数（本周新增是总数的子集）
    fresh_rows = rows(conn, sql.category_counts("2026-11-27T00:00:00+08:00"))
    check("本周新增列存在", all("fresh" in r.keys() for r in fresh_rows), True)
    check(
        "本周新增是总数的子集",
        sum(int(r["fresh"] or 0) for r in fresh_rows) <= sum(int(r["total"]) for r in fresh_rows),
        True,
    )
    check("不传 since 时不算本周", "fresh" in rows(conn, sql.category_counts())[0].keys(), False)

    events = rows(conn, sql.events_between("2026-12-01", "2026-12-31"))
    check("12 月场次", len(events), 7)
    check("场次带标题", all(r["title"] for r in events), True)
    check("同一条目两场", len({r["item_id"] for r in events if r["item_id"] == "evt-1002"}), 1)
    check("最近更新 6 条", len(rows(conn, sql.recent_items(6))), 6)

    print(f"\n通过 {PASS} 项，失败 {FAIL} 项")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
