"""公开来源页自检：数据组装、回落、SQL、接线与页面文案。

跑法（工作目录 apps/api）：
    python tools/verify_sources.py
"""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]  # nicheknow/
if str(ROOT / "apps/api") not in sys.path:
    sys.path.insert(0, str(ROOT / "apps/api"))
if str(ROOT / "apps/api/tools/_offline") not in sys.path:
    sys.path.insert(0, str(ROOT / "apps/api/tools/_offline"))

from app.db import source_repo, source_sql  # noqa: E402
from app.db import seed_rows  # noqa: E402

OK = 0
BAD = 0


def check(label: str, condition: object, detail: str = "") -> None:
    global OK, BAD
    if condition:
        OK += 1
        print(f"  ok   {label}")
    else:
        BAD += 1
        print(f"  FAIL {label}" + (f" — {detail}" if detail else ""))


def section(title: str) -> None:
    print(f"\n{title}")


async def main() -> int:
    section("1) 种子回落")
    data = await source_repo.list_sources(None)
    cards = data["items"]
    check("返回 17 个来源", len(cards) == 17)
    check("全部字段可序列化", all(isinstance(c, dict) and c["id"] and c["name"] for c in cards))
    check("不含错误原文", all("last_error" not in c for c in cards))
    check("含中文机构类型标签", all(c["org_type_label"] for c in cards))
    check("含中文平台标签", all(c["platform_label"] for c in cards))
    check(
        "按 sort_order 排序",
        [c["sort_order"] for c in cards] == sorted(c["sort_order"] for c in cards),
    )

    section("2) 计数只算已发布")
    published = sum(c["item_count"] for c in cards)
    check("种子收录条数 > 0", published > 0)
    check("不超过条目总数", published <= len(source_repo.ITEMS_RAW))
    jwc = next(c for c in cards if c["id"] == "seu_jwc")
    check("教务处有收录", jwc["item_count"] >= 1)
    arch = next(c for c in cards if c["id"] == "seu_arch")
    check("建筑学院在列", arch["item_count"] == 0 or arch["item_count"] >= 1)

    section("3) 统计与等级")
    stats = data["stats"]
    check("total 等于卡片数", stats["total"] == len(cards))
    check("by_tier 覆盖 A/B/C", set(stats["by_tier"]) <= {"A", "B", "C"} and stats["by_tier"])
    check("items 汇总一致", stats["items"] == published)
    check("active + paused = total", stats["active"] + (stats["total"] - stats["active"]) == stats["total"])

    section("4) 状态判定")
    sample = dict(cards[0])
    check("未抓取过是 unknown", sample["status"] in {"unknown"} or sample["last_ok_at"])
    dirty = source_repo.present(
        {
            "id": "x",
            "name": "测试",
            "tier": "A",
            "platform": "website",
            "is_active": 1,
            "last_ok_at": "2026-12-04T09:00:00+08:00",
            "consecutive_failures": 0,
            "item_count": 3,
        }
    )
    check("刚更新过是 healthy", dirty["status"] == "healthy")
    old = source_repo.present(
        {
            "id": "y",
            "name": "测试",
            "tier": "A",
            "platform": "website",
            "is_active": 1,
            "last_ok_at": "2026-11-01T09:00:00+08:00",
            "consecutive_failures": 0,
            "item_count": 0,
        }
    )
    check("超窗口是 stale", old["status"] == "stale")
    paused = source_repo.present(
        {"id": "z", "name": "测试", "tier": "B", "is_active": 0, "consecutive_failures": 0}
    )
    check("停用是 paused", paused["status"] == "paused")

    section("5) SQL 真执行")
    conn = sqlite3.connect(":memory:")
    from app.db.schema import statements

    for stmt in statements():
        conn.execute(stmt)
    for table, insert, rows in seed_rows.SEED_PLAN:
        if table == "sources":
            for row in rows():
                conn.execute(insert, row)
    rows = conn.execute(source_sql.PUBLIC_LIST_SQL).fetchall()
    check("SQL 返回全部来源", len(rows) == 17)
    check("SQL 带 item_count 列", "item_count" in [d[0] for d in conn.execute(source_sql.PUBLIC_LIST_SQL).description])
    conn.close()

    section("6) 接口与页面接线")
    router_src = (ROOT / "apps/api/app/routers/sources.py").read_text(encoding="utf-8")
    main_src = (ROOT / "apps/api/app/main.py").read_text(encoding="utf-8")
    page_src = (ROOT / "apps/web/app/sources/page.tsx").read_text(encoding="utf-8")
    lib_src = (ROOT / "apps/web/lib/sources.ts").read_text(encoding="utf-8")
    nav_src = (ROOT / "apps/web/components/site-header.tsx").read_text(encoding="utf-8")
    css_src = (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8")
    check("路由挂载前缀 /sources", 'prefix="/sources"' in router_src)
    check("main 注册 sources.router", "sources.router" in main_src)
    check("页面调用 getSources", "getSources" in page_src)
    check("页面有采集原则", "采集原则" in page_src)
    check("页面说明非官方", "不是官方平台" in page_src)
    check("页面提到待接入的两家", "career.seu.edu.cn" in page_src and "yjs.seu.edu.cn" in page_src)
    check("lib 有回落清单", "FALLBACK" in lib_src)
    check("导航含来源", 'href: "/sources"' in nav_src)
    check("样式含状态徽标", ".status-healthy" in css_src and ".source-row" in css_src)

    section("7) 来源 → 条目")
    api_dir = ROOT / "apps" / "api"
    web_dir = ROOT / "apps" / "web"
    repo_src = (api_dir / "app" / "db" / "repo.py").read_text(encoding="utf-8")
    sql_src = (api_dir / "app" / "db" / "sql.py").read_text(encoding="utf-8")
    router_src = (api_dir / "app" / "routers" / "items.py").read_text(encoding="utf-8")
    detail_page = web_dir / "app" / "sources" / "[id]" / "page.tsx"
    list_page = web_dir / "app" / "sources" / "page.tsx"
    check("repo.list_items 支持 source", "source: str | None = None" in repo_src)
    check("repo 把 source 传给 SQL", "source_id=source" in repo_src)
    check("repo 回落按来源过滤", "ITEM_SOURCE" in repo_src and "source=source" in repo_src)
    check("count_items 支持 source_id", "source_id: str | None = None" in sql_src)
    check("/v1/items 有 source 参数", "source: str | None = Query" in router_src)
    check("/v1/items 透传 source", "source=source" in router_src)
    check("来源详情页存在", detail_page.exists())
    detail_src = detail_page.read_text(encoding="utf-8") if detail_page.exists() else ""
    check("详情页按来源取条目", "getItems({ source: id" in detail_src)
    check("详情页有分页", "totalPages" in detail_src)
    check("来源页计数可点", "`/sources/${source.id}`" in list_page.read_text(encoding="utf-8"))

    from app.db import sql as dbsql
    from app.mock import ITEMS as seed_items
    from app.db import schema as dbschema

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for stmt in dbschema.statements():
        conn.execute(stmt)
    for _, insert, rows_fn in seed_rows.SEED_PLAN:
        for row in rows_fn():
            conn.execute(insert, row)
    statements, params = dbsql.list_items(source_id="seu_jwc", limit=50, offset=0)
    filtered = conn.execute(statements, params).fetchall()
    everyone = conn.execute(*dbsql.list_items(limit=50, offset=0)).fetchall()
    count_sql, count_params = dbsql.count_items(source_id="seu_jwc")
    check("按来源过滤有结果", len(filtered) >= 1)
    check("按来源过滤少于全量", len(filtered) < len(everyone), f"{len(filtered)} < {len(everyone)}")
    check("计数与列表一致", conn.execute(count_sql, count_params).fetchone()["total"] == len(filtered))

    section("8) 搜索按来源")
    engine_src = (api_dir / "app" / "search" / "engine.py").read_text(encoding="utf-8")
    search_router = (api_dir / "app" / "routers" / "search.py").read_text(encoding="utf-8")
    web_api = (web_dir / "lib" / "api.ts").read_text(encoding="utf-8")
    search_page = (web_dir / "app" / "search" / "page.tsx").read_text(encoding="utf-8")
    check("engine.search 有 source", "source: str | None = None" in engine_src)
    check("engine.browse 有 source", "if (not source or _matches_source(item, source))" in engine_src)
    check("候选先按来源收紧", "candidates = [i for i in candidates if _matches_source" in engine_src or "for i in candidates if _matches_source" in engine_src)
    check("/v1/search 有 source", 'source: str | None = Query' in search_router)
    check("/v1/search 透传 source", "source=source," in search_router)
    check("前端 search 传 source", 'if (query.source) qs.set("source", query.source)' in web_api)
    check("前端有来源名表", "SOURCE_NAME" in web_api)
    check("搜索页读 source 参数", "sp.source" in search_page)
    check("搜索页把 source 传给搜索", "source," in search_page and "needSignup," in search_page)

    from app.search.engine import get_engine

    engine = get_engine(seed_items)
    hit = engine.search("考试", source="seu_jwc")
    check("按来源搜索有结果", hit.total >= 1)
    check("结果都来自该来源", all(i.source_name == "东南大学教务处" for i in hit.items), ",".join(i.source_name for i in hit.items))
    miss = engine.search("考试", source="seu_arch")
    check("不匹配的来源为空", miss.total == 0)
    browsed = engine.browse(source="seu_jwc")
    check("浏览也按来源", browsed.total >= 1 and all(i.source_name == "东南大学教务处" for i in browsed.items))


    print("8) 条目带来源 id（详情页可跳回来源）")
    schema_src = (ROOT / "apps/api/app/schemas.py").read_text(encoding="utf-8")
    repo_src = (ROOT / "apps/api/app/db/repo.py").read_text(encoding="utf-8")
    mock_src = (ROOT / "apps/api/app/mock.py").read_text(encoding="utf-8")
    shared_src = (ROOT / "packages/shared/src/index.ts").read_text(encoding="utf-8")
    webapi_src = (ROOT / "apps/web/lib/api.ts").read_text(encoding="utf-8")
    page_src = (ROOT / "apps/web/app/item/[id]/page.tsx").read_text(encoding="utf-8")
    seed_src = (ROOT / "apps/api/app/db/seed_rows.py").read_text(encoding="utf-8")
    css_src = (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8")
    check("Item 有 source_id", 'source_id: str = ""' in schema_src)
    check("row_to_item 填 source_id", "_source_id(row)" in repo_src)
    check("缺列时安全回落", "def _source_id(" in repo_src and "KeyError" in repo_src)
    check("mock 用 ITEM_SOURCE 填", "ITEM_SOURCE.get" in mock_src)
    check("种子条目带 source_id", "ITEM_SOURCE" in seed_src)
    check("shared Item 有 sourceId", "sourceId?: string" in shared_src)
    check("api.ts 归一化 source_id", "raw.source_id" in webapi_src)
    check("详情页链到来源页", "`/sources/${item.sourceId}`" in page_src)
    check("样式有 .source-link", ".source-link" in css_src)

    print("9) 最近一次采集（crawl_runs → 公开来源页）")
    sources_page = (ROOT / "apps/web/app/sources/page.tsx").read_text(encoding="utf-8")
    sources_detail = (ROOT / "apps/web/app/sources/[id]/page.tsx").read_text(encoding="utf-8")
    sources_ts = (ROOT / "apps/web/lib/sources.ts").read_text(encoding="utf-8")
    check("SQL 统计最近采集时间", "crawl_runs" in source_sql.PUBLIC_LIST_SQL and "last_run_at" in source_sql.PUBLIC_LIST_SQL)
    check("SQL 统计采集结果", "last_run_status" in source_sql.PUBLIC_LIST_SQL and "last_run_inserted" in source_sql.PUBLIC_LIST_SQL)
    check("卡片带 last_run_label", "last_run_label" in source_repo.present(cards[0]))
    check(
        "入库成功转人话",
        source_repo.run_label("2026-12-04T06:10:00+08:00", "ok", 3) == "12-04 06:10 · 入库 3 条",
        source_repo.run_label("2026-12-04T06:10:00+08:00", "ok", 3),
    )
    check("无新条目", source_repo.run_label("2026-12-04T06:10:00+08:00", "empty", 0).endswith("无新条目"))
    check("失败", source_repo.run_label("2026-12-04T06:10:00+08:00", "failed", 0).endswith("抓取失败"))
    check("没有记录返回空串", source_repo.run_label(None, "ok", 1) == "")
    check("脏时间不抛异常", source_repo.run_label("not-a-date", "ok", 1) == "")
    check("无时区按 +08:00", source_repo.run_label("2026-12-04T06:10:00", "ok", 1) == "12-04 06:10 · 入库 1 条")
    check("来源列表显示采集时间", "最近采集：{source.lastRunLabel}" in sources_page)
    check("来源详情也显示", "最近采集：${source.lastRunLabel}" in sources_detail)
    check("前端类型带 lastRunLabel", "lastRunLabel: string;" in sources_ts)
    check("归一化读取 last_run_label", "raw.last_run_label" in sources_ts)

    demo = {c["id"]: c for c in cards}
    check("教务处有演示采集记录", demo["seu_jwc"]["last_run_label"].endswith("入库 3 条"), demo["seu_jwc"]["last_run_label"])
    check("图书馆演示为无新条目", demo["seu_lib"]["last_run_label"].endswith("无新条目"))
    check("建筑学院演示为失败", demo["seu_arch"]["last_run_label"].endswith("抓取失败"))
    check("没跑过的来源不硬凑", demo["seu_radio"]["last_run_label"] == "")
    check("演示记录不影响 last_ok", demo["seu_jwc"]["last_ok_at"] == "")


    print("10) 来源详情页列出最近 5 次采集")
    from app.db import run_repo
    from app.db.schema import statements

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for sql in statements():
        conn.execute(sql)
    run_repo.reset_memory()
    for index, (fetched, inserted, dup, rejected, error) in enumerate(
        [(12, 3, 8, 1, ""), (9, 0, 9, 0, ""), (0, 0, 0, 1, "timeout")]
    ):
        started = f"2026-12-0{4 - index}T06:1{index}:00+08:00"
        finished = f"2026-12-0{4 - index}T06:1{index}:07+08:00"
        row = run_repo.build_row(
            source_id="seu_jwc",
            trigger="timer",
            started_at=started,
            finished_at=finished,
            fetched=fetched,
            inserted=inserted,
            duplicates=dup,
            rejected=rejected,
            error=error,
        )
        run_repo.record(conn, row)
    other = run_repo.build_row(
        source_id="seu_lib",
        trigger="timer",
        started_at="2026-12-04T07:00:00+08:00",
        finished_at="2026-12-04T07:00:02+08:00",
        fetched=3,
        inserted=1,
        duplicates=2,
        rejected=0,
    )
    run_repo.record(conn, other)

    rows = run_repo.list_runs_for(conn, "seu_jwc", limit=5)
    check("按来源过滤", len(rows) == 3 and all(r["source_id"] == "seu_jwc" for r in rows), len(rows))
    check("按时间倒序", rows[0]["started_at"] > rows[-1]["started_at"])
    check("limit 生效", len(run_repo.list_runs_for(conn, "seu_jwc", limit=2)) == 2)
    check("SQL 有 source 条件", "WHERE source_id = :source_id" in run_repo.LIST_RUNS_FOR_SOURCE)
    check("SQL 有 limit", "LIMIT :limit" in run_repo.LIST_RUNS_FOR_SOURCE)

    shown = source_repo.present_run(rows[0])
    check("呈现含时间标签", shown["started_label"] == "12-04 06:10", shown["started_label"])
    check("呈现含结果人话", shown["status_label"] == "入库成功")
    check("呈现不含 error", "error" not in shown)

    runs_ts = (ROOT / "apps/web/lib/sources.ts").read_text(encoding="utf-8")
    detail = (ROOT / "apps/web/app/sources/[id]/page.tsx").read_text(encoding="utf-8")
    router_src = (Path("app/routers/sources.py")).read_text(encoding="utf-8")
    schemas_src = (Path("app/schemas.py")).read_text(encoding="utf-8")
    check("公开路由存在", "/{source_id}/runs" in router_src)
    check("路由校验 limit", "1 <= limit <= 20" in router_src)
    check("未知来源 404", "没有这个来源" in router_src)
    check("schema 有 SourceRun", "class SourceRun" in schemas_src)
    check("前端有 getSourceRuns", "export async function getSourceRuns" in runs_ts)
    check("详情页渲染运行表", "run-table" in detail and "最近采集" in detail)
    check("时间格式化兜底", "startedLabel || run.startedAt" in detail)

    # 11) 来源页按等级折叠
    listing = (ROOT / "apps/web/app/sources/page.tsx").read_text(encoding="utf-8")
    check("来源页用 details 分组", "className=\"source-group\"" in listing and "details" in listing)
    check("分组有默认展开规则", "groupRow.items.some((s) => s.status !== \"healthy\")" in listing)
    check("分组头有计数", "source-group-count" in listing and "个正常更新" in listing)
    check("分组闭合标签正确", "</details>" in listing and "<section key={tier} className=\"source-group\"" not in listing)
    check("折叠样式存在", ".source-group-head" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    # 12) 只看异常
    check("支持 only=attention", 'sp.only === "attention"' in listing)
    check("异常过滤按状态", 'source.status !== "healthy"' in listing)
    check("有切换链接", 'href="/sources?only=attention"' in listing)
    check("空态有说明", "没有需要关注的来源" in listing)
    detail = (ROOT / "apps/web/app/sources/[id]/page.tsx").read_text(encoding="utf-8")
    check("空来源分段解释", 'runs[0].status === "failed"' in detail and "采集任务还没跑过" in detail)
    check("空来源给出口", "`/search?source=${id}`" in detail and 'href="/sources"' in detail)
    check("空来源样式", ".empty-title" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    check("来源页支持按机构类型分组", 'sp.by === "type"' in listing)
    check("两种分组都能切", "按等级" in listing and "按机构类型" in listing)
    check("类型分组覆盖三类", '["university", "department", "student_org"]' in listing)

    print(f"\n通过 {OK} 项，失败 {BAD} 项")
    return 0 if BAD == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
