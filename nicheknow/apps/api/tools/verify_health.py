"""第 12 步自检：来源健康度（分级阈值 / 状态判定 / 打分 / SQL / 采集回写）。

跑法（工作目录 apps/api）：
    python tools/verify_health.py

只依赖标准库：判定逻辑是纯函数（`app/services/health.py`），
SQL 用标准库 sqlite3 原样执行（与生产 PG 的用法一致）。
"""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # nicheknow/
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.db import health_repo  # noqa: E402
from app.db import health_sql as sql  # noqa: E402
from app.db.schema import statements  # noqa: E402
from app.db.seed_data import SOURCES_RAW  # noqa: E402
from app.db.seed_rows import SEED_PLAN  # noqa: E402
from app.services import health  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def check(name: str, cond: object, detail: str = "") -> None:
    global PASSED
    if cond:
        PASSED += 1
        print(f"  ok   {name}")
    else:
        FAILED.append(f"{name}{' — ' + detail if detail else ''}")
        print(f"  FAIL {name}{' — ' + detail if detail else ''}")


NOW = datetime(2026, 12, 3, 20, 0, tzinfo=health.TZ)


def iso_days_ago(days: float) -> str:
    return health.iso(NOW - timedelta(days=days))


def source(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "seu_jwc",
        "name": "东南大学教务处",
        "tier": "A",
        "platform": "website",
        "url": "https://jwc.seu.edu.cn",
        "is_active": 1,
        "last_ok_at": iso_days_ago(1),
        "last_tried_at": iso_days_ago(0.1),
        "last_error": "",
        "consecutive_failures": 0,
        "item_count": 3,
    }
    base.update(over)
    return base


def open_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    for statement in statements():
        conn.execute(statement)
    for name, insert_sql, rows_fn in SEED_PLAN:
        if name in ("categories", "sources"):
            conn.executemany(insert_sql, rows_fn())
    conn.commit()
    return conn


def main() -> int:
    print("== 1. 时间解析与分龄 ==")
    check("解析带时区的 ISO", health.parse_dt("2026-12-03T19:00:00+08:00") is not None)
    check("解析 Z 结尾", health.parse_dt("2026-12-03T11:00:00Z") is not None)
    check("空值返回 None", health.parse_dt("") is None)
    check("脏数据返回 None", health.parse_dt("昨天") is None)
    check("2 天前约为 2.0", abs((health.age_days(iso_days_ago(2), now=NOW) or 0) - 2.0) < 0.01)
    check("从未成功返回 None", health.age_days(None, now=NOW) is None)

    print("== 2. 分级阈值 ==")
    check("A 级 3 天", health.stale_after("A") == 3)
    check("B 级 7 天", health.stale_after("B") == 7)
    check("C 级 14 天", health.stale_after("C") == 14)
    check("未知等级按 C 级", health.stale_after("Z") == 14)
    check("失败 2 次不算 failing", health.is_failing(2) is False)
    check("失败 3 次算 failing", health.is_failing(3) is True)
    check("失败 4 次不自动暂停", health.should_auto_pause(4) is False)
    check("失败 5 次自动暂停", health.should_auto_pause(5) is True)

    print("== 3. 单源判定 ==")
    healthy = health.assess(source(), now=NOW)
    check("新鲜来源 healthy", healthy["status"] == "healthy", str(healthy["status"]))
    check("healthy 分数 100", healthy["score"] == 100, str(healthy["score"]))
    check("healthy 带建议", healthy["advice"] == health.ADVICE["healthy"])

    stale = health.assess(source(last_ok_at=iso_days_ago(4)), now=NOW)
    check("A 级 4 天未更新 stale", stale["status"] == "stale", str(stale["status"]))
    check("stale 分数低于 healthy", stale["score"] < healthy["score"])

    failing = health.assess(source(consecutive_failures=3), now=NOW)
    check("连续失败 3 次 failing", failing["status"] == "failing", str(failing["status"]))
    check("failing 记录失败次数", failing["failures"] == 3)

    paused = health.assess(source(is_active=0, consecutive_failures=9), now=NOW)
    check("停用来源 paused", paused["status"] == "paused", str(paused["status"]))
    check("paused 分数为 0", paused["score"] == 0, str(paused["score"]))

    unknown = health.assess(source(last_ok_at=None), now=NOW)
    check("从未成功 unknown", unknown["status"] == "unknown", str(unknown["status"]))
    check("unknown 有建议", unknown["advice"] == health.ADVICE["unknown"])
    check("unknown 的 age_days 为 None", unknown["age_days"] is None)
    check("错误信息截断到 200 字", len(health.assess(source(last_error="x" * 500), now=NOW)["last_error"]) == 200)

    print("== 4. 看板汇总 ==")
    rows = [
        source(id="a"),
        source(id="b", last_ok_at=iso_days_ago(10)),
        source(id="c", consecutive_failures=3),
        source(id="d", is_active=0),
        source(id="e", last_ok_at=None),
    ]
    summary = health.summarize(rows, now=NOW)
    check("总数 5", summary["total"] == 5)
    check("正常 1 个", summary["counts"]["healthy"] == 1, str(summary["counts"]))
    check("正常率 0.2", abs(summary["healthy_ratio"] - 0.2) < 1e-9)
    check("需要关注 4 个", len(summary["attention"]) == 4, str(summary["attention"]))
    check("空列表正常率 0", health.summarize([], now=NOW)["healthy_ratio"] == 0.0)
    check("摘要行含「正常」", "正常" in health.counts_line(summary["counts"]))

    print("== 5. 采集结果回写 ==")
    success = health.after_success(source(consecutive_failures=4, last_error="旧错误"), now=NOW, items=2)
    check("成功清零失败计数", success["consecutive_failures"] == 0)
    check("成功清空错误", success["last_error"] == "")
    check("成功记录条数", success["last_item_count"] == 2)
    check("成功更新时间", success["last_ok_at"] == health.iso(NOW))

    fail1 = health.after_failure(source(), "HTTP 502", now=NOW)
    check("失败计数 +1", fail1["consecutive_failures"] == 1)
    check("失败保留错误", fail1["last_error"] == "HTTP 502")
    check("失败未触发暂停", fail1["paused"] is False)

    fail5 = health.after_failure(source(consecutive_failures=4), "证书过期", now=NOW)
    check("第 5 次失败触发暂停", fail5["paused"] is True)
    check("失败次数累计到 5", fail5["consecutive_failures"] == 5)

    print("== 6. SQL（sqlite 真执行） ==")
    conn = open_db()
    table_info = {row["name"] for row in conn.execute("PRAGMA table_info(sources)").fetchall()}
    for column in ("last_ok_at", "last_tried_at", "last_error", "consecutive_failures", "last_item_count"):
        check(f"sources 有 {column} 列", column in table_info)

    listed = [dict(row) for row in conn.execute(sql.LIST_SQL).fetchall()]
    check("列出 13 个来源", len(listed) == len(SOURCES_RAW), str(len(listed)))
    check("列表带 item_count", all("item_count" in row for row in listed))

    first = listed[0]["id"]
    conn.execute(
        sql.TOUCH_SUCCESS_SQL,
        {"id": first, "last_ok_at": health.iso(NOW), "last_tried_at": health.iso(NOW), "last_item_count": 4},
    )
    row = dict(conn.execute(sql.BY_ID_SQL, {"id": first}).fetchone())
    check("成功回写：失败归零", row["consecutive_failures"] == 0)
    check("成功回写：条数 4", row["last_item_count"] == 4)
    check("成功回写：错误清空", row["last_error"] == "")

    for _ in range(3):
        conn.execute(
            sql.TOUCH_FAILURE_SQL,
            {
                "id": first,
                "last_tried_at": health.iso(NOW),
                "last_error": "HTTP 500",
                "consecutive_failures": int(row["consecutive_failures"]) + 1,
                "paused": 0,
            },
        )
        row = dict(conn.execute(sql.BY_ID_SQL, {"id": first}).fetchone())
    check("连续 3 次失败被记录", row["consecutive_failures"] == 3)
    check("未到阈值仍启用", row["is_active"] == 1)

    conn.execute(
        sql.TOUCH_FAILURE_SQL,
        {
            "id": first,
            "last_tried_at": health.iso(NOW),
            "last_error": "证书过期",
            "consecutive_failures": 5,
            "paused": 1,
        },
    )
    row = dict(conn.execute(sql.BY_ID_SQL, {"id": first}).fetchone())
    check("达到阈值自动暂停", row["is_active"] == 0)
    check("暂停后仍保留错误", row["last_error"] == "证书过期")

    conn.execute(sql.SET_ACTIVE_SQL, {"id": first, "is_active": 1})
    row = dict(conn.execute(sql.BY_ID_SQL, {"id": first}).fetchone())
    check("手动恢复后启用", row["is_active"] == 1)
    check("恢复后失败计数清零", row["consecutive_failures"] == 0)

    conn.execute(
        "INSERT INTO items (id, title, kind, category, published_at) VALUES (?, ?, ?, ?, ?)",
        ("it-demo", "测试条目", "notice", "campus", "2026-12-01T00:00:00+08:00"),
    )
    conn.execute(
        "INSERT INTO item_sources (item_id, source_id, raw_url) VALUES (?, ?, ?)",
        ("it-demo", first, "https://example.com/a"),
    )
    row = dict(conn.execute(sql.BY_ID_SQL, {"id": first}).fetchone())
    check("item_count 统计关联条目", row["item_count"] == 1)

    print("== 7. 仓库层（内存回落） ==")
    health_repo.reset_memory(NOW)
    cards = asyncio.run(health_repo.list_sources(None, now=NOW))
    statuses = {card["status"] for card in cards}
    check("演示数据覆盖 5 种状态", statuses == set(health.HEALTH_STATUSES), str(sorted(statuses)))
    check("问题来源排在前面", cards[0]["status"] in {"failing", "paused", "stale"}, cards[0]["status"])
    stats = asyncio.run(health_repo.stats(None, now=NOW))
    check("汇总总数与来源数一致", stats["total"] == len(SOURCES_RAW), str(stats["total"]))
    target = next(card for card in cards if card["status"] == "healthy")
    ok = asyncio.run(health_repo.set_active(None, target["id"], False))
    check("暂停返回成功", ok is True)
    paused_card = next(card for card in asyncio.run(health_repo.list_sources(None, now=NOW)) if card["id"] == target["id"])
    check("暂停后状态为 paused", paused_card["status"] == "paused")
    check("未知来源返回 False", asyncio.run(health_repo.set_active(None, "nope", False)) is False)

    print("== 8. 采集 CLI 回写 ==")
    from app.ingest import fixtures
    from app.ingest.pipeline import process
    from app.ingest.run import report_source_health, sources_map

    raws = fixtures.load_docs()
    rows_new, _events, report = process(raws, sources_map(), [])
    conn2 = open_db()
    counts = report_source_health(conn2, raws, rows_new, report.rejected)
    check("回写后无连续失败", counts.get("failing", 0) == 0, str(counts))
    touched = [
        dict(row)
        for row in conn2.execute(sql.LIST_SQL).fetchall()
        if row["last_ok_at"] is not None
    ]
    check("成功来源写入了 last_ok_at", len(touched) == 2, str(len(touched)))
    check("成功来源条数被记录", all(int(row["last_item_count"]) >= 1 for row in touched))

    print("== 9. 接口与页面接线 ==")
    admin_py = (ROOT / "apps/api/app/routers/admin.py").read_text(encoding="utf-8")
    check("后台路由有 /sources", '"/sources"' in admin_py)
    check("后台路由有暂停/恢复", '"/sources/{source_id}/active"' in admin_py)
    check("后台路由返回 SourceHealthList", "SourceHealthList" in admin_py)
    check("未知筛选状态返回 422", "未知状态" in admin_py)
    admin_ts = (ROOT / "apps/web/lib/admin.ts").read_text(encoding="utf-8")
    check("前端有 fetchSources", "export function fetchSources" in admin_ts)
    check("前端有 setSourceActive", "export function setSourceActive" in admin_ts)
    page_tsx = (ROOT / "apps/web/app/admin/page.tsx").read_text(encoding="utf-8")
    check("后台页展示来源健康度", "来源健康度" in page_tsx)
    check("后台页有暂停按钮", "handleSourceToggle" in page_tsx)
    schema_sql = (ROOT / "apps/api/app/db/schema.sql").read_text(encoding="utf-8")
    check("schema 有健康度字段", "consecutive_failures" in schema_sql)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("README 有第 12 步章节", "第 12 步" in readme, "缺少「## 16. 来源健康度（第 12 步）」")

    total = PASSED + len(FAILED)
    print()
    print(f"来源健康度自检：{PASSED}/{total} 通过")
    for item in FAILED:
        print(f"  FAIL {item}")
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
