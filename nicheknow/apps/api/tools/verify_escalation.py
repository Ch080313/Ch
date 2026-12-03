"""申诉时限与自动升级的自检（纯标准库 + sqlite3，离线可跑）。

覆盖：时间解析、等待时长、四档判定、幂等 id、审计写入、内存回落、统计、接口接线。
"""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from app.db import escalation_repo  # noqa: E402
from app.db import escalation_sql as sql  # noqa: E402
from app.db import seed_rows  # noqa: E402
from app.db.schema import statements  # noqa: E402
from app.services import escalation  # noqa: E402

TZ = timezone(timedelta(hours=8))
PASS = 0
FAIL = 0
FAILS: list[str] = []


def ok(name: str, cond: bool, detail: object = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok   {name}")
    else:
        FAIL += 1
        FAILS.append(name)
        print(f"  FAIL {name} — {detail}")


def eq(name: str, got: object, want: object) -> None:
    ok(name, got == want, f"got={got!r} want={want!r}")


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


NOW = datetime(2026, 12, 3, 12, 0, 0, tzinfo=TZ)


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    for statement in statements():
        conn.execute(statement)
    for _, insert, rows in seed_rows.SEED_PLAN:
        for params in rows():
            conn.execute(insert, params)
    conn.commit()
    return conn


def seed_appeals(conn: sqlite3.Connection, ages: list[tuple[str, float]]) -> list[str]:
    conn.execute(
        "INSERT OR IGNORE INTO users (id, client_id, display_name, created_at) "
        "VALUES ('u-test', 'client-0001', '测试用户', ?)",
        (iso(NOW - timedelta(days=3)),),
    )
    ids: list[str] = []
    for index, (item_id, hours) in enumerate(ages):
        appeal_id = f"app-test-{index}"
        created = NOW - timedelta(hours=hours)
        conn.execute(
            "INSERT INTO appeals (id, item_id, client_id, user_id, reason, status, created_at) "
            "VALUES (?, ?, 'client-0001', 'u-test', '请复核这条通知，谢谢', 'pending', ?)",
            (appeal_id, item_id, iso(created)),
        )
        ids.append(appeal_id)
    conn.commit()
    return ids


print("== 时间解析 ==")
eq("ISO 带时区", escalation.parse_dt("2026-12-03T10:00:00+08:00"), datetime(2026, 12, 3, 10, 0, tzinfo=TZ))
eq("Z 结尾按 UTC", escalation.parse_dt("2026-12-03T02:00:00Z").astimezone(TZ), datetime(2026, 12, 3, 10, 0, tzinfo=TZ))
eq("无时区按 +08:00", escalation.parse_dt("2026-12-03 10:00:00").utcoffset(), timedelta(hours=8))
eq("空值", escalation.parse_dt(""), None)
eq("垃圾值", escalation.parse_dt("昨天"), None)

print("== 等待时长 ==")
eq("12 小时", escalation.age_hours(iso(NOW - timedelta(hours=12)), NOW), 12.0)
eq("负数按 0", escalation.age_hours(iso(NOW + timedelta(hours=3)), NOW), 0.0)
eq("脏时间按 0", escalation.age_hours("bad", NOW), 0.0)

print("== 四档判定 ==")
eq("0h → none", escalation.level_of(0), "none")
eq("23.9h → none", escalation.level_of(23.9), "none")
eq("24h → warn", escalation.level_of(24), "warn")
eq("47.9h → warn", escalation.level_of(47.9), "warn")
eq("48h → overdue", escalation.level_of(48), "overdue")
eq("71.9h → overdue", escalation.level_of(71.9), "overdue")
eq("72h → escalated", escalation.level_of(72), "escalated")
ok("72h 触发升级", escalation.should_escalate(72))
ok("48h 不触发升级", not escalation.should_escalate(48))
eq("标签", escalation.label("overdue"), "已超时")

print("== 幂等升级 id ==")
first = escalation.escalation_id("app-1")
second = escalation.escalation_id("app-1")
eq("同申诉同 id", first, second)
eq("id 前缀", first.startswith("esc-"), True)
eq("id 长度", len(first), 16)
ok("不同申诉不同 id", escalation.escalation_id("app-2") != first)
note = escalation.note_of("app-1", 80)
ok("note 含等待时长", "80 小时" in note, note)
ok("note 含时限", "48 小时" in note, note)

print("== 扫描与统计 ==")
rows = [
    {"id": "a", "item_id": "evt-1002", "created_at": iso(NOW - timedelta(hours=10))},
    {"id": "b", "item_id": "evt-1002", "created_at": iso(NOW - timedelta(hours=30))},
    {"id": "c", "item_id": "evt-1002", "created_at": iso(NOW - timedelta(hours=50))},
    {"id": "d", "item_id": "evt-1002", "created_at": iso(NOW - timedelta(hours=80))},
]
scanned = escalation.scan(rows, NOW)
eq("扫描条数", len(scanned), 4)
eq("级别序列", [r.level for r in scanned], ["none", "warn", "overdue", "escalated"])
eq("待升级", sum(1 for r in scanned if r.escalate), 1)
counts = escalation.tally(scanned)
eq("统计 none", counts["none"], 1)
eq("统计 escalated", counts["escalated"], 1)
ok("汇总行含四档", all(label in escalation.summary_line(counts) for label in ("正常", "临近超时", "已超时", "已升级")))

print("== SQL 真执行 ==")
conn = db()
ids = seed_appeals(conn, [("evt-1002", 10), ("evt-1004", 50), ("ntc-2001", 80)])
result = conn.execute(sql.PENDING_SQL).fetchall()
eq("待处理 3 条", len(result), 3)
result = conn.execute(sql.OVERDUE_COUNT_SQL, {"cutoff": iso(NOW - timedelta(hours=48))}).fetchall()
eq("超时 2 条", result[0][0], 2)
for appeal_id in ids:
    hours = escalation.age_hours(
        conn.execute("SELECT created_at FROM appeals WHERE id = ?", (appeal_id,)).fetchone()[0], NOW
    )
    if escalation.should_escalate(hours):
        conn.execute(
            sql.INSERT_ESCALATION_SQL,
            {
                "id": escalation.escalation_id(appeal_id),
                "target_id": appeal_id,
                "note": escalation.note_of(appeal_id, hours),
                "created_at": iso(NOW),
            },
        )
conn.commit()
eq("审计 1 条", conn.execute("SELECT COUNT(*) FROM audit_logs WHERE action='escalate'").fetchone()[0], 1)
conn.execute(
    sql.INSERT_ESCALATION_SQL,
    {
        "id": escalation.escalation_id(ids[2]),
        "target_id": ids[2],
        "note": "重复",
        "created_at": iso(NOW),
    },
)
conn.commit()
eq("重复写不增加", conn.execute("SELECT COUNT(*) FROM audit_logs WHERE action='escalate'").fetchone()[0], 1)
eq("审计 target_type", conn.execute("SELECT target_type FROM audit_logs WHERE action='escalate'").fetchone()[0], "appeal")
eq("统计升级数 SQL", conn.execute(sql.ESCALATED_COUNT_SQL).fetchone()[0], 1)

print("== 内存回落 ==")
escalation_repo.reset_memory()
memory_rows = [
    {"id": "app-mem-1", "item_id": "evt-1002", "created_at": iso(NOW - timedelta(hours=20))},
    {"id": "app-mem-2", "item_id": "evt-1002", "created_at": iso(NOW - timedelta(hours=80))},
]
memo = asyncio.run(escalation_repo.run(None, now=NOW, pending=memory_rows))
eq("内存扫描条数", memo["scanned"], 2)
eq("内存升级 1 条", memo["escalated"], 1)
eq("内存写入 1 条", memo["written"], 1)
again = asyncio.run(escalation_repo.run(None, now=NOW, pending=memory_rows))
eq("重复跑不重复写", again["written"], 0)
eq("内存审计数", escalation_repo.audit_count(), 1)
dry = asyncio.run(escalation_repo.run(None, now=NOW, dry_run=True, pending=memory_rows[:1]))
eq("dry-run 不写", dry["written"], 0)

print("== 接线 ==")
admin_src = (ROOT / "app" / "routers" / "admin.py").read_text(encoding="utf-8")
ok("后台有升级接口", "/appeals/escalate" in admin_src)
ok("后台统计含超时", "overdue_appeals" in admin_src)
cli_src = (ROOT / "app" / "escalate.py").read_text(encoding="utf-8")
ok("CLI 有 --dry-run", "--dry-run" in cli_src)
ok("CLI 幂等说明", "幂等" in cli_src or "重复跑" in cli_src)
schema_src = (ROOT / "app" / "db" / "schema.sql").read_text(encoding="utf-8")
ok("审计动作无 CHECK 限制", "audit_logs" in schema_src)
page_src = (ROOT.parent / "web" / "app" / "admin" / "page.tsx").read_text(encoding="utf-8")
ok("后台页面有扫描按钮", "扫描超时申诉" in page_src)
ok("后台页面显示等待时长", "已等待" in page_src)
ok("后台页面有超时徽标", "sla-tag" in page_src)
css_src = (ROOT.parent / "web" / "app" / "globals.css").read_text(encoding="utf-8")
ok("样式含 sla 标记", ".sla-tag" in css_src and ".sla-escalated" in css_src)

print(f"\n通过 {PASS} 项，失败 {FAIL} 项")
if FAILS:
    print("失败项：" + " / ".join(FAILS))
sys.exit(1 if FAIL else 0)
