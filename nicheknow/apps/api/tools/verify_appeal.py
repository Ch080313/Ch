"""第 11 步自检：申诉（理由校验 / 恢复规则 / 状态机 / SQL）。

跑法（工作目录 apps/api）：
    python tools/verify_appeal.py

只依赖标准库：规则是纯函数（`app/services/appeal.py`），
SQL 用标准库 sqlite3 原样执行（与生产 PG 的用法一致）。
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # nicheknow/
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.db import appeal_sql as sql  # noqa: E402
from app.services import appeal as domain  # noqa: E402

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


def expect(exc: type[BaseException], fn, *args, **kwargs) -> bool:
    try:
        fn(*args, **kwargs)
    except exc:
        return True
    except Exception:  # noqa: BLE001 - 其它异常也算不符合预期
        return False
    return False


def appeal(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "app-1",
        "item_id": "evt-1",
        "user_id": "u-1",
        "status": "pending",
    }
    base.update(over)
    return base


def main() -> int:
    print("\n[理由校验]")
    check("太短被拒", domain.validate_reason("复核") != [])
    check("空串被拒", domain.validate_reason("   ") != [])
    check("10 字通过", domain.validate_reason("请复核这条通知，谢谢") == [])
    check("超长被拒", domain.validate_reason("字" * (domain.MAX_REASON + 1)) != [])
    check("首尾空白不计入长度", domain.validate_reason("  请复核这条通知，谢谢  ") == [])

    print("\n[可申诉状态]")
    check("hidden 可申诉", domain.can_appeal("hidden"))
    check("removed 可申诉", domain.can_appeal("removed"))
    check("published 不可申诉", not domain.can_appeal("published"))
    check("draft 不可申诉", not domain.can_appeal("draft"))

    print("\n[恢复目标]")
    check("hidden → published", domain.restore_target("hidden", "published") == "published")
    check("hidden + 无历史 → published", domain.restore_target("hidden", None) == "published")
    check("removed → hidden（之前是隐藏）", domain.restore_target("removed", "hidden") == "hidden")
    check("removed → published", domain.restore_target("removed", "published") == "published")
    check("removed + 无历史 → hidden（保守）", domain.restore_target("removed", None) == "hidden")
    check("removed + draft 不合法", domain.restore_target("removed", "draft") is None)
    check("published 不可恢复", domain.restore_target("published", "published") is None)

    print("\n[申诉 id]")
    a = domain.appeal_id("u-1", "evt-1", "2026-12-03T10:00:00+08:00")
    b = domain.appeal_id("u-1", "evt-1", "2026-12-03T10:00:00+08:00")
    check("同输入同 id（可重放）", a == b)
    check("id 以 app- 开头", a.startswith("app-"))
    check("id 长度 = 16", len(a) == 16, a)
    check("换条目换 id", a != domain.appeal_id("u-1", "evt-2", "2026-12-03T10:00:00+08:00"))
    check("换用户换 id", a != domain.appeal_id("u-2", "evt-1", "2026-12-03T10:00:00+08:00"))

    print("\n[状态机：受理]")
    plan = domain.plan_decision(
        appeal(), action="accept", note="确认无误", created_at="2026-12-03T10:00:00+08:00",
        item_status="hidden", previous_status="published",
    )
    check("申诉 pending → accepted", plan.appeal_to == "accepted")
    check("条目 hidden → published", (plan.item_from, plan.item_to) == ("hidden", "published"))
    check("写两条审计", len(plan.audits) == 2, str(len(plan.audits)))
    check("审计覆盖 appeal/item", {x["target_type"] for x in plan.audits} == {"appeal", "item"})
    check("审计带备注", all(x["note"] == "确认无误" for x in plan.audits))
    check("审计 id 以 aud- 开头", all(str(x["id"]).startswith("aud-") for x in plan.audits))

    print("\n[状态机：驳回 / 拒绝路径]")
    rejected = domain.plan_decision(
        appeal(), action="reject", note="维持原判", created_at="2026-12-03T10:00:00+08:00",
        item_status="hidden", previous_status="published",
    )
    check("申诉 → rejected", rejected.appeal_to == "rejected")
    check("驳回不动条目", rejected.item_to is None and len(rejected.audits) == 1)
    check("已处理不可重复处理", expect(domain.AppealClosed, domain.plan_decision, appeal(status="accepted"), action="reject", created_at="x", item_status="hidden"))
    check("未知动作", expect(domain.RestoreError, domain.plan_decision, appeal(), action="delete", created_at="x", item_status="hidden"))
    check("published 条目受理被拒", expect(domain.RestoreError, domain.plan_decision, appeal(), action="accept", created_at="x", item_status="published"))

    print("\n[SQL：真执行]")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE items (id TEXT PRIMARY KEY, title TEXT, category TEXT, status TEXT);
        CREATE TABLE users (id TEXT PRIMARY KEY, client_id TEXT UNIQUE, display_name TEXT);
        CREATE TABLE appeals (
            id TEXT PRIMARY KEY, item_id TEXT REFERENCES items (id), report_id TEXT,
            client_id TEXT NOT NULL, user_id TEXT REFERENCES users (id), reason TEXT NOT NULL,
            evidence TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL, handled_at TEXT, handled_by TEXT,
            resolution_note TEXT NOT NULL DEFAULT ''
        );
        CREATE UNIQUE INDEX idx_appeals_open ON appeals (item_id, user_id) WHERE status = 'pending';
        CREATE TABLE audit_logs (id TEXT PRIMARY KEY, actor TEXT, action TEXT, target_type TEXT,
                                 target_id TEXT, from_status TEXT, to_status TEXT, note TEXT, created_at TEXT);
        """
    )
    conn.execute("INSERT INTO items VALUES ('evt-1', '人工智能讲座', 'lectures', 'hidden')")
    conn.execute("INSERT INTO items VALUES ('evt-2', '社团招新', 'recruitment', 'published')")
    conn.execute("INSERT INTO users VALUES ('u-1', 'client-1', '')")
    conn.executemany(
        "INSERT INTO appeals VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            ("app-a", "evt-1", None, "client-1", "u-1", "请复核这条通知", "", "pending",
             "2026-12-02T09:00:00+08:00", None, None, ""),
            ("app-b", "evt-2", None, "client-1", "u-1", "历史申诉", "", "accepted",
             "2026-12-01T09:00:00+08:00", "2026-12-01T10:00:00+08:00", "admin", "已恢复"),
        ],
    )
    # 被隐藏之前的真实状态（模拟后台处理留下的审计）
    conn.execute(
        "INSERT INTO audit_logs VALUES ('aud-prev', 'admin', 'report_hide', 'item', 'evt-1', 'published', 'hidden', '', '2026-12-02T08:00:00+08:00')"
    )

    rows = conn.execute(sql.LIST_SQL, {"status": None, "limit": 10, "offset": 0}).fetchall()
    check("列表返回全部", len(rows) == 2)
    check("待处理置顶", rows[0]["id"] == "app-a", rows[0]["id"])
    check("JOIN 出条目标题", rows[0]["item_title"] == "人工智能讲座")
    check("JOIN 出条目状态", rows[0]["item_status"] == "hidden")
    check("总数", conn.execute(sql.COUNT_SQL, {"status": None}).fetchone()["n"] == 2)
    check("按状态过滤", conn.execute(sql.COUNT_SQL, {"status": "pending"}).fetchone()["n"] == 1)
    check("按用户列出", len(conn.execute(sql.BY_USER_SQL, {"user_id": "u-1", "limit": 10, "offset": 0}).fetchall()) == 2)
    check("查重语句命中", conn.execute(sql.OPEN_EXISTS_SQL, {"item_id": "evt-1", "user_id": "u-1"}).fetchone()[0] == 1)
    check("查重语句对已处理不命中", conn.execute(sql.OPEN_EXISTS_SQL, {"item_id": "evt-2", "user_id": "u-1"}).fetchone()[0] == 0)
    check("上一条状态取到 published", conn.execute(sql.PREVIOUS_STATUS_SQL, {"item_id": "evt-1"}).fetchone()["from_status"] == "published")

    # 同条目同用户再插 pending：部分唯一索引拒绝（app-a 仍是 pending）
    try:
        conn.execute(
            sql.INSERT_APPEAL_SQL,
            {"id": "app-c", "item_id": "evt-1", "report_id": None, "client_id": "client-2",
             "user_id": "u-1", "reason": "重复申诉", "evidence": "", "created_at": "2026-12-03T09:00:00+08:00"},
        )
        blocked = False
    except sqlite3.IntegrityError:
        blocked = True
    check("同条目同用户只能一条 pending", blocked)

    # 换条目可插入（evt-2 那条已受理，不占 pending）
    conn.execute(
        sql.INSERT_APPEAL_SQL,
        {"id": "app-c", "item_id": "evt-2", "report_id": None, "client_id": "client-2",
         "user_id": "u-1", "reason": "另一条申诉", "evidence": "", "created_at": "2026-12-03T09:00:00+08:00"},
    )
    check("插入申诉", conn.execute("SELECT COUNT(*) FROM appeals").fetchone()[0] == 3)

    decision = domain.plan_decision(
        appeal(id="app-a"), action="accept", created_at="2026-12-03T11:00:00+08:00",
        item_status="hidden", previous_status="published",
    )
    conn.execute(
        sql.SET_APPEAL_STATUS_SQL,
        {"appeal_id": "app-a", "from_status": decision.appeal_from, "to_status": decision.appeal_to,
         "handled_at": "2026-12-03T11:00:00+08:00", "handled_by": "admin", "note": ""},
    )
    conn.execute(
        sql.SET_ITEM_STATUS_SQL,
        {"item_id": "evt-1", "from_status": decision.item_from, "to_status": decision.item_to},
    )
    for row in decision.audits:
        conn.execute(sql.INSERT_AUDIT_SQL, row)
    conn.commit()

    check("申诉已变 accepted", conn.execute("SELECT status FROM appeals WHERE id='app-a'").fetchone()[0] == "accepted")
    check("条目已恢复 published", conn.execute("SELECT status FROM items WHERE id='evt-1'").fetchone()[0] == "published")
    check("审计落了两条", conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == 3)
    again = conn.execute(
        sql.SET_APPEAL_STATUS_SQL,
        {"appeal_id": "app-a", "from_status": "pending", "to_status": "rejected",
         "handled_at": "x", "handled_by": "admin", "note": ""},
    )
    check("带 from_status 的更新可防并发", again.rowcount == 0)
    stats = {k: conn.execute(v).fetchone()[0] for k, v in sql.STATS_SQL.items()}
    check("统计：pending 1", stats["pending_appeals"] == 1, str(stats))
    check("统计：accepted 2", stats["accepted_appeals"] == 2, str(stats))
    check("统计：rejected 0", stats["rejected_appeals"] == 0)

    print("\n[工程约束]")
    schema = (ROOT / "apps" / "api" / "app" / "db" / "schema.sql").read_text(encoding="utf-8")
    check("schema 有 appeals", "CREATE TABLE IF NOT EXISTS appeals" in schema)
    check("schema 有部分唯一索引", "idx_appeals_open" in schema and "WHERE status = 'pending'" in schema)
    check("审计 CHECK 放开 appeal", "target_type IN ('report', 'item', 'appeal')" in schema)
    migration = ROOT / "apps" / "api" / "migrations" / "versions" / "0007_appeals.py"
    check("迁移 0007 存在", migration.exists())
    check("迁移链正确", 'down_revision = "0006_guides"' in migration.read_text(encoding="utf-8"))

    me_router = (ROOT / "apps" / "api" / "app" / "routers" / "me.py").read_text(encoding="utf-8")
    check("我的申诉接口", '@router.get("/appeals"' in me_router)
    check("提交申诉用 POST", '@router.post(' in me_router and '"/appeals"' in me_router)
    admin_router = (ROOT / "apps" / "api" / "app" / "routers" / "admin.py").read_text(encoding="utf-8")
    check("后台申诉列表", '@router.get("/appeals"' in admin_router)
    check("后台处理用 POST", '@router.post(\n    "/appeals/{appeal_id}/resolve"' in admin_router)
    check("后台申诉统计", '@router.get("/appeals/stats"' in admin_router)

    print(f"\n结果：{PASSED} 项通过，{len(FAILED)} 项失败")
    for name in FAILED:
        print(f"  - {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
