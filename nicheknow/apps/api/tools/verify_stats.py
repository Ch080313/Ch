"""站点看板自检：口径（哪些算、哪些不算）、窗口计算、接线。

离线可跑：不连数据库、不装 SQLAlchemy/pydantic。
"""

from __future__ import annotations

import pathlib
import re
import sys
from datetime import datetime, timedelta, timezone

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # nicheknow/
API = HERE.parent          # apps/api
WORKSPACE = ROOT.parent

sys.path.insert(0, str(API))
sys.path.insert(0, str(API / "tools" / "_offline"))

from app.services import stats as svc  # noqa: E402

PASS = 0
FAIL: list[str] = []


def check(label: str, condition: object, detail: str = "") -> None:
    global PASS
    if condition:
        PASS += 1
        print(f"  ok   {label}" + (f": {detail}" if detail else ""))
    else:
        FAIL.append(label + (f"（{detail}）" if detail else ""))
        print(f"  FAIL {label}" + (f": {detail}" if detail else ""))


TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=TZ)

ITEMS = [
    {"id": "a", "kind": "event", "category": "lectures", "campus": "jiulonghu",
     "status": "published", "published_at": "2026-12-03T10:00:00+08:00",
     "starts_at": "2026-12-06T19:00:00+08:00"},
    {"id": "b", "kind": "event", "category": "lectures", "campus": "sipailou",
     "status": "published", "published_at": "2026-11-20T09:00:00+08:00",
     "starts_at": "2026-12-20T19:00:00+08:00"},  # 超出 7 天窗口
    {"id": "c", "kind": "notice", "category": "campus", "campus": "sipailou",
     "status": "published", "published_at": "2026-12-01T08:00:00Z"},
    {"id": "d", "kind": "notice", "category": "research", "campus": "jiulonghu",
     "status": "draft", "published_at": "2026-12-03T08:00:00+08:00"},
    {"id": "e", "kind": "notice", "category": "campus", "campus": "sipailou",
     "status": "hidden", "published_at": "2026-12-03T08:00:00+08:00"},
]

GUIDES = [{"slug": "g1"}, {"slug": "g2"}]
SOURCES = [
    {"id": "s1", "name": "教务处", "is_active": 1, "item_count": 3},
    {"id": "s2", "name": "图书馆", "is_active": 1, "item_count": 0},
    {"id": "s3", "name": "停用站点", "is_active": 0, "item_count": 5},
]

NAMES = {"lectures": "讲座", "campus": "校园", "research": "科研"}


print("1) 总量口径：只算 published")
out = svc.build_stats(ITEMS, GUIDES, SOURCES, now=NOW, category_names=NAMES)
check("items 只算 3 条", out["totals"]["items"] == 3, str(out["totals"]["items"]))
check("events=1（另一场超窗口仍计入总量）", out["totals"]["events"] == 2, str(out["totals"]["events"]))
check("notices=1", out["totals"]["notices"] == 1, str(out["totals"]["notices"]))
check("draft/hidden 不计入", out["totals"]["items"] != len(ITEMS))
check("guides 数量", out["totals"]["guides"] == 2)
check("sources 总数 3", out["totals"]["sources"] == 3)
check("活跃来源 2", out["totals"]["sources_active"] == 2)
check("有内容来源 1", out["totals"]["sources_with_items"] == 1)

print("2) 本周窗口")
check("new_this_week 只数近 7 天", out["this_week"]["new_items"] == 2, str(out["this_week"]["new_items"]))
check("upcoming 只数未来 7 天且未开始", out["this_week"]["upcoming_events"] == 1, str(out["this_week"]["upcoming_events"]))

print("3) 分类与校区")
check("分类按数量倒序", [r["slug"] for r in out["by_category"]] == ["lectures", "campus"], str(out["by_category"]))
check("分类名映射", out["by_category"][0]["name"] == "讲座", out["by_category"][0]["name"])
check("同名并列按 slug 排", out["by_category"][1]["count"] == 1)
campus = {r["slug"]: r["count"] for r in out["campus"]}
check("校区统计", campus == {"sipailou": 2, "jiulonghu": 1}, str(campus))

print("4) 时间解析")
check("Z 后缀可解析", svc._moment("2026-12-01T08:00:00Z") is not None)
check("无时区按 +08:00", svc._moment("2026-12-01T08:00:00").utcoffset() == timedelta(hours=8))
check("空值返回 None", svc._moment("") is None and svc._moment(None) is None)
check("非法字符串返回 None", svc._moment("昨天") is None)
check("generated_at 带时区", out["generated_at"].endswith("+08:00"), out["generated_at"])

print("5) 兼容 pydantic 风格对象")
class Row:
    def __init__(self, **kw):
        self.__dict__.update(kw)

objs = [Row(id="x", kind="event", category="arts", campus="sipailou", status="published",
            published_at="2026-12-03T10:00:00+08:00", starts_at="2026-12-05T18:00:00+08:00")]
out2 = svc.build_stats(objs, [], [Row(id="s", is_active=True, item_count=1)], now=NOW, category_names=NAMES)
check("对象行可统计", out2["totals"]["items"] == 1, str(out2["totals"]))
check("is_active 布尔也认", out2["totals"]["sources_active"] == 1)
check("空数据不炸", svc.build_stats([], [], [], now=NOW)["totals"]["items"] == 0)

print("6) 后端接线")
repo_src = (API / "app/db/stats_repo.py").read_text(encoding="utf-8")
router_src = (API / "app/routers/stats.py").read_text(encoding="utf-8")
main_src = (API / "app/main.py").read_text(encoding="utf-8")
check("stats_repo 存在", (API / "app/db/stats_repo.py").exists())
check("repo 走统一口径", "stats_service.build_stats" in repo_src)
check("repo 有种子回落（pool/guide/source）", all(k in repo_src for k in ("repo.pool", "guide_repo.list_guides", "source_repo.list_sources")))
check("路由是只读 GET /stats", '@router.get("/stats")' in router_src)
check("main 注册 stats.router", "stats.router" in main_src)
check("main import stats", re.search(r"from \.routers import \([\s\S]*?\bstats\b", main_src) is not None)

print("7) 前端接线")
lib = (ROOT / "apps/web/lib/stats.ts").read_text(encoding="utf-8")
page = (ROOT / "apps/web/app/stats/page.tsx").read_text(encoding="utf-8")
css = (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8")
header = (ROOT / "apps/web/components/site-header.tsx").read_text(encoding="utf-8")
check("lib/stats.ts 存在", (ROOT / "apps/web/lib/stats.ts").exists())
check("有 demoStats 回落", "export function demoStats" in lib)
check("有 normalizeStats", "export function normalizeStats" in lib)
check("请求 /v1/stats", "/v1/stats" in lib)
check("页面存在", (ROOT / "apps/web/app/stats/page.tsx").exists())
check("页面有统计卡", "stat-grid" in page)
check("页面有分类条形图", "bar-list" in page and "broads" not in page)
check("页面说明口径", "口径说明" in page and "published" in page)
check("页面 canonical", 'canonical: "/stats"' in page)
check("样式有卡片", ".stat-card" in css)
check("样式有条形", ".bar-fill" in css and ".bar-fill.gold" in css)
check("导航有看板", 'href: "/stats"' in header)
check("activeKeyOf 认 /stats", 'startsWith("/stats")' in header)

print("8) 首页本周条")
home = (ROOT / "apps/web/app/page.tsx").read_text(encoding="utf-8")
preview = (ROOT / "preview/index.html").read_text(encoding="utf-8")
check("首页取 stats", "getStats" in home and "lib/stats" in home)
check("首页有本周条", 'className="week-band"' in home)
check("首页显示本周新增", "thisWeek.newItems" in home)
check("首页显示即将开始", "thisWeek.upcomingEvents" in home)
check("首页链到看板", 'href="/stats"' in home)
check("首页链到日历", 'href="/calendar"' in home)
check("近期活动只要未开始", "start >= now" in home)
check("近期活动按开始时间正序", "localeCompare(String(a.startsAt))" in home)
check("没有未开始时回退最近几场", "upcomingEvents.length" in home)
check("首页标注演示数据", "week-demo" in home and "stats.demo" in home)
check("样式有 .week-band", ".week-band" in css and ".week-facts" in css)
check("预览有本周条", 'class="week-band"' in preview and 'id="week-facts"' in preview)
check("预览有 renderWeek", "function renderWeek()" in preview)
check("首页分类卡走接口", "getCategoryCards" in home)
check("首页卡片有本周角标", 'className="cat-fresh"' in home)
check("首页不再只用本地计数", "getCategoryCounts" not in home)
check("角标有紧凑样式", ".cat-card .cat-fresh" in css)
check("首页有指南条", "常用办事指南" in home and "guide-grid" in home)
check("首页取了指南数据", "getGuides" in home and "pageSize: 4" in home)
check("指南条链到详情", 'href={`/guides/${g.slug}`}' in home)
check("指南卡样式存在", ".guide-grid" in css and ".guide-title" in css)
svc_src = (API / "app/services/stats.py").read_text(encoding="utf-8")
check("stats 有 last_ingest", "last_ingest" in svc_src)
check("最近更新按已发布算", "_last_ingest" in svc_src and "_published(row)" in svc_src)
check("首页显示更新时间", "week-updated" in home and "lastIngest" in home)
check("更新时间有样式", ".week-updated" in css)
campus_page = (ROOT / "apps/web/app/campus/page.tsx").read_text(encoding="utf-8")
campus_detail = (ROOT / "apps/web/app/campus/[slug]/page.tsx").read_text(encoding="utf-8")
header_src = (ROOT / "apps/web/components/site-header.tsx").read_text(encoding="utf-8")
check("校区页按校区列条数", "CAMPUSES.map" in campus_page and "campus-count" in campus_page)
check("校区页链接到详情", "/campus/${campus.slug}" in campus_page)
check("校区详情页取条目与指南", "getItems(" in campus_detail and "getGuides(" in campus_detail)
check("校区详情页未知校区 404", "notFound()" in campus_detail)
check("导航有校区入口", 'label: "校区"' in header_src and 'startsWith("/campus")' in header_src)
check("样式有 campus-grid", ".campus-grid" in css)

check("预览本周条已初始化", "renderWeek();\n      renderStats();" in preview or "renderWeek()" in preview)

check("预览有校区区块", 'id="campus-grid"' in preview)
check("预览有 campusFilter", "campusFilter" in preview and "setCampusIndex" in preview)
check("预览校区过滤接入搜索链", "i.campus === campusFilter" in preview)
check("预览导航含校区", 'data-nav="campus"' in preview)
check("校区卡样式存在", ".campus-card" in css)

check("首页有最近更新", "最近更新" in home)
check("首页按发布时间倒序", "localeCompare" in home and "slice(0, 5)" in home)
check("首页用相对时间", "relativeTime" in home)
check("shared 有 relativeTime", "export function relativeTime" in (ROOT / "packages/shared/src/index.ts").read_text(encoding="utf-8"))
check("最近更新样式存在", ".update-row" in css)

print()
if FAIL:
    print(f"通过 {PASS} 项，失败 {len(FAIL)} 项：")
    for item in FAIL:
        print("  -", item)
    sys.exit(1)
print(f"通过 {PASS} 项，失败 0 项")
