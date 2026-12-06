"""个人向数据（收藏 / 订阅 / 举报）离线自检。

本机没有 SQLAlchemy / FastAPI / 网络，但 `app/db/user_sql.py` 与
`app/db/user_memory.py` 都是纯标准库，所以可以：

1. 用 sqlite3 真跑一遍 `user_sql.py` 的语句（建表 + 种子 + 幂等 + 外键 + 删除）；
2. 直接验证演示模式的内存回落实现。

用法：python apps/api/tools/verify_user.py
"""

from __future__ import annotations

import sqlite3
import sys
import pathlib
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

from app.db import seed_rows, user_memory  # noqa: E402
from app.db import user_sql as usql  # noqa: E402

SCHEMA_PATH = API_DIR / "app" / "db" / "schema.sql"

PASS = 0
FAIL = 0


def check(label: str, actual: object, expected: object) -> None:
    global PASS, FAIL
    if actual == expected:
        PASS += 1
        print(f"  ok   {label}: {actual!r}")
    else:
        FAIL += 1
        print(f"  FAIL {label}: 期望 {expected!r}，实际 {actual!r}")


def rows(conn: sqlite3.Connection, statement: tuple[str, dict[str, object]]) -> list[sqlite3.Row]:
    query, params = statement
    return conn.execute(query, params).fetchall()


def one(conn: sqlite3.Connection, statement: tuple[str, dict[str, object]]) -> object:
    found = rows(conn, statement)
    return found[0][0] if found else None


def build_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.commit()
    conn.execute("PRAGMA foreign_keys = ON")
    conn.commit()
    statements = [
        chunk.strip()
        for chunk in "\n".join(
            line
            for line in SCHEMA_PATH.read_text(encoding="utf-8").splitlines()
            if not line.strip().startswith("--")
        ).split(";")
        if chunk.strip()
    ]
    for statement in statements:
        conn.execute(statement)
    for _, insert_sql, rows_fn in seed_rows.SEED_PLAN:
        conn.executemany(insert_sql, rows_fn())
    conn.commit()
    return conn


def main() -> int:
    now = "2026-12-03T10:00:00+08:00"
    conn = build_db()
    user_id = "u-0123456789abcdef"

    print("1) 访客身份：按 id 幂等建用户")
    conn.execute(*usql.upsert_user(user_id, "client-abc-001", now))
    conn.execute(*usql.upsert_user(user_id, "client-abc-001", "2026-12-03T11:00:00+08:00"))
    conn.commit()
    check("用户数", one(conn, ("SELECT COUNT(*) FROM users", {})), 1)
    check("created_at 不被覆盖", one(conn, ("SELECT created_at FROM users", {})), now)
    check("按 client_id 取回", one(conn, usql.get_user_by_client("client-abc-001")), user_id)

    print("2) 收藏：幂等新增 / 列表 / 取消")
    conn.execute(*usql.add_favorite(user_id, "evt-1001", now))
    conn.execute(*usql.add_favorite(user_id, "evt-1001", now))
    conn.commit()
    check("重复收藏只留一条", one(conn, ("SELECT COUNT(*) FROM favorites", {})), 1)
    fav = rows(conn, usql.list_favorites(user_id))
    check("收藏列表条数", len(fav), 1)
    check("收藏带出条目 id", fav[0]["id"], "evt-1001")
    check("收藏带出条目标题", bool(fav[0]["title"]), True)
    check("收藏带出收藏时间", fav[0]["favorited_at"], now)
    check("单条收藏状态", bool(rows(conn, usql.get_favorite(user_id, "evt-1001"))), True)
    conn.execute(*usql.remove_favorite(user_id, "evt-1001"))
    conn.commit()
    check("取消后列表为空", len(rows(conn, usql.list_favorites(user_id))), 0)

    print("3) 收藏：不存在的条目被外键拒绝")
    try:
        conn.execute(*usql.add_favorite(user_id, "no-such-item", now))
        conn.commit()
        check("外键拒绝", "未抛异常", "IntegrityError")
    except sqlite3.IntegrityError:
        check("外键拒绝", "IntegrityError", "IntegrityError")
        conn.rollback()

    print("4) 订阅：新增 / 列表 / 删除")
    conn.execute(
        *usql.insert_subscription(
            "sub-0001", user_id, category="lectures", campus=None, keyword=None, frequency="daily", now=now
        )
    )
    conn.commit()
    subs = rows(conn, usql.list_subscriptions(user_id))
    check("订阅条数", len(subs), 1)
    check("订阅分类", subs[0]["category"], "lectures")
    check("订阅默认开启", subs[0]["is_active"], 1)
    try:
        conn.execute(
            *usql.insert_subscription(
                "sub-0001",
                user_id,
                category="careers",
                campus=None,
                keyword=None,
                frequency="daily",
                now=now,
            )
        )
        conn.commit()
        check("主键唯一", "未抛异常", "IntegrityError")
    except sqlite3.IntegrityError:
        check("主键唯一", "IntegrityError", "IntegrityError")
        conn.rollback()
    conn.execute(*usql.delete_subscription(user_id, "sub-0001"))
    conn.commit()
    check("删除后为空", len(rows(conn, usql.list_subscriptions(user_id))), 0)
    check("删除不存在的订阅", conn.execute(*usql.delete_subscription(user_id, "sub-9999")).rowcount, 0)

    print("5) 举报：提交 / 我的举报 / 原因校验")
    conn.execute(
        *usql.insert_report(
            "rep-0001",
            "evt-1001",
            client_id="client-abc-001",
            user_id=user_id,
            reason="expired",
            detail="活动已结束但未下架",
            contact="student@seu.edu.cn",
            now=now,
        )
    )
    conn.commit()
    mine = rows(conn, usql.list_reports("client-abc-001"))
    check("举报条数", len(mine), 1)
    check("举报状态", mine[0]["status"], "open")
    check("举报原因", mine[0]["reason"], "expired")
    check("其他访客看不到", len(rows(conn, usql.list_reports("client-other-002"))), 0)
    try:
        conn.execute(
            *usql.insert_report(
                "rep-0002",
                "evt-1001",
                client_id="client-abc-001",
                user_id=user_id,
                reason="spam",
                detail="",
                contact=None,
                now=now,
            )
        )
        conn.commit()
        check("非法原因被拒绝", "未抛异常", "IntegrityError")
    except sqlite3.IntegrityError:
        check("非法原因被拒绝", "IntegrityError", "IntegrityError")
        conn.rollback()

    print("6) 办事指南收藏")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS guides (slug TEXT PRIMARY KEY, title TEXT, dept TEXT, category TEXT,"
        " campus TEXT, duration TEXT, fee TEXT, status TEXT DEFAULT 'published')"
    )
    conn.execute(
        "INSERT OR IGNORE INTO guides (slug, title, dept, category, campus, duration, fee)"
        " VALUES ('dorm-repair', '宿舍报修', '后勤保障部', 'services', 'jiulonghu', '1 个工作日', '免费')"
    )
    schema = (pathlib.Path(__file__).resolve().parents[1] / "app/db/schema.sql").read_text(
        encoding="utf-8"
    )
    check("schema 含指南收藏表", "guide_favorites" in schema, True)
    check("指南收藏外键", "REFERENCES users(id) ON DELETE CASCADE" in schema, True)
    check("指南收藏路由", '"/guide-favorites"' in (pathlib.Path("app/routers/me.py")).read_text(encoding="utf-8"), True)

    conn.execute(*usql.add_guide_favorite(user_id, "dorm-repair", now))
    conn.execute(*usql.add_guide_favorite(user_id, "dorm-repair", now))
    cards = rows(conn, usql.list_guide_favorites(user_id))
    check("指南收藏只留一条", len(cards), 1)
    check("指南收藏带标题", cards[0]["title"], "宿舍报修")
    check("指南收藏带部门", bool(cards[0]["dept"]), True)
    check("指南收藏带收藏时间", cards[0]["favorited_at"], now)
    check("指南收藏状态", bool(rows(conn, usql.get_guide_favorite(user_id, "dorm-repair"))), True)

    # 上限：31 条只留最近 30 条
    for n in range(31):
        conn.execute(
            "INSERT OR IGNORE INTO guides (slug, title, dept, category, campus, duration, fee)"
            " VALUES (?, ?, '', 'services', 'jiulonghu', '', '')",
            (f"cap-{n:02d}", f"上限测试 {n}"),
        )
        conn.execute(*usql.add_guide_favorite(user_id, f"cap-{n:02d}", f"2026-12-{n + 1:02d}T09:00:00+08:00"))
    conn.execute(*usql.trim_guide_favorites(user_id, keep=30))
    kept = rows(conn, usql.list_guide_favorites(user_id))
    check("指南收藏上限 30", len(kept), 30)
    check("上限丢最旧一条", any(r["slug"] == "cap-00" for r in kept), False)
    check("上限留最新一条", any(r["slug"] == "cap-30" for r in kept), True)
    conn.execute("DELETE FROM guide_favorites WHERE user_id = :user_id", {"user_id": user_id})

    # 条目收藏上限（与指南同一套规则）；临时关掉外键，只验证裁剪规则
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.commit()
    for n in range(105):
        conn.execute(*usql.add_favorite(user_id, f"cap-{n:03d}", f"2026-12-01T09:{n % 60:02d}:00+08:00"))
    conn.execute(*usql.trim_favorites(user_id, keep=100))
    left = one(conn, ("SELECT COUNT(*) FROM favorites WHERE user_id = :user_id", {"user_id": user_id}))
    check("条目收藏上限 100", left, 100)
    check(
        "条目上限丢最旧",
        one(conn, ("SELECT COUNT(*) FROM favorites WHERE user_id = :user_id AND item_id = 'cap-000'", {"user_id": user_id})),
        0,
    )
    conn.execute("DELETE FROM favorites WHERE user_id = :user_id", {"user_id": user_id})
    conn.execute("PRAGMA foreign_keys = ON")

    conn.execute(*usql.remove_guide_favorite(user_id, "dorm-repair"))
    check("取消后指南收藏为空", len(rows(conn, usql.list_guide_favorites(user_id))), 0)
    check(
        "取消不存在的指南收藏",
        conn.execute(*usql.remove_guide_favorite(user_id, "dorm-repair")).rowcount,
        0,
    )

    print("5.5) 条目收藏上限的工程接线")
    repo_src = pathlib.Path("app/db/user_repo.py").read_text(encoding="utf-8")
    cfg_src = pathlib.Path("app/core/config.py").read_text(encoding="utf-8")
    me_src = pathlib.Path("app/routers/me.py").read_text(encoding="utf-8")
    schemas_src = pathlib.Path("app/schemas.py").read_text(encoding="utf-8")
    web_src = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/mine/page.tsx").read_text(encoding="utf-8")
    check("有条目收藏上限常量", "ITEM_FAVORITES_LIMIT" in repo_src, True)
    check("上限写入配置", "item_favorite_limit" in cfg_src, True)
    check("写库时裁剪", "trim_favorites" in repo_src and "TRIM_FAVORITES" in
          pathlib.Path("app/db/user_sql.py").read_text(encoding="utf-8"), True)
    check("接口返回上限", '"limit": user_repo.ITEM_FAVORITES_LIMIT' in me_src, True)
    check("收藏列表带上限字段", "limit: int = 100" in schemas_src, True)
    check("我的页说明上限", "条目收藏最多 100 条" in web_src, True)

    web_mine = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/mine/page.tsx").read_text(encoding="utf-8")
    css_src = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/globals.css").read_text(encoding="utf-8")
    check("收藏按分类分组", "favoriteGroups" in web_mine and "fav-group" in web_mine, True)
    check("分组带中文名（时间分组）", "本周收藏" in web_mine and "更早收藏" in web_mine, True)
    check("分组按条数排序", "b.items.length - a.items.length" in web_mine, True)
    check("分组样式", ".fav-group-head" in css_src, True)

    print("5.6) 收藏导出 Markdown")
    exp_src = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/lib/export.ts").read_text(
        encoding="utf-8"
    )
    check("有导出函数", "favoritesToMarkdown" in exp_src and "downloadText" in exp_src, True)
    check("导出按分类分组", "groups.set(slug, group)" in exp_src and "categoryBySlug" in exp_src, True)
    check("导出带站点链接", "https://nicheknow.cn/item/" in exp_src, True)
    check("导出文件名带日期", "exportFilename" in exp_src and "padStart(2, \"0\")" in exp_src, True)
    check("我的页有导出按钮", "导出清单（.md）" in web_mine, True)

    print("5.7) 订阅按分类分组")
    web_mine2 = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/mine/page.tsx").read_text(
        encoding="utf-8"
    )
    check("订阅有分组计算", "subscriptionGroups" in web_mine2, True)
    check("订阅分组用中文分类名", 'categoryBySlug(sub.category)?.name ?? "其他"' in web_mine2, True)
    check("无分类归全部内容", '"全部内容"' in web_mine2, True)
    check("订阅分组按数量排序", "b.items.length - a.items.length" in web_mine2, True)
    check("订阅分组有标题与计数", "fav-group-head" in web_mine2 and "个</span>" in web_mine2, True)

    print("5.8) 我的页空态推荐 + 分组在组件作用域")
    lib_me = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/lib/me.ts").read_text(encoding="utf-8")
    _css_kw = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/globals.css").read_text(encoding="utf-8")
    mine_src = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/mine/page.tsx").read_text(
        encoding="utf-8"
    )
    check("空态给推荐", "先看看这些" in mine_src and "suggestedGuides" in mine_src, True)
    check("推荐来自指南接口", "getGuides({ pageSize: 3 })" in mine_src, True)
    check("推荐有出口", 'href="/guides"' in mine_src and 'href="/updates"' in mine_src, True)
    check("推荐样式", ".suggest-list" in css_src, True)

    # 分组必须在组件体里算，而不是埋在 useEffect 里（否则 JSX 引用不到）
    effect_at = mine_src.find("useEffect(() => {")
    groups_at = mine_src.find("const favoriteGroups")
    jsx_at = mine_src.find('return (\n    <div className="container page">')
    check("分组不在第一个 effect 内", not (effect_at < groups_at < mine_src.find("}, []);", effect_at)), True)
    check("分组在 JSX 之前", 0 < groups_at < jsx_at, True)
    check("订阅分组也在 JSX 之前", 0 < mine_src.find("const subscriptionGroups") < jsx_at, True)

    print("5.9) 订阅空态推荐 + 导入完整")
    import re as _re

    used = set(_re.findall(r"\b(CATEGORIES|categoryBySlug|relativeTime)\b", mine_src))
    line = next((l for l in mine_src.splitlines() if "@nicheknow/shared" in l), "")
    missing = [name for name in used if name not in line]
    check("共享库导入齐全", missing, [])
    check("订阅空态有分类推荐", "SUGGESTED_CATEGORIES" in mine_src, True)
    check("推荐分类有链接", 'href={`/category/${cat.slug}`}' in mine_src, True)
    check("订阅空态另有出口", 'href="/updates"' in mine_src and 'href="/calendar"' in mine_src, True)

    print("5.10) 收藏按时间分组")
    check("收藏类型带时间", "favoritedAt?: string | null" in (pathlib.Path(__file__).resolve().parents[3] / "apps/web/lib/me.ts").read_text(encoding="utf-8"), True)
    check("服务端时间透传", "favorited_at ? String(row.favorited_at)" in (pathlib.Path(__file__).resolve().parents[3] / "apps/web/lib/me.ts").read_text(encoding="utf-8"), True)
    check("按 7 天切分", "7 * 24 * 60 * 60 * 1000" in mine_src, True)
    check("两组名字", '"本周收藏"' in mine_src and '"更早收藏"' in mine_src, True)
    check("本周在前", 'a.slug === "week" ? -1 : 1' in mine_src, True)

    print("5.11) 收藏导出日历")
    check("有 ICS 生成", "favoritesToIcs" in exp_src, True)
    check("ICS 结构完整", "BEGIN:VCALENDAR" in exp_src and "BEGIN:VEVENT" in exp_src, True)
    check("只导有时间的", "if (!item.startsAt) continue;" in exp_src, True)
    check("默认两小时", "2 * 60 * 60 * 1000" in exp_src, True)
    check("转义与折行", "icsEscape" in exp_src and "icsFold" in exp_src, True)
    check("我的页有日程按钮", "导出日程（.ics）" in mine_src, True)
    check("无活动时禁用", "disabled={favoriteEventCount === 0}" in mine_src, True)

    print("5.12) 订阅一键取消")
    check("有全部取消处理", "cancelAllSubscriptions" in mine_src, True)
    check("取消前确认", "window.confirm" in mine_src and "确定取消全部" in mine_src, True)
    check("逐个调用取消", "for (const id of ids)" in mine_src and "removeSubscription(id)" in mine_src, True)
    check("取消后清空列表", "setSubscriptions([])" in mine_src, True)
    check("按钮有忙碌态", 'cancellingAll ? "正在取消…"' in mine_src, True)

    print("5.13) 我的页收藏搜索")
    check("有关键词状态", "const [favKeyword, setFavKeyword]" in mine_src, True)
    check("本地过滤收藏", "visibleFavorites" in mine_src and "matchText(favNeedle," in mine_src, True)
    check("分组用可见列表", "for (const fav of visibleFavorites)" in mine_src, True)
    check("显示命中数", "visibleFavorites.length} / {favorites.length" in mine_src, True)
    check("搜不到可清空", "清空搜索" in mine_src, True)
    check(
        "搜索框样式",
        ".mine-search-input"
        in (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/globals.css").read_text(
            encoding="utf-8"
        ),
        True,
    )

    print("5.7) 导入上限与收藏排序")
    check("导入有大小上限", "MAX_IMPORT_BYTES" in mine_src, True)
    check("超限给出原因", "超过 10 MB 上限" in mine_src, True)
    check("排序状态", 'const [favSort, setFavSort]' in mine_src, True)
    check("按活动时间排序", 'if (favSort === "starts") {' in mine_src, True)
    check("无时间的排后面", "if (!x) return 1;" in mine_src, True)
    check("排序 chip 组", 'aria-label="收藏排序"' in mine_src, True)
    check("两种排序可选", "最近收藏" in mine_src and "最近活动" in mine_src, True)

    print("5.8) 从备份恢复")
    check("有导入函数", "export function importAllData" in lib_me, True)
    check("校验 JSON", "不是合法的 JSON 文件" in lib_me, True)
    check("校验来源", "这不是泥车知道的备份文件" in lib_me, True)
    check("校验版本", "不认识的备份版本" in lib_me, True)
    check("订阅去重", "seenSub" in lib_me and "if (seenSub.has(key)) return false;" in lib_me, True)
    check("指南不超过上限", ".slice(0, guideFavoriteLimit())" in lib_me, True)
    check("收藏只统计不恢复", "skippedFavorites" in lib_me and "只统计" in lib_me, True)
    check("我的页有恢复入口", "从备份恢复" in mine_src and "importAllData(text)" in mine_src, True)
    check("隐藏文件控件样式", ".visually-hidden" in _css_kw, True)

    print("5.9) 整包导出个人数据")
    check("有导出函数", "export function exportAllData" in lib_me, True)
    check("带版本与时间", "version: 1" in lib_me and "exportedAt" in lib_me, True)
    check("含五类数据", all(k in lib_me for k in ("favorites:", "subscriptions:", "guideFavorites:", "reports:", "appeals:")), True)
    check("收藏带原文链接", "https://nicheknow.cn/item/" in lib_me, True)
    check("我的页有导出按钮", "exportAllData()" in mine_src and "导出我的全部数据" in mine_src, True)
    check("导出样式", ".mine-export" in _css_kw, True)

    print("5.10) 订阅关键词高亮")
    check("有高亮函数", "const highlightKeyword = (text: string" in mine_src, True)
    check("空词原样返回", "if (!needle) return text;" in mine_src, True)
    check("找不到原样返回", "if (idx < 0) return text;" in mine_src, True)
    check("大小写不敏感", "lower.indexOf(needle.toLowerCase())" in mine_src, True)
    check("订阅行使用高亮", "{highlightKeyword(sub.title, sub.keyword)}" in mine_src, True)
    check("高亮样式", ".kw-hit" in _css_kw, True)

    print("5.11) 收藏按校区筛")
    check("校区状态", 'const [favCampus, setFavCampus]' in mine_src, True)
    check("校区选项来自收藏", "favCampusOptions" in mine_src and ".filter(Boolean)" in mine_src, True)
    check("先筛校区再筛词", "if (favCampus && fav.item.campusName !== favCampus) return false;" in mine_src, True)
    check("有校区 chip 组", 'aria-label="按校区筛选收藏"' in mine_src, True)
    check("计数含校区条件", "{(favNeedle || favCampus) && (" in mine_src, True)

    print("5.12) 我的页显示服务端状态")
    check("探测函数", "export async function probeServer" in lib_me, True)
    check("探测只读", "/v1/me`" in lib_me and "method:" not in lib_me.split("probeServer")[1][:600], True)
    check("我的页有状态", "const [server, setServer]" in mine_src, True)
    check("挂载时探测", "probeServer().then" in mine_src, True)
    check("两种文案", "已连接服务端" in mine_src and "仅本机保存" in mine_src, True)
    _css = (pathlib.Path(__file__).resolve().parents[3] / "apps/web/app/globals.css").read_text(encoding="utf-8")
    check("状态样式", "sync-pill" in _css and ".sync-pill.sync-ok" in _css, True)

    print("5.13) 两个搜索框互不干扰")
    check("收藏关键字独立", 'const [favKeyword, setFavKeyword] = useState("")' in mine_src, True)
    check("订阅关键字独立", 'const [subKeyword, setSubKeyword] = useState("")' in mine_src, True)
    check("matchText 接收词", "const matchText = (needle: string" in mine_src, True)
    check("收藏用 favNeedle", "matchText(favNeedle," in mine_src, True)
    check("订阅用 subNeedle", "subNeedle,\n          sub.title" in mine_src, True)
    check("不再共用 keyword", "value={keyword}" not in mine_src and "setKeyword(" not in mine_src, True)

    print("5.14) 我的页订阅搜索")
    check("有订阅过滤", "visibleSubscriptions" in mine_src, True)
    check("订阅按分类校区关键词匹配", "sub.campus ? campusName(sub.campus)" in mine_src, True)
    check("订阅分组用可见列表", "for (const sub of visibleSubscriptions)" in mine_src, True)
    check("订阅有搜索框", 'aria-label="搜索订阅"' in mine_src, True)
    check("订阅计数跟随筛选", "{visibleSubscriptions.length} / {subscriptions.length}" in mine_src, True)
    check("手动取消不清筛选", "全部取消" in mine_src and "cancelAllSubscriptions" in mine_src, True)

    print("6) 演示模式：内存回落行为与数据库一致")
    user_memory.reset()
    user_memory.ensure_user("u-aaa", "client-abc-001", now)
    check("内存用户数", user_memory.user_count(), 1)
    user_memory.set_favorite("u-aaa", "evt-1001", True)
    user_memory.set_favorite("u-aaa", "evt-1001", True)
    check("内存收藏幂等", user_memory.favorite_ids("u-aaa"), ["evt-1001"])
    check("内存收藏状态", user_memory.has_favorite("u-aaa", "evt-1001"), True)
    user_memory.set_favorite("u-aaa", "evt-1001", False)
    check("内存取消收藏", user_memory.favorite_ids("u-aaa"), [])
    user_memory.add_subscription(
        "u-aaa",
        {
            "id": "sub-mem-1",
            "category": "lectures",
            "campus": None,
            "keyword": None,
            "frequency": "daily",
            "is_active": True,
            "created_at": now,
            "title": "lectures",
        },
    )
    check("内存订阅条数", len(user_memory.subscriptions("u-aaa")), 1)
    check("内存删除订阅", user_memory.remove_subscription("u-aaa", "sub-mem-1"), True)
    check("内存删除不存在订阅", user_memory.remove_subscription("u-aaa", "sub-mem-1"), False)
    user_memory.add_report(
        "client-abc-001",
        {"id": "rep-mem-1", "item_id": "evt-1001", "reason": "wrong", "status": "open"},
    )
    check("内存举报条数", len(user_memory.reports_of("client-abc-001")), 1)
    user_memory.reset()
    check("reset 后清空", user_memory.user_count(), 0)

    print(f"\n通过 {PASS} 项，失败 {FAIL} 项")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
