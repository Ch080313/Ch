"""第 9 步自检：管理后台（鉴权 / 状态机 / 审计 / SQL）。

跑法（工作目录 apps/api）：
    python tools/verify_admin.py

只依赖标准库：状态机与鉴权是纯函数（`app/services/moderation.py`），
SQL 用标准库 sqlite3 原样执行（与生产 PG 的 SQL 方言一致到本项目的用法）。
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # nicheknow/
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.db import moderation_sql as sql  # noqa: E402
from app.services import moderation as domain  # noqa: E402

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


def report(**over: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "rep-1",
        "item_id": "evt-1002",
        "status": "open",
        "item_status": "published",
        "reason": "expired",
        "detail": "",
    }
    base.update(over)
    return base


def main() -> int:
    print("\n[鉴权]")
    check("未配置口令 → 503", domain.authorize("x", "") == (503, "管理后台未启用：请先在环境变量中配置 ADMIN_TOKEN"))
    check("缺口令 → 401", domain.authorize(None, "secret") == (401, "缺少管理口令"))
    check("空串口令 → 401", domain.authorize("", "secret")[0] == 401)
    check("错口令 → 403", domain.authorize("nope", "secret")[0] == 403)
    check("对口令 → 放行", domain.authorize("secret", "secret") is None)
    check("口令前后缀不放行", domain.authorize("secret ", "secret")[0] == 403)
    check("大小写敏感", domain.authorize("Secret", "secret")[0] == 403)

    print("\n[状态机：下线]")
    plan = domain.plan_resolution(report(), action="remove", note="已确认过期", created_at="2026-12-03T10:00:00+08:00")
    check("反馈 open → handled", plan.report_to == "handled")
    check("条目 published → removed", plan.item_to == "removed")
    check("写两条审计", len(plan.audits) == 2)
    check("审计 target_type 覆盖 report/item", {a["target_type"] for a in plan.audits} == {"report", "item"})
    check("审计带备注", all(a["note"] == "已确认过期" for a in plan.audits))
    check("审计 id 以 aud- 开头", all(str(a["id"]).startswith("aud-") for a in plan.audits))

    print("\n[状态机：隐藏 / 驳回]")
    hide = domain.plan_resolution(report(), action="hide", created_at="2026-12-03T10:00:00+08:00")
    check("隐藏 → handled", hide.report_to == "handled")
    check("条目 → hidden", hide.item_to == "hidden")
    reject = domain.plan_resolution(report(), action="reject", created_at="2026-12-03T10:00:00+08:00")
    check("驳回 → rejected", reject.report_to == "rejected")
    check("驳回不动条目", reject.item_to is None and len(reject.audits) == 1)

    print("\n[状态机：拒绝路径]")
    check("已处理反馈不可重复处理", expect(domain.ReportClosed, domain.plan_resolution, report(status="handled"), action="remove", created_at="x"))
    check("已驳回反馈不可处理", expect(domain.ReportClosed, domain.plan_resolution, report(status="rejected"), action="hide", created_at="x"))
    check("未知动作", expect(domain.TransitionError, domain.plan_resolution, report(), action="delete", created_at="x"))
    check("removed 条目不能再隐藏", expect(domain.TransitionError, domain.plan_resolution, report(item_status="removed"), action="hide", created_at="x"))
    check("hidden 条目可直接下线", domain.plan_resolution(report(item_status="hidden"), action="remove", created_at="x").item_to == "removed")
    check("draft 条目可下线", domain.plan_resolution(report(item_status="draft"), action="remove", created_at="x").item_to == "removed")

    print("\n[条目状态机]")
    check("published → hidden", domain.item_transition("published", "hidden") == "hidden")
    check("hidden → removed", domain.item_transition("hidden", "removed") == "removed")
    check("removed 终态", domain.item_transition("removed", "published") is None)
    check("幂等：同状态返回自身", domain.item_transition("hidden", "hidden") == "hidden")

    print("\n[审计 id]")
    a = domain.audit_id("admin", "report", "rep-1", "remove", "2026-12-03T10:00:00+08:00")
    b = domain.audit_id("admin", "report", "rep-1", "remove", "2026-12-03T10:00:00+08:00")
    check("同输入同 id（可重放）", a == b)
    check("id 长度 = 16", len(a) == 16, a)
    check("不同动作不同 id", a != domain.audit_id("admin", "report", "rep-1", "hide", "2026-12-03T10:00:00+08:00"))

    print("\n[SQL：真执行]")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE items (id TEXT PRIMARY KEY, title TEXT, category TEXT, status TEXT);
        CREATE TABLE reports (id TEXT PRIMARY KEY, item_id TEXT, reason TEXT, detail TEXT,
                              contact TEXT, status TEXT, created_at TEXT);
        CREATE TABLE audit_logs (id TEXT PRIMARY KEY, actor TEXT, action TEXT, target_type TEXT,
                                 target_id TEXT, from_status TEXT, to_status TEXT, note TEXT, created_at TEXT);
        """
    )
    conn.execute("INSERT INTO items VALUES ('evt-1', '人工智能讲座', 'lectures', 'published')")
    conn.execute("INSERT INTO items VALUES ('evt-2', '社团招新', 'recruitment', 'hidden')")
    conn.executemany(
        "INSERT INTO reports VALUES (?,?,?,?,?,?,?)",
        [
            ("rep-a", "evt-1", "expired", "过期了", None, "open", "2026-12-02T09:00:00+08:00"),
            ("rep-b", "evt-2", "wrong", "有错", "a@b.c", "handled", "2026-12-01T09:00:00+08:00"),
        ],
    )

    rows = conn.execute(sql.REPORT_LIST_SQL, {"status": None, "limit": 10, "offset": 0}).fetchall()
    check("列表返回全部", len(rows) == 2)
    check("待处理置顶", rows[0]["id"] == "rep-a", rows[0]["id"])
    check("JOIN 出条目标题", rows[0]["item_title"] == "人工智能讲座")
    check("JOIN 出条目状态", rows[1]["item_status"] == "hidden")
    only_open = conn.execute(sql.REPORT_LIST_SQL, {"status": "open", "limit": 10, "offset": 0}).fetchall()
    check("按状态过滤", [r["id"] for r in only_open] == ["rep-a"])
    check("总数按状态过滤", conn.execute(sql.REPORT_COUNT_SQL, {"status": "handled"}).fetchone()["n"] == 1)

    plan = domain.plan_resolution(
        {"id": "rep-a", "item_id": "evt-1", "status": "open", "item_status": "published"},
        action="remove",
        note="下线",
        created_at="2026-12-03T11:00:00+08:00",
    )
    conn.execute(sql.SET_REPORT_STATUS_SQL, {"report_id": "rep-a", "from_status": plan.report_from, "to_status": plan.report_to})
    conn.execute(sql.SET_ITEM_STATUS_SQL, {"item_id": "evt-1", "from_status": plan.item_from, "to_status": plan.item_to})
    for row in plan.audits:
        conn.execute(sql.INSERT_AUDIT_SQL, row)
    conn.commit()

    check("反馈已变 handled", conn.execute("SELECT status FROM reports WHERE id='rep-a'").fetchone()["status"] == "handled")
    check("条目已变 removed", conn.execute("SELECT status FROM items WHERE id='evt-1'").fetchone()["status"] == "removed")
    check("审计落了两条", conn.execute("SELECT COUNT(*) AS n FROM audit_logs").fetchone()["n"] == 2)

    again = conn.execute(sql.SET_REPORT_STATUS_SQL, {"report_id": "rep-a", "from_status": "open", "to_status": "handled"})
    check("带 from_status 的更新可防并发", again.rowcount == 0)

    audit = conn.execute(sql.AUDIT_LIST_SQL, {"target_type": "item", "target_id": None, "limit": 10, "offset": 0}).fetchall()
    check("按目标类型过滤审计", len(audit) == 1)
    audit_all = conn.execute(sql.AUDIT_LIST_SQL, {"target_type": None, "target_id": None, "limit": 10, "offset": 0}).fetchall()
    check("审计倒序（同一时刻按 id 兜底）", audit_all[0]["id"] > audit_all[1]["id"], str([r["id"] for r in audit_all]))
    check("审计总数", conn.execute(sql.AUDIT_COUNT_SQL, {"target_type": None, "target_id": None}).fetchone()["n"] == 2)
    stats = {k: conn.execute(v).fetchone()["n"] for k, v in sql.STATS_SQL.items()}
    check("统计：待处理 0", stats["open_reports"] == 0, str(stats))
    check("统计：已处理 2", stats["handled_reports"] == 2, str(stats))
    check("统计：removed 1", stats["removed_items"] == 1, str(stats))

    print("\n[工程约束]")
    schema = (ROOT / "apps" / "api" / "app" / "db" / "schema.sql").read_text(encoding="utf-8")
    check("schema 有 audit_logs", "CREATE TABLE IF NOT EXISTS audit_logs" in schema)
    check("audit 有 target_type CHECK", "target_type IN ('report', 'item', 'appeal')" in schema)
    migration = ROOT / "apps" / "api" / "migrations" / "versions" / "0005_audit.py"
    check("迁移 0005 存在", migration.exists())
    check("迁移链正确", 'down_revision = "0004_notifications"' in migration.read_text(encoding="utf-8"))

    router = (ROOT / "apps" / "api" / "app" / "routers" / "admin.py").read_text(encoding="utf-8")
    check("路由前缀 /admin", 'prefix="/admin"' in router)
    check("处理接口用 POST", '@router.post("/reports/{report_id}/resolve"' in router)
    check("审计接口存在", '@router.get("/audit"' in router)
    check("统计接口存在", '@router.get("/stats"' in router)
    check("路由不读环境变量（鉴权只在 core/admin.py）", "os.environ" not in router and "getenv" not in router)

    core = (ROOT / "apps" / "api" / "app" / "core" / "admin.py").read_text(encoding="utf-8")
    check("定长比较", "hmac.compare_digest" in core)
    check("只认请求头", 'Header(alias=ADMIN_HEADER)' in core)

    # ---- 搜索词记录 ----
    import app.db.searchlog_repo as slog_repo
    import app.services.searchlog as slog

    slog_repo.reset_memory()
    slog_repo.record(None, "  讲座 ", hits=5)
    slog_repo.record(None, "讲座", hits=0)
    slog_repo.record(None, "校车", hits=0)
    slog_repo.record(None, "", hits=3)
    stats_terms = slog.summarize(slog_repo.recent())
    check("搜索词聚合同词", stats_terms["unique"] == 2, str(stats_terms["unique"]))
    check("搜索词计数", next(t for t in stats_terms["terms"] if t["q"] == "讲座")["count"] == 2)
    check("零结果计数", stats_terms["zero"] == 2, str(stats_terms["zero"]))
    check("零结果率", stats_terms["zero_rate"] == round(2 / 3, 4), str(stats_terms["zero_rate"]))
    check("按次数倒序", stats_terms["terms"][0]["q"] == "讲座")
    admin_src = (ROOT / "apps/api/app/routers/admin.py").read_text(encoding="utf-8")
    check("后台有 /searches", '"/searches"' in admin_src)
    check(
        "搜索路由记录查询",
        "searchlog_repo.record_async" in (ROOT / "apps/api/app/routers/search.py").read_text(encoding="utf-8"),
    )
    check("页面渲染搜索词", "搜索词（近" in (ROOT / "apps/web/app/admin/page.tsx").read_text(encoding="utf-8"))
    check("迁移 0011 存在", (ROOT / "apps/api/migrations/versions/0011_search_logs.py").exists())

    check((ROOT / "apps/api/app/services/todos.py").exists(), "内容待办服务存在")
    check("content_todos" in (ROOT / "apps/api/app/db/schema.sql").read_text(encoding="utf-8"), "schema 有 content_todos 表")
    check((ROOT / "apps/api/migrations/versions/0012_todos.py").exists(), "迁移 0012 存在")
    admin2 = (ROOT / "apps/api/app/routers/admin.py").read_text(encoding="utf-8")
    check("todo_repo" in admin2, "后台路由接 todo_repo")
    check('"/todos"' in admin2, "/todos 接口存在")
    check("/todos/{todo_id}/resolve" in admin2, "待办处理接口存在")
    check("fetchTodos" in (ROOT / "apps/web/lib/admin.ts").read_text(encoding="utf-8"), "前端有 fetchTodos")
    admin_page = (ROOT / "apps/web/app/admin/page.tsx").read_text(encoding="utf-8")
    check("记为待补" in admin_page, "后台有「记为待补」按钮")
    check("内容待办" in admin_page, "后台有待办区块")

    # 11) 搜索词 CSV 导出
    from app.services import searchlog as _log

    _csv = _log.csv_text(
        [
            {"q": "讲座", "count": 8, "zero": 0, "last_at": "2026-12-04 09:12"},
            {"q": "雅思", "count": 3, "zero": 3, "last_at": "2026-12-03 21:04"},
            {"q": 'a,b"c', "count": 1, "zero": 0, "last_at": ""},
        ]
    )
    check(_csv.startswith("\ufeff"), "CSV 带 BOM")
    check("关键词,搜索次数,零结果次数,零结果率,最后搜索时间" in _csv, "CSV 表头")
    check("雅思,3,3,100%" in _csv, "CSV 零结果率 100%")
    check("讲座,8,0,0%" in _csv, "CSV 普通行 0%")
    check('"a,b""c"' in _csv, "CSV 逗号引号转义")
    check("\r\n" in _csv, "CSV 用 CRLF")
    check(not _log.csv_text([], bom=False).startswith("\ufeff"), "CSV 可不带 BOM")

    admin_src2 = (ROOT / "apps/api/app/routers/admin.py").read_text(encoding="utf-8")
    check('"/searches.csv"' in admin_src2, "后台有 CSV 路由")
    check('attachment; filename="searches.csv"' in admin_src2, "CSV 作为附件下载")
    check('"Cache-Control": "no-store"' in admin_src2, "CSV 不缓存")

    lib_src = (ROOT / "apps/web/lib/admin.ts").read_text(encoding="utf-8")
    check("export async function exportSearches(" in lib_src, "前端有导出函数")
    check('"X-Admin-Token": token' in lib_src, "前端带口令请求")
    check("导出 CSV" in admin_page and "handleExport" in admin_page, "后台页有导出按钮")
    check("new Blob([csv]" in admin_page, "导出走 Blob 下载")

    # 12) 待办批量处理（真跑 sqlite）
    import sqlite3 as _sq

    from app.db import todo_repo as _todos

    _conn = _sq.connect(":memory:")
    _conn.row_factory = _sq.Row
    _conn.executescript(_todos.CREATE_TODOS)
    _a, _ = _todos.create_todo(_conn, term="校车时刻表")
    _b, _ = _todos.create_todo(_conn, term="雅思考试安排")
    _c, _ = _todos.create_todo(_conn, term="实验预约入口")
    check(_todos.bulk_resolve(_conn, [_a["id"], _b["id"]], status="ignored") == 2, "批量忽略 2 条")
    check(_todos.bulk_resolve(_conn, [_a["id"]], status="ignored") == 0, "重复处理不再计数")
    check(_todos.get_todo(_conn, _c["id"])["status"] == "open", "未选中的仍待办")
    check(_todos.get_todo(_conn, _a["id"])["status"] == "ignored", "状态已落库")
    check(_todos.bulk_resolve(_conn, [], status="done") == 0, "空列表返回 0")
    check(_todos.bulk_resolve(None, ["x"], status="done") == 0, "内存模式不炸")

    admin_src3 = (ROOT / "apps/api/app/routers/admin.py").read_text(encoding="utf-8")
    check('"/todos/bulk"' in admin_src3, "批量接口存在")
    check("一次最多处理 50 条" in admin_src3, "批量上限提示")
    check("至少选一条待办" in admin_src3, "空选择提示")

    lib_src3 = (ROOT / "apps/web/lib/admin.ts").read_text(encoding="utf-8")
    check("export async function bulkResolveTodos(" in lib_src3, "前端批量函数")
    check("picked.includes(row.id)" in admin_page, "后台有勾选")
    check("handleBulk" in admin_page, "后台有批量处理")

    print(f"\n结果：{PASSED} 项通过，{len(FAILED)} 项失败")
    for name in FAILED:
        print(f"  - {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
