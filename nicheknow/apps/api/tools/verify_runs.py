"""采集运行记录自检：判定、ID、耗时、汇总、落库与接线。"""

from __future__ import annotations

import pathlib
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # nicheknow/
API = HERE.parent
WORKSPACE = ROOT.parent

sys.path.insert(0, str(API))
sys.path.insert(0, str(API / "tools" / "_offline"))

from app.db import run_repo  # noqa: E402
from app.db.schema import statements  # noqa: E402
from app.services import runs as svc  # noqa: E402

PASS = 0
FAIL: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASS
    if condition:
        PASS += 1
    else:
        FAIL.append(f"{label}: {detail}" if detail else label)


TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 4, 9, 0, tzinfo=TZ)

# 1) 状态判定
check("入库成功", svc.run_status(fetched=5, inserted=2, rejected=0) == "ok")
check("全是重复", svc.run_status(fetched=5, inserted=0, rejected=0) == "empty")
check("没抓到", svc.run_status(fetched=0, inserted=0, rejected=0) == "failed")
check("全部被拒", svc.run_status(fetched=3, inserted=0, rejected=3) == "failed")
check("部分被拒仍算空", svc.run_status(fetched=3, inserted=0, rejected=1) == "empty")
check("状态表齐全", set(svc.STATUSES) == {"ok", "empty", "failed"})

# 2) ID 与耗时
rid = svc.run_id("seu_jwc", "2026-12-04T09:00:00+08:00")
check("ID 前缀", rid.startswith("run-"), rid)
check("ID 长度 16", len(rid) == 16, str(len(rid)))
check("ID 可重放", rid == svc.run_id("seu_jwc", "2026-12-04T09:00:00+08:00"))
check("ID 区分来源", rid != svc.run_id("seu_lib", "2026-12-04T09:00:00+08:00"))
check("耗时秒级", svc.duration_ms("2026-12-04T09:00:00+08:00", "2026-12-04T09:00:03+08:00") == 3000)
check("耗时脏值归零", svc.duration_ms("oops", "2026-12-04T09:00:03+08:00") == 0)

# 3) 时间格式
check("now_iso 带时区", svc.now_iso(NOW).endswith("+08:00"), svc.now_iso(NOW))
check("now_iso 秒级", svc.now_iso(NOW) == "2026-12-04T09:00:00+08:00", svc.now_iso(NOW))

# 4) 汇总
rows = [
    {"started_at": "2026-12-04T08:00:00+08:00", "status": "ok", "duration_ms": 1200},
    {"started_at": "2026-12-03T20:00:00+08:00", "status": "failed", "duration_ms": 800},
    {"started_at": "2026-11-30T08:00:00+08:00", "status": "ok", "duration_ms": 400},
]
summary = svc.summarize(rows, now=NOW)
check("总数", summary["total"] == 3, str(summary["total"]))
check("24 小时两条", summary["last_24h"] == 2, str(summary["last_24h"]))
check("24 小时失败一条", summary["failed_24h"] == 1, str(summary["failed_24h"]))
check("平均耗时", summary["avg_ms"] == 1000, str(summary["avg_ms"]))
check("最近状态", summary["last_status"] == "ok")
check("空列表不崩", svc.summarize([], now=NOW)["last_run_at"] == "")

# 5) 建表与落库（真 sqlite）
conn = sqlite3.connect(":memory:")
conn.row_factory = sqlite3.Row
for stmt in statements():
    conn.execute(stmt)
tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
check("有 crawl_runs 表", "crawl_runs" in tables, str(sorted(tables)))

row = run_repo.build_row(
    source_id="seu_jwc",
    trigger="cli",
    started_at="2026-12-04T09:00:00+08:00",
    finished_at="2026-12-04T09:00:02+08:00",
    fetched=3,
    inserted=1,
    duplicates=2,
    rejected=0,
)
check("构造行状态", row["status"] == "ok", str(row["status"]))
check("构造行耗时", row["duration_ms"] == 2000, str(row["duration_ms"]))
run_repo.record(conn, row)
run_repo.record(conn, row)  # 幂等
count = conn.execute("SELECT COUNT(*) FROM crawl_runs").fetchone()[0]
check("重复记录不翻倍", count == 1, str(count))
listed = run_repo.list_runs(conn)
check("列表可读", listed[0]["source_id"] == "seu_jwc")
check("列表带状态", listed[0]["status"] == "ok")

# 6) 失败行保留错误
bad = run_repo.build_row(
    source_id="seu_arch",
    trigger="timer",
    started_at="2026-12-04T10:00:00+08:00",
    finished_at="2026-12-04T10:00:01+08:00",
    fetched=0,
    inserted=0,
    duplicates=0,
    rejected=1,
    error="抓取超时",
)
check("失败状态", bad["status"] == "failed")
check("错误留存", bad["error"] == "抓取超时")

# 7) 内存回落
run_repo.reset_memory()
run_repo.record(None, row)
check("内存记录", len(run_repo.list_runs(None)) == 1)
run_repo.reset_memory()
run_repo.seed_demo()
check("演示三条", len(run_repo.list_runs(None)) == 3, str(len(run_repo.list_runs(None))))
check("演示含失败", any(r["status"] == "failed" for r in run_repo.list_runs(None)))

# 8) 接线
run_src = (API / "app/ingest/run.py").read_text(encoding="utf-8")
check("run.py 记录运行", "run_repo.record(" in run_src)
check("run.py 标记开始", "started_at = run_svc.now_iso()" in run_src)
admin_src = (API / "app/routers/admin.py").read_text(encoding="utf-8")
check("后台有 /runs", '"/runs"' in admin_src or '"/runs"' in admin_src.replace("'", '"'))
schema_src = (API / "app/db/schema.sql").read_text(encoding="utf-8")
check("schema 有 crawl_runs", "crawl_runs" in schema_src)
migration = API / "migrations/versions/0009_runs.py"
check("迁移 0009 存在", migration.exists())
check("迁移 down 到 0008", 'down_revision = "0008_source_health"' in migration.read_text(encoding="utf-8"))

# 9) 后台页面
page = ROOT / "apps/web/app/admin/page.tsx"
check("后台页面存在", page.exists())
page_src = page.read_text(encoding="utf-8") if page.exists() else ""
check("后台显示运行记录", "fetchRuns" in page_src or "run-row" in page_src, "未接入")

print()
if FAIL:
    print("失败：")
    for item in FAIL:
        print("  -", item)
print(f"通过 {PASS} 项，失败 {len(FAIL)} 项")
sys.exit(1 if FAIL else 0)
