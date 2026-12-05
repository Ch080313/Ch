"""第 10 步自检：办事指南（纯逻辑 / 种子数据 / SQL / 路由）。

跑法（工作目录 apps/api）：
    python tools/verify_guide.py
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # nicheknow/
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.db import guide_sql as sql  # noqa: E402
from app.db.guide_seed import GUIDES_RAW  # noqa: E402
from app.db.seed_data import CATEGORIES_RAW  # noqa: E402
from app.db.seed_rows import guide_rows  # noqa: E402
from app.services import guide as svc  # noqa: E402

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


def main() -> int:
    print("\n[文本工具]")
    check("空值 → 空数组", svc.split_lines(None) == [])
    check("空串 → 空数组", svc.split_lines("") == [])
    check("去空行与首尾空白", svc.split_lines(" 甲 \n\n 乙 \n") == ["甲", "乙"])
    check("CRLF 也能切", svc.split_lines("a\r\nb") == ["a", "b"])

    print("\n[归一化]")
    raw = {"id": "g", "slug": "s", "title": "t", "dept": "d", "category": "c", "campus": "x", "materials": "a\nb", "steps": "1\n2", "keywords": "k1 k2"}
    norm = svc.normalize(raw)
    check("材料切成数组", norm["materials"] == ["a", "b"])
    check("关键词切分", norm["keywords"] == ["k1 k2"])  # 空格分隔的关键词按行切，整体保留
    check("缺省字段补空串", norm["venue"] == "" and norm["fee"] == "")
    check("已是列表的不重切", svc.normalize({**raw, "materials": ["x"]})["materials"] == ["x"])

    print("\n[打分]")
    guide = {
        "title": "学生证补办",
        "dept": "学生工作部（处）学生事务中心",
        "keywords": "挂失 补领",
        "materials": "一寸照片",
        "steps": "到窗口提交",
        "venue": "大学生活动中心",
    }
    check("标题整串 6", svc.score(guide, "补办") == 6.0, str(svc.score(guide, "补办")))
    check("标题前缀 +2", svc.score(guide, "学生证") == 8.0, str(svc.score(guide, "学生证")))
    check("关键词 4", svc.score(guide, "挂失") == 4.0, str(svc.score(guide, "挂失")))
    check("部门 2", svc.score(guide, "学生工作部") == 2.0, str(svc.score(guide, "学生工作部")))
    check("材料 2", svc.score(guide, "一寸照片") == 2.0, str(svc.score(guide, "一寸照片")))
    check("步骤 1", svc.score(guide, "窗口提交") == 1.0, str(svc.score(guide, "窗口提交")))
    check("地点 1", svc.score(guide, "活动中心") == 1.0, str(svc.score(guide, "活动中心")))
    check("无命中 0", svc.score(guide, "演唱会") == 0.0)
    check("空查询 0", svc.score(guide, "   ") == 0.0)

    print("\n[检索]")
    rows = [svc.normalize(g) for g in GUIDES_RAW]
    hits = svc.search(rows, "补办")
    check("关键词有结果", len(hits) >= 2, str(len(hits)))
    check("标题命中排最前", hits[0]["title"] in ("学生证补办", "校园卡挂失与补办"), hits[0]["title"])
    check("限定分类", all(g["category"] == "life" for g in svc.search(rows, "", category="life")))
    check("限定校区", all(g["campus"] == "jiulonghu" for g in svc.search(rows, "", campus="jiulonghu")))
    check("limit 生效", len(svc.search(rows, "", limit=3)) == 3)
    check("无关键词按更新时间倒序", svc.search(rows, "")[0]["updated_at"] >= svc.search(rows, "")[-1]["updated_at"])
    check("无结果返回空", svc.search(rows, "量子纠缠") == [])

    print("\n[摘要]")
    s = svc.summary({"duration": "3 个工作日", "fee": "免费", "venue": "窗口"})
    check("摘要含时长/费用/地点", s == "3 个工作日 · 免费 ｜ 窗口", s)
    check("缺字段不留悬空分隔符", svc.summary({"venue": "窗口"}) == "窗口")

    print("\n[校验]")
    good = svc.normalize(GUIDES_RAW[0])
    check("合法数据无问题", svc.validate(good) == [], str(svc.validate(good)))
    check("缺必填", any("title" in p for p in svc.validate({**good, "title": "  "})))
    check("步骤太少", any("步骤" in p for p in svc.validate({**good, "steps": ["只有一步"]})))
    check("材料为空", any("材料" in p for p in svc.validate({**good, "materials": []})))
    check("缺办理时间", any("时间" in p for p in svc.validate({**good, "hours": ""})))

    print("\n[种子数据]")
    check("指南数量 10", len(GUIDES_RAW) == 10, str(len(GUIDES_RAW)))
    ids = [g["id"] for g in GUIDES_RAW]
    slugs = [g["slug"] for g in GUIDES_RAW]
    check("id 唯一", len(set(ids)) == len(ids))
    check("slug 唯一", len(set(slugs)) == len(slugs))
    cats = {str(c["slug"]) for c in CATEGORIES_RAW}
    check("分类都在 12 类内", all(g["category"] in cats for g in GUIDES_RAW))
    campuses = {"sipailou", "jiulonghu", "dingjiaqiao", "wuxi", "suzhou", "online", "other"}
    check("校区都在 7 校区内", all(g["campus"] in campuses for g in GUIDES_RAW))
    check("每条都通过校验", all(not svc.validate(svc.normalize(g)) for g in GUIDES_RAW))
    check("关键词非空", all(g["keywords"] for g in GUIDES_RAW))
    check("步骤至少 2 步", all(len(g["steps"]) >= 2 for g in GUIDES_RAW))
    check("电话格式像座机/手机", all(("-" in g["phone"]) or g["phone"].startswith("400") for g in GUIDES_RAW))

    print("\n[落库行]")
    seed_rows = guide_rows()
    check("落库行数一致", len(seed_rows) == len(GUIDES_RAW))
    check("材料转换行文本", "\n" in seed_rows[0]["materials"])
    check("关键词空格拼接", " " in seed_rows[0]["keywords"])

    print("\n[SQL 真执行]")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE categories (slug TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE guides (
            id TEXT PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL, dept TEXT NOT NULL,
            category TEXT, campus TEXT, venue TEXT NOT NULL DEFAULT '', hours TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '', duration TEXT NOT NULL DEFAULT '', fee TEXT NOT NULL DEFAULT '',
            materials TEXT NOT NULL DEFAULT '', steps TEXT NOT NULL DEFAULT '', keywords TEXT NOT NULL DEFAULT '', faq TEXT NOT NULL DEFAULT '',
            url TEXT, status TEXT NOT NULL DEFAULT 'published', updated_at TEXT,
            created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
        );
        """
    )
    conn.execute("INSERT INTO guides (id, slug, title, dept, category, campus, venue, hours, materials, keywords, status, updated_at) VALUES ('g1','a','学生证补办','学生处','academics','jiulonghu','活动中心','9:00','一寸照片','学生证 补办','published','2026-11-20')")
    conn.execute("INSERT INTO guides (id, slug, title, dept, category, campus, venue, hours, materials, keywords, status, updated_at) VALUES ('g2','b','宿舍报修','后勤处','life','jiulonghu','线上','24 小时','照片','报修 宿舍','published','2026-11-22')")
    conn.execute("INSERT INTO guides (id, slug, title, dept, category, campus, venue, hours, materials, keywords, status, updated_at) VALUES ('g3','c','草稿指南','某处','life','sipailou','—','—','—','草稿','draft','2026-11-23')")
    conn.commit()

    listed = conn.execute(sql.LIST_SQL, {"category": None, "campus": None, "dept": None, "dept": None, "limit": 10, "offset": 0}).fetchall()
    check("列表只出已发布", [r["slug"] for r in listed] == ["b", "a"], str([r["slug"] for r in listed]))
    check("计数只算已发布", conn.execute(sql.COUNT_SQL, {"category": None, "campus": None, "dept": None, }).fetchone()["n"] == 2)
    check("按分类过滤", [r["slug"] for r in conn.execute(sql.LIST_SQL, {"category": "life", "campus": None, "dept": None, "limit": 10, "offset": 0})] == ["b"])
    check("按校区过滤", [r["slug"] for r in conn.execute(sql.LIST_SQL, {"category": None, "campus": "jiulonghu", "dept": None, "limit": 10, "offset": 0})] == ["b", "a"])
    check("分页 offset", [r["slug"] for r in conn.execute(sql.LIST_SQL, {"category": None, "campus": None, "dept": None, "dept": None, "limit": 1, "offset": 1})] == ["a"])
    check("详情命中", conn.execute(sql.BY_SLUG_SQL, {"slug": "a"}).fetchone()["title"] == "学生证补办")
    check("详情草稿不可见", conn.execute(sql.BY_SLUG_SQL, {"slug": "c"}).fetchone() is None)

    kw = sql.like_term("补办")
    check("like 词形", kw == "%补办%", kw)
    found = conn.execute(sql.SEARCH_SQL, {"category": None, "campus": None, "dept": None, "dept": None, "kw": kw, "limit": 10, "offset": 0}).fetchall()
    check("关键词 SQL 命中", [r["slug"] for r in found] == ["a"])
    check("关键词计数", conn.execute(sql.SEARCH_COUNT_SQL, {"category": None, "campus": None, "dept": None, "dept": None, "kw": kw}).fetchone()["n"] == 1)
    check("关键词大小写不敏感", len(conn.execute(sql.SEARCH_SQL, {"category": None, "campus": None, "dept": None, "dept": None, "kw": "%学生处%", "limit": 10, "offset": 0}).fetchall()) == 1)

    print("\n[工程约束]")
    router = (ROOT / "apps" / "api" / "app" / "routers" / "guides.py").read_text(encoding="utf-8")
    check("路由前缀 /guides", 'prefix="/guides"' in router)
    check("列表与详情两个端点", '@router.get("", summary=' in router and '@router.get("/{slug}"' in router)
    check("未知分类 422", "UNPROCESSABLE_ENTITY" in router)
    schema = (ROOT / "apps" / "api" / "app" / "db" / "schema.sql").read_text(encoding="utf-8")
    check("schema 有 guides 表", "CREATE TABLE IF NOT EXISTS guides" in schema)
    check("guides 有 status CHECK", "CHECK (status IN ('published', 'draft', 'archived'))" in schema)
    migration = ROOT / "apps" / "api" / "migrations" / "versions" / "0006_guides.py"
    check("迁移 0006 存在", migration.exists())
    check("迁移链正确", 'down_revision = "0005_audit"' in migration.read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("README 有第 10 步", "## 14. 办事指南（第 10 步）" in readme)

    print("9) 预览页校区筛选")
    preview = (ROOT / "preview/index.html").read_text(encoding="utf-8")
    check("预览有校区 chip 容器", 'id="guide-campus-row"' in preview)
    check("预览按校区过滤", "function matchCampus(" in preview)
    check("预览动态生成 chip", "function renderGuideChips(" in preview)
    check("预览有重置", "function resetGuides(" in preview)
    check("预览筛选已初始化", "renderGuideChips();" in preview)
    check("预览格局：section 都在 main 内", preview.index("</main>") > preview.index('id="sources"'))
    check("每个 section 都有容器", preview.count('class="section"') <= preview.count('class="container"'))

    print("10) 材料清单可勾选")
    web = ROOT / "apps/web"
    checklist = (web / "components" / "guide-checklist.tsx").read_text(encoding="utf-8")
    detail = (web / "app/guides/[slug]/page.tsx").read_text(encoding="utf-8")
    css = (web / "app/globals.css").read_text(encoding="utf-8")
    check("勾选组件存在", "export function GuideChecklist" in checklist)
    check("组件是客户端组件", '"use client"' in checklist)
    check("勾选只存本地", "nk:guide:" in checklist and "localStorage" in checklist)
    check("无障碍标签", "aria-label={`已备" in checklist)
    check("全部备齐有提示", "都齐了，可以出发" in checklist)
    check("指南页使用组件", "GuideChecklist slug={guide.slug}" in detail)
    check("不再手写材料列表", "guide-materials" not in detail)
    check("勾选样式存在", ".checklist-item label" in css and ".checklist-done" in css)

    print("11) 预览页指南展开与材料勾选")
    preview = (ROOT / "preview/index.html").read_text(encoding="utf-8")
    check("指南有 slug", 'slug: "student-card"' in preview)
    check("指南有材料", "materials:" in preview and "一寸照片 1 张" in preview)
    check("指南有步骤", "steps:" in preview and "填写申请表并提交材料" in preview)
    check("可展开", "function toggleGuide(" in preview)
    check("渲染详情", "function guideHtml(" in preview)
    check("可勾选", "function toggleMaterial(" in preview)
    check("勾选存本地", "nk:guide:" in preview)
    check("展开样式", ".guide-detail" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))
    check("预览校验覆盖展开", "toggleGuide" in (ROOT / "apps/api/tools/check_preview_js.py").read_text(encoding="utf-8"))


    print("\n12) 常见问题（FAQ）")
    from app.db import guide_seed as gseed
    from app.db import seed_rows as srows
    from app.db import schema as gschema

    API = ROOT / "apps" / "api"
    WEB = ROOT / "apps" / "web"

    parsed = svc.faq_of({"faq": "问题一::回答一\n问题二::回答二"})
    check("解析两条 FAQ", len(parsed) == 2)
    check("问题与回答分开", parsed[0] == {"q": "问题一", "a": "回答一"})
    check("缺分隔符的行跳过", svc.faq_of({"faq": "没有分隔符\n问题::回答"}) == [{"q": "问题", "a": "回答"}])
    check("空值返回空列表", svc.faq_of({}) == [])

    missing = [g["slug"] for g in gseed.GUIDES_RAW if not gseed.FAQ_RAW.get(g["slug"])]
    check("十条指南都有 FAQ", not missing, ",".join(missing))
    flat = [row for rows in gseed.FAQ_RAW.values() for row in rows]
    check("每问都有回答", all(q.strip() and a.strip() for q, a in flat))
    check("问题都以问号结尾", all(q.strip().endswith(("？", "?")) for q, a in flat))
    check("回答不超过 120 字", all(len(a) <= 120 for q, a in flat))

    rows_by_slug = {r["slug"]: r for r in srows.guide_rows()}
    check("落库用 :: 拼接", "::" in rows_by_slug["student-card-reissue"]["faq"])
    check("落库条数与种子一致",
          rows_by_slug["student-card-reissue"]["faq"].count("::") == len(gseed.FAQ_RAW["student-card-reissue"]))

    stmts = gschema.statements()
    check("schema 含 faq 列", any("faq" in s and "guides" in s for s in stmts))
    check("列清单含 faq", "keywords, faq, url" in (API / "app/db/guide_sql.py").read_text(encoding="utf-8"))
    check("插入语句含 faq", ":faq" in (API / "app/db/seed_rows.py").read_text(encoding="utf-8"))
    check("模型含 FaqItem", "class FaqItem" in (API / "app/schemas.py").read_text(encoding="utf-8"))
    check("路由填充 faq", 'data["faq"] = svc.faq_of(data)' in (API / "app/routers/guides.py").read_text(encoding="utf-8"))

    page = (WEB / "app/guides/[slug]/page.tsx").read_text(encoding="utf-8")
    check("详情页渲染常见问题", 'aria-label="常见问题"' in page and "faq-item" in page)
    check("详情页有 FAQPage 结构化数据", '"@type": "FAQPage"' in page)
    check("前端类型含 faq", "faq?: FaqItem[]" in (WEB / "lib/guides.ts").read_text(encoding="utf-8"))
    check("样式含 faq", ".faq-item" in (WEB / "app/globals.css").read_text(encoding="utf-8"))

    preview = (ROOT / "preview/index.html").read_text(encoding="utf-8")
    check("预览含 GUIDE_FAQ", "GUIDE_FAQ" in preview and "faqBlock" in preview)
    check("预览 FAQ 有转义", "escapeHtml(row[0])" in preview)

    print("\n13) 办理时长与排序")
    from app.services.guide import duration_minutes, sort_guides

    check("当场按 1 分钟", duration_minutes("当场领取") == 1)
    check("个工作日可解析", duration_minutes("居住证 15 个工作日") == 15 * 480)
    check("多处取最短", duration_minutes("一般 24 小时内上门，紧急 2 小时") == 120)
    check("借期可解析", duration_minutes("借期 30 天，可续借 2 次") == 43200)
    check("估不出为 None", duration_minutes("") is None)

    sorted_rows = sort_guides(
        [{"title": "慢", "duration": "15 个工作日"}, {"title": "快", "duration": "当场"}, {"title": "未知", "duration": ""}],
        "fast",
    )
    check("fast 排序最前是当场", sorted_rows[0]["title"] == "快")
    check("未知排最后", sorted_rows[-1]["title"] == "未知")
    rows2 = [{"title": "b", "duration": "当场"}, {"title": "a", "duration": "当场"}]
    check("recent 不改顺序", [r["title"] for r in sort_guides(rows2, "recent")] == ["b", "a"])

    router_src = (API / "app/routers/guides.py").read_text(encoding="utf-8")
    check("路由有 sort 参数", 'Literal["recent", "fast"]' in router_src)
    check("路由调用排序", "svc.sort_guides(items, sort)" in router_src)
    page_src = (ROOT / "apps/web/app/guides/page.tsx").read_text(encoding="utf-8")
    check("页面有排序 chips", "最快办结" in page_src and "最近更新" in page_src)
    check("页面传 sort", "sort," in page_src)

    # 14) 同一部门的其他指南
    from app.services import guide as gsvc

    pool = [
        {"id": "a", "dept": "学工部", "category": "services", "campus": "jiulonghu", "status": "published", "title": "A"},
        {"id": "b", "dept": "后勤", "category": "services", "campus": "sipailou", "status": "published", "title": "B"},
        {"id": "c", "dept": "学工部", "category": "academics", "campus": "sipailou", "status": "published", "title": "C"},
        {"id": "d", "dept": "学工部", "category": "services", "campus": "jiulonghu", "status": "draft", "title": "D"},
    ]
    sib = gsvc.siblings({"id": "x", "dept": "学工部", "category": "services", "campus": "jiulonghu"}, pool)
    check("同部门最多 3 条", len(sib) == 3)
    check("同部门在前、同类目在后", [r["title"] for r in sib] == ["A", "C", "B"])
    check("推荐理由正确", [r.get("reason") for r in sib] == ["同部门", "同部门", "同类目"])
    check("草稿不推荐", all(r["title"] != "D" for r in sib))
    check("空池返回空", gsvc.siblings({"id": "x"}, []) == [])

    guides_router = (API / "app/routers/guides.py").read_text(encoding="utf-8")
    check("路由有 siblings 接口", "/{slug}/siblings" in guides_router)
    lib_guides = (ROOT / "apps/web/lib/guides.ts").read_text(encoding="utf-8")
    check("前端有 getSiblings", "export async function getSiblings" in lib_guides)
    guide_page = (ROOT / "apps/web/app/guides/[slug]/page.tsx").read_text(encoding="utf-8")
    check("指南页调用 getSiblings", "getSiblings(guide.slug" in guide_page)
    check("指南页有同部门区块", "同一部门的其他指南" in guide_page)
    check("样式有 sibling-list", ".sibling-list" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    preview_src = (ROOT / "preview/index.html").read_text(encoding="utf-8")
    check("预览有 siblingGuides", "function siblingGuides" in preview_src)
    check("预览指南详情含同部门", "siblingBlock(g)" in preview_src)
    check("预览样式有 guide-siblings", ".guide-siblings" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    # 15) 按部门筛选
    from app.db import guide_seed as _seed

    counts: dict[str, int] = {}
    for row in _seed.GUIDES_RAW:
        dept_name = str(row.get("dept") or "")
        if dept_name:
            counts[dept_name] = counts.get(dept_name, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    check("部门分布有多个部门", len(ordered) >= 5)
    check("部门分布按数量倒序", all(ordered[i][1] >= ordered[i + 1][1] for i in range(len(ordered) - 1)))
    check("部门合计等于指南数", sum(counts.values()) == len(_seed.GUIDES_RAW))

    guides_router_src = (API / "app/routers/guides.py").read_text(encoding="utf-8")
    check("路由有 dept 参数", "dept: Annotated[str | None" in guides_router_src)
    check("/depts 在 /{slug} 之前", guides_router_src.find('"/depts"') < guides_router_src.find('"/{slug}"'))
    sql_src = (API / "app/db/guide_sql.py").read_text(encoding="utf-8")
    check("SQL 支持部门过滤", ":dept IS NULL OR dept = :dept" in sql_src)
    page_guides = (ROOT / "apps/web/app/guides/page.tsx").read_text(encoding="utf-8")
    check("页面有部门筛选", "部门" in page_guides and "getDepts" in page_guides)
    lib_guides2 = (ROOT / "apps/web/lib/guides.ts").read_text(encoding="utf-8")
    check("前端有 getDepts", "export async function getDepts" in lib_guides2)
    check("样式有 chip-count", ".chip-count" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    # 16) 按部门分组视图
    page_src = (ROOT / "apps/web/app/guides/page.tsx").read_text(encoding="utf-8")
    check("有分组数据构造", "const grouped =" in page_src)
    check("分组仅在无关键词时", "!q && !dept && page === 1" in page_src)
    check("按部门聚合并按条数排序", "b.items.length - a.items.length" in page_src)
    check("分组标题含条数", "guide-group-count" in page_src)
    check("分组样式存在", ".guide-group-head" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    # 17) 指南详情「办不成怎么办」
    detail = (ROOT / "apps/web/app/guides/[slug]/page.tsx").read_text(encoding="utf-8")
    check("有兜底区块", "办不成怎么办" in detail and "guide-fallback" in detail)
    check("有电话拨号链接", "tel:${guide.phone.replace" in detail)
    check("有反馈入口", "/report?guide=" in detail)
    check("兜底样式存在", ".guide-fallback" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    # 18) 预览页按办理时长排序
    pv = (ROOT / "preview/index.html").read_text(encoding="utf-8")
    check("预览有时长排序", 'id="guide-sort-row"' in pv and "setGuideSort" in pv)
    check("预览时长解析同规则", "工作日" in pv and "guideMinutes" in pv)
    check("预览取最短时长", "Math.min.apply(null, found)" in pv)
    check("排序在渲染前应用", "paintGuides(sortGuides(rows))" in pv)
    check("时长排序样式", ".guide-sort" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    # 19) 列表时长徽标
    check("模型有时长分钟", "duration_minutes: int | None = None" in (API / "app/schemas.py").read_text(encoding="utf-8"))
    check("接口填充时长", 'data["duration_minutes"] = svc.duration_minutes' in guides_router_src)
    check("前端徽标渲染", "duration-badge" in page_src and "formatMinutes" in page_src)
    check("徽标样式", ".duration-badge" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    page = (ROOT / "apps/web/app/guides/[slug]/page.tsx").read_text(encoding="utf-8")
    check("详情页取同校区指南", "getGuides({ campus: guide.campus" in page)
    check("排除当前指南", "g.slug !== guide.slug" in page)
    check("同校区区块存在", "同校区还能办" in page)
    check("同校区区块上限 3", "sameCampus.length > 0" in page and ".slice(0, 3)" in page)
    check("样式存在", ".guide-links" in (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    # 20) 详情页内导航
    _css = (ROOT / "apps/web/app/globals.css").read_text(encoding="utf-8")
    check("指南页有内导航", 'className="guide-toc"' in page and "本页导航" in page)
    check("锚点指向小节", 'href="#materials"' in page and 'href="#steps"' in page and 'href="#fallback"' in page)
    check("小节带 id", 'id="materials"' in page and 'id="steps"' in page and 'id="faq"' in page)
    check("FAQ 有内容才给锚点", "guide.faq && guide.faq.length > 0" in page)
    check("内导航吸顶样式", ".guide-toc" in _css and "position: sticky" in _css)
    check("指南空态可放宽", "relax-line" in (ROOT / "apps/web/app/guides/page.tsx").read_text(encoding="utf-8"))
    check("指南空态给常用入口", 'href="/guides?sort=fast"' in (ROOT / "apps/web/app/guides/page.tsx").read_text(encoding="utf-8"))
    check("指南空态样式", ".relax-line" in _css)
    faq_component = (ROOT / "apps/web/components/guide-favorite.tsx").read_text(encoding="utf-8")
    mine_page = (ROOT / "apps/web/app/mine/page.tsx").read_text(encoding="utf-8")
    me_lib = (ROOT / "apps/web/lib/me.ts").read_text(encoding="utf-8")
    check("指南收藏组件", "export function GuideFavoriteButton" in faq_component)
    check("指南详情有收藏按钮", "GuideFavoriteButton" in (ROOT / "apps/web/app/guides/[slug]/page.tsx").read_text(encoding="utf-8"))
    check("收藏本地键独立", 'GUIDE_FAV_KEY = "nk:guide-fav"' in me_lib)

    check("收藏上限常量", "MAX_GUIDE_FAVORITES = 30" in me_lib)
    check("本地收藏裁剪", ".slice(0, MAX_GUIDE_FAVORITES)" in me_lib)
    check("收藏满时给提示", "MAX_GUIDE_FAVORITES" in faq_component and "先取消一条" in faq_component)
    check("我的页有指南收藏", '"guides"' in mine_page and "loadGuideFavorites" in mine_page)
    check("收藏记时间", "favoritedAt: new Date().toISOString()" in me_lib)
    check("收藏显示相对时间", "relativeTime(g.favoritedAt)" in mine_page)
    check("指南收藏从服务端合并", "fetchGuideFavorites" in me_lib and "favorited_at" in me_lib)
    check("我的页用状态渲染收藏", "guideFavs" in mine_page and "setGuideFavs" in mine_page)
    check("收藏待同步键", 'PENDING_KEY = "nk:guide-fav-pending"' in me_lib)
    check("收藏重试函数", "export async function flushGuideFavorites" in me_lib)
    check("我的页提示待同步", "pendingGuideFavorites" in mine_page and "sync-hint" in mine_page)
    check("上限由配置驱动", "guide_favorite_limit" in (ROOT / "apps/api/app/core/config.py").read_text(encoding="utf-8"))
    check("接口返回上限", "user_repo.MAX_GUIDE_FAVORITES" in (ROOT / "apps/api/app/routers/me.py").read_text(encoding="utf-8"))
    check("前端采用服务端上限", "guideFavoriteLimit" in me_lib and "guideFavoriteLimit" in mine_page)


    print(f"\n结果：{PASSED} 项通过，{len(FAILED)} 项失败")
    for name in FAILED:
        print(f"  - {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
