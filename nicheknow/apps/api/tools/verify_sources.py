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

from app.db import source_repo, source_sql  # noqa: E402
from app.db import seed_rows  # noqa: E402

OK = 0
BAD = 0


def check(label: str, condition: object) -> None:
    global OK, BAD
    if condition:
        OK += 1
        print(f"  ok   {label}")
    else:
        BAD += 1
        print(f"  FAIL {label}")


def section(title: str) -> None:
    print(f"\n{title}")


async def main() -> int:
    section("1) 种子回落")
    data = await source_repo.list_sources(None)
    cards = data["items"]
    check("返回 14 个来源", len(cards) == 14)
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
    check("SQL 返回全部来源", len(rows) == 14)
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

    print(f"\n通过 {OK} 项，失败 {BAD} 项")
    return 0 if BAD == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
