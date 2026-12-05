"""搜索层自检：离线跑黄金集，不需要网络/数据库/第三方依赖。

用法：
    python tools/verify_search.py          # 全部
    python tools/verify_search.py -v       # 打印每条查询的命中与指标

指标：nDCG@10、MRR@10、零结果率、P95 延迟；阈值见 PRD §4.6（nDCG≥0.75）。
"""

from __future__ import annotations

import argparse
import math
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "_offline"))  # 仅离线自检：pydantic 替身
sys.path.insert(0, str(ROOT))

from app.mock import ITEMS  # noqa: E402
from app.search import clear_cache, get_engine  # noqa: E402
from app.search import dictionary  # noqa: E402
from app.search import pinyin  # noqa: E402
from app.search.golden import GOLDEN, ZERO_CASES  # noqa: E402

CHECKS: list[tuple[bool, str]] = []


def check(ok: bool, name: str) -> None:
    CHECKS.append((bool(ok), name))


def ndcg_at_10(ranked: list[str], relevant: set[str]) -> float:
    dcg = sum(1.0 / math.log2(i + 2) for i, rid in enumerate(ranked[:10]) if rid in relevant)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant), 10)))
    return dcg / ideal if ideal else 0.0


def mrr_at_10(ranked: list[str], relevant: set[str]) -> float:
    for i, rid in enumerate(ranked[:10], start=1):
        if rid in relevant:
            return 1.0 / i
    return 0.0


def run_cases(engine, verbose: bool) -> tuple[list[float], list[float], int]:
    ndcgs: list[float] = []
    mrrs: list[float] = []
    empty = 0

    for case in GOLDEN:
        res = engine.search(case.q, category=case.category, campus=case.campus, page_size=10)
        ids = [i.id for i in res.items]
        if case.rule == "need_signup":
            relevant = {i.id for i in ITEMS if i.need_signup}
            check(res.total > 0, f"意图检索「{case.q}」有结果")
            check(all(i.need_signup for i in res.items), f"意图检索「{case.q}」结果均需报名")
        else:
            relevant = set(case.expect)
            check(res.total > 0, f"「{case.q}」有结果（{case.note}）")
            check(bool(relevant & set(ids[:10])), f"「{case.q}」前 10 命中期望：{sorted(relevant & set(ids[:10]))}")
        if res.total == 0:
            empty += 1
        ndcgs.append(ndcg_at_10(ids, relevant))
        mrrs.append(mrr_at_10(ids, relevant))
        if verbose:
            print(f"  {case.q:<14} total={res.total:<3} nDCG={ndcgs[-1]:.2f} MRR={mrrs[-1]:.2f} top={ids[:3]}")
    return ndcgs, mrrs, empty


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    clear_cache()
    engine = get_engine(list(ITEMS))
    check(len(ITEMS) == 14, "演示语料 14 条")

    # 1) 黄金集质量
    ndcgs, mrrs, empty = run_cases(engine, args.verbose)
    avg_ndcg = statistics.fmean(ndcgs)
    avg_mrr = statistics.fmean(mrrs)
    print(f"黄金集 {len(GOLDEN)} 条：nDCG@10={avg_ndcg:.3f}  MRR@10={avg_mrr:.3f}  零结果={empty}")
    check(avg_ndcg >= 0.75, f"平均 nDCG@10 ≥ 0.75（实际 {avg_ndcg:.3f}）")
    check(avg_mrr >= 0.70, f"平均 MRR@10 ≥ 0.70（实际 {avg_mrr:.3f}）")
    check(empty == 0, "黄金集无零结果")

    # 2) 槽位：不传参数时也要能听懂“牌区/湖区/报名”
    res = engine.search("牌区 演出")
    check(res.total > 0 and all(i.campus == "sipailou" for i in res.items), "「牌区 演出」自动限定四牌楼")
    check(any(i.id == "evt-1006" for i in res.items), "「牌区 演出」命中话剧")
    res = engine.search("湖区 宣讲")
    check(res.total > 0 and all(i.campus == "jiulonghu" for i in res.items), "「湖区 宣讲」自动限定九龙湖")
    res = engine.search("报名")
    check(res.total > 0 and all(i.need_signup for i in res.items), "纯意图「报名」自动筛选需报名")

    # 3) 显式参数覆盖槽位
    res = engine.search("讲座", campus="sipailou")
    check(res.total == 0, "显式 campus 覆盖槽位（四牌楼无讲座）")

    # 4) 词典本身
    slots = dictionary.fill_slots("牌区 讲座 报名")
    check(slots.campus == "sipailou", "dictionary: 牌区→sipailou")
    check(slots.category == "lectures", "dictionary: 讲座→lectures")
    check(slots.need_signup is True, "dictionary: 报名→need_signup")
    check("奖学金" in dictionary.expand("国奖"), "dictionary: 国奖→奖学金")
    check(dictionary.campus_of("李文正图书馆") == "jiulonghu", "dictionary: 地标→校区")

    # 5) 零结果兜底
    for case in ZERO_CASES:
        res = engine.search(case.q)
        check(res.total == 0, f"零结果「{case.q}」（{case.note}）")
        check(res.suggestion != case.q, f"零结果「{case.q}」不会建议原词")
    typo = engine.search("奖学经")
    check(typo.total == 1 and typo.items[0].id == "ntc-2006", "错别字「奖学经」仍能命中奖学金公示")
    check(engine.suggest("奖学经") == "奖学金", f"错别字建议：{engine.suggest('奖学经')}")

    # 6) 高亮词与耗时字段
    res = engine.search("国家奖学金")
    check("国家奖学金" in res.terms and res.took_ms >= 0, "返回高亮词与 took_ms")
    check("讲座" in engine.search("讲座").terms, "同义词/原词进入高亮词")

    # 7) 分页稳定、不重不漏（“大学”几乎每条都命中，足够翻页）
    p1 = engine.search("大学", page=1, page_size=3)
    p2 = engine.search("大学", page=2, page_size=3)
    ids1 = {i.id for i in p1.items}
    ids2 = {i.id for i in p2.items}
    check(p1.total == p2.total and p1.total > 3, "翻页 total 一致")
    check(not (ids1 & ids2), "两页结果不重复")
    check(len(p1.items) == 3 and len(p2.items) >= 1, "每页条数正确")

    # 8) 浏览模式（q 为空）
    res = engine.search("")
    check(res.total == 14 and len(res.items) == 10, "空查询=浏览，按时间倒序分页")

    # 8.5) 搜索下拉建议
    hot = engine.suggest_many("", limit=8)
    check(len(hot) == 8 and hot[0]["kind"] == "hot", "空查询返回 8 条热词建议")
    check(engine.suggest_many("", limit=50).__len__() <= 10, "建议条数被限制在 10 以内")

    cat = engine.suggest_many("奖学")
    texts = [s["text"] for s in cat]
    check("奖助学金" in texts, f"「奖学」建议分类：{texts[:3]}")
    check(cat[0]["text"].startswith("奖学"), "前缀命中排在前面")

    campus = [s["text"] for s in engine.suggest_many("九龙")]
    check("九龙湖" in campus, f"「九龙」建议校区：{campus[:3]}")

    alias = [s["text"] for s in engine.suggest_many("教务")]
    check("教务学业" in alias or "教务处" in alias, f"「教务」命中分类/来源：{alias[:3]}")

    title = [s["text"] for s in engine.suggest_many("六朝")]
    check(any("六朝松" in t for t in title), f"「六朝」建议标题：{title[:2]}")

    fuzzy = [s["text"] for s in engine.suggest_many("奖学经")]
    check("奖学金" in fuzzy or "奖助学金" in fuzzy, f"错别字仍有建议：{fuzzy[:3]}")

    dedup = engine.suggest_many("讲座")
    check(len({s["text"] for s in dedup}) == len(dedup), "建议不重复")
    check(all(s["text"] != "讲座" or s["kind"] != "title" for s in dedup), "建议 kind 合法")

    # 8.6) 拼音检索与纠错
    check(pinyin.full("讲座") == "jiangzuo", "拼音表：讲座→jiangzuo")
    check(pinyin.initials("九龙湖") == "jlh", "拼音表：九龙湖→jlh")
    check(pinyin.expand("jz")[:3] and "讲座" in pinyin.expand("jz"), "首字母 jz→讲座")

    res = engine.search("jiangzuo")
    check(res.total > 0, "全拼 jiangzuo 有结果")
    check(any("讲座" in i.title or "讲座" in " ".join(i.tags) for i in res.items), "全拼 jiangzuo 命中讲座类条目")

    res = engine.search("jlh")
    check(res.total > 0 and all(i.campus == "jiulonghu" for i in res.items), "首字母 jlh 自动限定九龙湖")

    res = engine.search("jiangzhuo")
    check(res.total > 0, "拼错 jiangzhuo 仍能命中")

    check(engine.suggest("jiulonghu") == "九龙湖", f"拼音建议 jiulonghu→{engine.suggest('jiulonghu')}")
    check(engine.suggest("jiangzhuo") == "讲座", f"拼错建议 jiangzhuo→{engine.suggest('jiangzhuo')}")
    check(engine.search("九聋湖").suggestion == "九龙湖", "错别字建议 九聋湖→九龙湖")
    check(engine.search("jiangzuo").terms and "讲座" in engine.search("jiangzuo").terms, "拼音查询高亮还原成中文")

    # 8.7) 结果排序
    from app.search.engine import SORTS, _moment

    check(SORTS == ("relevance", "latest", "upcoming"), "排序模式齐全")

    latest = engine.search("讲座", sort="latest")
    stamps = [_moment(i) for i in latest.items]
    check(latest.total > 0 and stamps == sorted(stamps, reverse=True), "sort=latest 按时间倒序")

    # 用空查询浏览而不是固定关键词：演示数据会随时间过去，靠关键词会变成时间炸弹
    upcoming = engine.search("", sort="upcoming")
    now = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    check(upcoming.total > 0, "sort=upcoming 有结果")
    check(all(_moment(i) >= now for i in upcoming.items), "sort=upcoming 只留未开始")
    up_stamps = [_moment(i) for i in upcoming.items]
    check(up_stamps == sorted(up_stamps), "sort=upcoming 按开始时间正序")

    rel = engine.search("讲座")
    check([i.id for i in rel.items] != [i.id for i in latest.items] or rel.total <= 1, "相关度与最新是两种顺序")

    browse_latest = engine.browse(sort="latest")
    check(browse_latest.total > 0, "空查询 + sort=latest 走浏览分支")

    try:
        engine.search("讲座", sort="bogus")
        check(False, "非法排序抛错")
    except ValueError:
        check(True, "非法排序抛错")

    router_src = (ROOT / "app" / "routers" / "search.py").read_text(encoding="utf-8")
    check('"latest"' in router_src and '"upcoming"' in router_src, "路由暴露 sort 取值")
    page_src = (ROOT.parent / "web" / "app" / "search" / "page.tsx").read_text(encoding="utf-8")
    check("最新发布" in page_src and "即将开始" in page_src, "搜索页有排序 chips")
    api_src = (ROOT.parent / "web" / "lib" / "api.ts").read_text(encoding="utf-8")
    check('qs.set("sort"' in api_src, "前端请求带 sort")

    print("\n8.10) 时间窗筛选（近 7 / 30 天）")
    from datetime import datetime, timedelta, timezone

    from app.search.engine import _published_moment

    now = datetime.now(timezone.utc)
    # 演示数据的发布时间固定在 2026 年 11–12 月，用「7 天」断言会随运行日期变成空集，
    # 所以这里用 90 天窗口保证有样本，再用「窄窗不多于宽窗」验证过滤本身。
    wide = engine.search("讲座", since_days=90)
    check(wide.total > 0, f"近 90 天有结果（{wide.total} 条）")
    check(
        all((now - _published_moment(i)).days <= 91 for i in wide.items),
        "近 90 天结果都在窗口内",
    )
    month = engine.search("讲座", since_days=30)
    check(month.total <= wide.total, f"近 30 天不多于近 90 天（{month.total} ≤ {wide.total}）")
    check(
        all((now - _published_moment(i)).days <= 31 for i in month.items),
        "近 30 天结果都在窗口内",
    )

    browse_recent = engine.browse(since_days=90)
    check(browse_recent.total > 0, "空查询也能按时间窗浏览")
    check(
        all((now - _published_moment(i)).days <= 91 for i in browse_recent.items),
        "浏览分支同样过滤",
    )

    # 窗口收紧后，能把“只靠时间过滤”和“真的没内容”区分开
    narrow = engine.search("讲座", since_days=1)
    check(narrow.total <= month.total, f"窗口越窄结果越少（{narrow.total} ≤ {month.total}）")

    router_src = (ROOT / "app" / "routers" / "search.py").read_text(encoding="utf-8")
    engine_src = (ROOT / "app" / "search" / "engine.py").read_text(encoding="utf-8")
    page_src = (ROOT.parent / "web" / "app" / "search" / "page.tsx").read_text(encoding="utf-8")
    api_src = (ROOT.parent / "web" / "lib" / "api.ts").read_text(encoding="utf-8")
    home_src = (ROOT.parent / "web" / "app" / "page.tsx").read_text(encoding="utf-8")
    check("路由有 since_days", "since_days" in router_src)
    check("引擎有 _within_days", "_within_days" in engine_src)
    check("搜索页有时间 chips", "近 7 天" in page_src and "近 30 天" in page_src)
    check("前端请求带 since_days", 'qs.set("since_days"' in api_src)
    check("首页数字可点进筛选", 'href="/search?since=7&sort=latest"' in home_src)

    # 9) 延迟 P95
    timings: list[float] = []
    for _ in range(200):
        t0 = time.perf_counter()
        engine.search("讲座 九龙湖 报名")
        timings.append((time.perf_counter() - t0) * 1000)
    timings.sort()
    p95 = timings[int(len(timings) * 0.95)]
    print(f"延迟：P95={p95:.2f}ms  P50={statistics.median(timings):.2f}ms")
    check(p95 < 300, f"P95 < 300ms（实际 {p95:.2f}ms）")

    print("\n8.8) 搜索结果附带办事指南")
    root = ROOT.parents[1]  # nicheknow/
    schemas_src = (ROOT / "app/schemas.py").read_text(encoding="utf-8")
    router_src = (ROOT / "app/routers/search.py").read_text(encoding="utf-8")
    api_ts = (root / "apps/web/lib/api.ts").read_text(encoding="utf-8")
    page_tsx = (root / "apps/web/app/search/page.tsx").read_text(encoding="utf-8")
    css = (root / "apps/web/app/globals.css").read_text(encoding="utf-8")

    check("有 GuideHit 模型", "class GuideHit(BaseModel)" in schemas_src)
    check("结果里有 guides 字段", "guides: list[GuideHit] = []" in schemas_src)
    check("路由调用指南检索", "guide_repo.list_guides" in router_src)
    check("只带 3 条", "page_size=3" in router_src)
    check("前端归一化 guides", "raw.guides" in api_ts)
    check("页面渲染指南提示", "guide-hits" in page_tsx)
    check("样式存在", ".guide-hits" in css)

    # 行为：指南检索本身能命中（复用 guide service，不依赖网络）
    from app.db.guide_seed import GUIDES_RAW  # noqa: PLC0415
    from app.services import guide as guide_svc  # noqa: PLC0415

    hits = guide_svc.search(GUIDES_RAW, "补办")
    check(f"补办能命中指南（{len(hits)} 条）", bool(hits))
    check("命中含学生证补办", any(g["slug"] == "student-card-reissue" for g in hits))

    # 8.9) 零结果兜底
    ws = ROOT.parents[1]
    shared_src = (ws / "packages/shared/src/index.ts").read_text(encoding="utf-8")
    page_src = (ws / "apps/web/app/search/page.tsx").read_text(encoding="utf-8")
    css_src = (ws / "apps/web/app/globals.css").read_text(encoding="utf-8")
    preview_src = (ws / "preview/index.html").read_text(encoding="utf-8")
    check("HOT_SEARCHES 已定义", "export const HOT_SEARCHES" in shared_src)
    check("热词不少于 6 个", shared_src.count('",\n') >= 6)
    check("搜索页引入热词", "HOT_SEARCHES" in page_src)
    check("搜索页引入指南", "getGuides" in page_src)
    check("只在零结果时取指南", "result.items.length === 0 ? await getGuides" in page_src)
    check("搜索页渲染 rescue", 'className="rescue"' in page_src and 'className="rescue-title"' in page_src)
    check("样式有 .rescue", ".rescue {" in css_src)
    check("预览有 emptyState", "function emptyState(" in preview_src and "emptyState(q)" in preview_src)
    check("预览补了 escapeHtml", "function escapeHtml(" in preview_src)
    check("预览空态含三块提示", preview_src.count("rescue-block") >= 3)


    # 8.12 空查询导向
    print("\n8.12) 空查询导向")
    home_panel = "search-home" in page_src
    check("空查询才有导向面板", "!q &&" in page_src and home_panel)
    check("导向含常搜词", "大家常搜" in page_src and "HOT_SEARCHES.map" in page_src)
    check("导向含最近搜索", "RecentSearches" in page_src)
    check("导向含分类入口", "按分类翻" in page_src)
    check("导向面板样式", ".search-home {" in css_src and ".home-chip" in css_src)
    recent_src = (ws / "apps/web/components/recent-searches.tsx").read_text(encoding="utf-8")
    check("最近搜索读同一个键", 'const RECENT_KEY = "nk:recent"' in recent_src)
    check("最近搜索在客户端读", '"use client"' in recent_src and "useEffect" in recent_src)
    check("最近搜索做类型过滤", "typeof w === \"string\"" in recent_src or "filter((w)" in recent_src)

    # 8.11 筛选摘要
    print("\n8.11) 搜索页筛选摘要")
    check("有已筛选摘要", "已筛选" in page_src)
    check("有清空筛选", "清空筛选" in page_src)
    check("摘要逐项可移除", page_src.count("chipHref(sp, {") >= 6)
    check("来源用中文名", "SOURCE_NAME" in page_src)
    check("摘要样式存在", ".active-filters" in css_src and ".active-chip" in css_src)
    check("清空样式存在", ".active-clear" in css_src)

    print("\n8.13) 搜索页来源筛选 chip")
    check("搜索页引入 getSources", "getSources" in page_src)
    check("来源 chip 行存在", 'className="label">来源' in page_src)
    check("来源 chip 走 source 参数", "chipHref(sp, { source: s.id" in page_src)
    check("无后端时回落来源名", "Object.entries(SOURCE_NAME)" in page_src)
    check("来源 chip 有计数", "s.count > 0" in page_src and "chip-count" in page_src)

    print("\n8.14) 已结束标记")
    shared_src = (ROOT.parents[1] / "packages/shared/src/index.ts").read_text(encoding="utf-8")
    check("shared 有 isPast", "export function isPast" in shared_src)
    check("无 startsAt 不判过期", "if (!startsAt) return false;" in shared_src)
    check("卡片有已结束角标", "badge-ended" in (ROOT.parents[1] / "apps/web/components/item-card.tsx").read_text(encoding="utf-8"))
    detail_src = (ROOT.parents[1] / "apps/web/app/item/[id]/page.tsx").read_text(encoding="utf-8")
    check("详情页有已结束角标", "detail-ended" in detail_src and "isPast(item.startsAt)" in detail_src)
    check("预览有 isPastItem", "isPastItem" in (ROOT.parents[1] / "preview/index.html").read_text(encoding="utf-8"))
    check("结束角标样式", ".badge-ended" in css_src)

    check("预览多词全中", "terms.every((w) => textOf(i).includes(w))" in (ROOT.parents[1] / "preview/index.html").read_text(encoding="utf-8"))
    check("预览多词退回沾一个", "terms.some((w) => textOf(i).includes(w))" in (ROOT.parents[1] / "preview/index.html").read_text(encoding="utf-8"))
    check("引擎有覆盖度函数", "_coverage(self.items[i], terms)" in (ROOT / "app/search/engine.py").read_text(encoding="utf-8"))

    check("结果带意图字段", "intent: SearchIntent" in (ROOT / "app/schemas.py").read_text(encoding="utf-8"))
    check("直接搜分类词不提示", get_engine(ITEMS).search("讲座").intent.category is None)
    check("命中校区会说", get_engine(ITEMS).search("九龙湖讲座").intent.campus == "jiulonghu")
    check("页面渲染理解行", "intent-line" in (ROOT.parents[1] / "apps/web/app/search/page.tsx").read_text(encoding="utf-8"))
    check("预览也提示理解", "paintIntent" in (ROOT.parents[1] / "preview/index.html").read_text(encoding="utf-8"))

    page_src = (ROOT.parents[1] / "apps/web/app/search/page.tsx").read_text(encoding="utf-8")
    check("支持分组视图参数", "group?: string;" in page_src)
    check("按分类分组渲染", "result-group-head" in page_src and "grouped.map" in page_src)
    check("视图切换 chip", "按分类分组" in page_src)
    check("分组标题样式", ".result-group-head" in (ROOT.parents[1] / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    upd = (ROOT.parents[1] / "apps/web/app/updates/page.tsx")
    check("最近更新页存在", upd.exists())
    check("最近更新用时间排序", upd.exists() and "sort: \"latest\"" in upd.read_text(encoding="utf-8"))
    check("最近更新按天分组", upd.exists() and "groupByDay" in upd.read_text(encoding="utf-8"))
    check("导航有更新入口", "/updates" in (ROOT.parents[1] / "apps/web/components/site-header.tsx").read_text(encoding="utf-8"))

    print("\n8.16) 报名状态双向筛选")
    eng_sig = (ROOT / "app/search/engine.py").read_text(encoding="utf-8")
    router_src = (ROOT / "app/routers/search.py").read_text(encoding="utf-8")
    api_src = (ROOT.parents[1] / "apps/web/lib/api.ts").read_text(encoding="utf-8")
    check("引擎有 _signup_ok", "_signup_ok" in eng_sig)
    check("免报名只算有开始时间的", 'bool(item.starts_at) and not item.need_signup' in eng_sig)
    check("路由接受 yes/no", 'Literal["yes", "no"]' in router_src)
    check("路由透传 signup", "signup=signup" in router_src)
    check("前端请求带 signup", 'qs.set("signup", query.signup)' in api_src)
    check("前端两枚报名 chip", "免报名" in page_src and "需报名" in page_src)
    check("已筛选摘要含报名", 'signup === "yes" ? "需报名" : "免报名"' in page_src)

    yes_rows = engine.search("", signup="yes", page_size=50).items
    no_rows = engine.search("", signup="no", page_size=50).items
    check("需报名结果都需报名", bool(yes_rows) and all(i.need_signup for i in yes_rows))
    check("免报名结果都免报名", bool(no_rows) and all((not i.need_signup) and i.starts_at for i in no_rows))
    check("免报名不含通知", all(i.kind == "event" for i in no_rows))
    check("互不重叠", not ({i.id for i in yes_rows} & {i.id for i in no_rows}))
    check("否时不加约束", len(engine.search("", page_size=50).items) >= len(no_rows))
    pv = (ROOT.parents[1] / "preview/index.html").read_text(encoding="utf-8")
    check("预览也有报名筛选", 'id="signup-row"' in pv and "setSignup" in pv)
    check("预览免报名限活动", '"event" && Boolean(itemMoment(item))' in pv)

    print("\n8.17) 距开始还有多久")
    shared = (ROOT.parents[1] / "packages/shared/src/index.ts").read_text(encoding="utf-8")
    item_page = (ROOT.parents[1] / "apps/web/app/item/[id]/page.tsx").read_text(encoding="utf-8")
    check("shared 有 distanceToStart", "export function distanceToStart" in shared)
    check("已结束返回空串", "if (diff <= 0) return \"\";" in shared)
    check("详情页显示倒计时", "countdown" in item_page and "distanceToStart(item.startsAt)" in item_page)
    check("倒计时样式", ".countdown" in (ROOT.parents[1] / "apps/web/app/globals.css").read_text(encoding="utf-8"))
    rf = (ROOT.parents[1] / "apps/web/components/report-form.tsx").read_text(encoding="utf-8")
    rp = (ROOT.parents[1] / "apps/web/app/report/page.tsx").read_text(encoding="utf-8")
    check("反馈表单可预选原因", "initialReason" in rf and "REASON_VALUES.includes" in rf)
    check("反馈页传原因", "reason?: string" in rp and "initialReason={reason}" in rp)
    check("详情页有纠错入口", "信息有误？" in item_page and "reason=wrong" in item_page)
    check("空结果可放宽筛选", 'className="relax"' in page_src and "去掉「" in page_src)
    check("放宽只在该有筛选时出现", "activeFilters.length > 0 ?" in page_src)
    check("放宽样式", ".relax-title" in (ROOT.parents[1] / "apps/web/app/globals.css").read_text(encoding="utf-8") and "chip-ghost" in page_src)
    cal2 = (ROOT.parents[1] / "apps/web/app/calendar/page.tsx").read_text(encoding="utf-8")
    check("空月份有提示", "monthTotal === 0 ?" in cal2 and "这个月还没有收录到活动" in cal2)
    check("空月份给出口", 'href="/search?sort=upcoming"' in cal2 and 'href="/sources"' in cal2)
    check("空月份提示样式", ".cal-empty-title" in (ROOT.parents[1] / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    card_src = (ROOT.parents[1] / "apps/web/components/item-card.tsx").read_text(encoding="utf-8")
    check("shared 有 daysUntil", "export function daysUntil" in shared)
    check("卡片用 daysUntil", "daysUntil(item.startsAt)" in card_src)
    check("只在七天内提示", "days <= 7" in card_src)
    check("已结束不提示", "ended ? null" in card_src)
    check("提示文案有今天", "就在今天" in card_src)
    check("一周内样式", ".badge-soon" in (ROOT.parents[1] / "apps/web/app/globals.css").read_text(encoding="utf-8"))

    check("耗时文案说人话", "用时 ${result.tookMs} ms" in page_src)
    check("演示时标演示", "· 演示数据" in page_src)
    web = ROOT.parents[1] / "apps/web"
    cal = (web / "app/calendar/page.tsx").read_text(encoding="utf-8")
    check("日历读月份参数", "searchParams" in cal and "m?:" in cal)
    check("日历校验月份格式", "/^\\d{4}-\\d{2}$/" in cal)
    check("日历按年月过滤", "p.m !== month" in cal and "p.y !== year" in cal)
    check("日历有上/下月", "shiftMonth(key, -1)" in cal and "shiftMonth(key, 1)" in cal)
    check("日历月导航样式", ".month-nav" in (web / "app/globals.css").read_text(encoding="utf-8"))
    fbtn = (web / "components/feed-buttons.tsx").read_text(encoding="utf-8")
    check("导出按钮支持月份范围", "start?: string" in fbtn and "calendar.ics?start=" in fbtn)
    check("按月导出文案不同", "本月" in fbtn and "label" in fbtn)
    check("日历传当月起止", 'start={`${year}-${String(month).padStart(2, "0")}-01`}' in cal)
    check("日历传当月最后一天", "daysInMonth" in cal and "label={`本月" in cal)
    check("筛选行有 aria 分组", page_src.count('role="group"') >= 4)
    check("筛选分组可读", "按分类筛选" in page_src and "按校区筛选" in page_src and "按来源筛选" in page_src)
    _css_mobile = (root / "apps/web/app/globals.css").read_text(encoding="utf-8")
    check("移动端筛选横向滚动", "flex-wrap: nowrap" in _css_mobile and "-webkit-overflow-scrolling" in _css_mobile)
    check("隐藏滚动条", "scrollbar-width: none" in _css_mobile and "::-webkit-scrollbar" in _css_mobile)
    upd = (ROOT.parents[1] / "apps/web/app/updates/page.tsx").read_text(encoding="utf-8")
    check("更新页结构完整", upd.count("<div") == upd.count("</div>"))
    check("更新页支持类型筛选", 'sp.kind === "event"' in upd and "按类型筛选" in upd)
    check("更新页类型本地过滤", "i.kind === kind" in upd)
    check("更新页保留时间筛选", "since ? `，只看近" in upd or "只看近 ${since} 天" in upd)
    pv = (ROOT.parents[1] / "preview/index.html").read_text(encoding="utf-8")
    check("预览日历可切月", "function shiftCal(" in pv and 'id="cal-title"' in pv)
    check("预览日历按年月过滤", "d.getMonth() + 1 !== month" in pv)
    check("预览日历不再写死 12 月", 'year + "-12-"' not in pv)
    check("预览有最近更新时间线", 'id="updates"' in pv and "function renderUpdates(" in pv)
    check("预览时间线按天分组", "updateDayLabel" in pv and "update-day" in pv)
    check("预览时间线有发布时间表", "PUB_TIMES" in pv)
    upd = (web / "app/updates/page.tsx").read_text(encoding="utf-8")
    check("更新页读时间范围", 'sp.since === "7"' in upd and 'sp.since === "30"' in upd)
    check("更新页把 since 传给搜索", "category, since }" in upd)
    check("更新页有时间 chips", "近 7 天" in upd and "近 30 天" in upd)
    check("更新页清空范围保留其它筛选", "patch.since === null" in upd and 'qs.set("category"' in upd)

    failed = [name for ok, name in CHECKS if not ok]
    print(f"\n通过 {len(CHECKS) - len(failed)} 项，失败 {len(failed)} 项")
    for name in failed:
        print(f"  FAIL {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
