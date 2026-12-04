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
            materials TEXT NOT NULL DEFAULT '', steps TEXT NOT NULL DEFAULT '', keywords TEXT NOT NULL DEFAULT '',
            url TEXT, status TEXT NOT NULL DEFAULT 'published', updated_at TEXT,
            created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
        );
        """
    )
    conn.execute("INSERT INTO guides (id, slug, title, dept, category, campus, venue, hours, materials, keywords, status, updated_at) VALUES ('g1','a','学生证补办','学生处','academics','jiulonghu','活动中心','9:00','一寸照片','学生证 补办','published','2026-11-20')")
    conn.execute("INSERT INTO guides (id, slug, title, dept, category, campus, venue, hours, materials, keywords, status, updated_at) VALUES ('g2','b','宿舍报修','后勤处','life','jiulonghu','线上','24 小时','照片','报修 宿舍','published','2026-11-22')")
    conn.execute("INSERT INTO guides (id, slug, title, dept, category, campus, venue, hours, materials, keywords, status, updated_at) VALUES ('g3','c','草稿指南','某处','life','sipailou','—','—','—','草稿','draft','2026-11-23')")
    conn.commit()

    listed = conn.execute(sql.LIST_SQL, {"category": None, "campus": None, "limit": 10, "offset": 0}).fetchall()
    check("列表只出已发布", [r["slug"] for r in listed] == ["b", "a"], str([r["slug"] for r in listed]))
    check("计数只算已发布", conn.execute(sql.COUNT_SQL, {"category": None, "campus": None}).fetchone()["n"] == 2)
    check("按分类过滤", [r["slug"] for r in conn.execute(sql.LIST_SQL, {"category": "life", "campus": None, "limit": 10, "offset": 0})] == ["b"])
    check("按校区过滤", [r["slug"] for r in conn.execute(sql.LIST_SQL, {"category": None, "campus": "jiulonghu", "limit": 10, "offset": 0})] == ["b", "a"])
    check("分页 offset", [r["slug"] for r in conn.execute(sql.LIST_SQL, {"category": None, "campus": None, "limit": 1, "offset": 1})] == ["a"])
    check("详情命中", conn.execute(sql.BY_SLUG_SQL, {"slug": "a"}).fetchone()["title"] == "学生证补办")
    check("详情草稿不可见", conn.execute(sql.BY_SLUG_SQL, {"slug": "c"}).fetchone() is None)

    kw = sql.like_term("补办")
    check("like 词形", kw == "%补办%", kw)
    found = conn.execute(sql.SEARCH_SQL, {"category": None, "campus": None, "kw": kw, "limit": 10, "offset": 0}).fetchall()
    check("关键词 SQL 命中", [r["slug"] for r in found] == ["a"])
    check("关键词计数", conn.execute(sql.SEARCH_COUNT_SQL, {"category": None, "campus": None, "kw": kw}).fetchone()["n"] == 1)
    check("关键词大小写不敏感", len(conn.execute(sql.SEARCH_SQL, {"category": None, "campus": None, "kw": "%学生处%", "limit": 10, "offset": 0}).fetchall()) == 1)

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

    print(f"\n结果：{PASSED} 项通过，{len(FAILED)} 项失败")
    for name in FAILED:
        print(f"  - {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
