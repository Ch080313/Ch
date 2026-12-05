"""第 13 步自检：相关推荐（条目 ↔ 条目、条目 ↔ 指南、指南 ↔ 条目）。

跑法（工作目录 apps/api）：
    python tools/verify_related.py

只依赖标准库：排序规则是纯函数（`app/services/related.py`），
取数层用进程内回落（session=None）演练，与演示环境路径一致。
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # nicheknow/
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.db import related_repo  # noqa: E402
from app.db.guide_seed import GUIDES_RAW  # noqa: E402
from app.db.seed_data import ITEMS_RAW  # noqa: E402
from app.services import related as svc  # noqa: E402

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


def item(item_id: str, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": item_id,
        "title": f"条目{item_id}",
        "kind": "event",
        "category": "lectures",
        "summary": "",
        "campus": "jiulonghu",
        "starts_at": "2026-12-05T19:00:00+08:00",
        "published_at": "2026-11-28T10:00:00+08:00",
        "tags": [],
        "source_name": f"来源-{item_id}",
        "status": "published",
    }
    base.update(overrides)
    return base


def guide(slug: str, **overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": f"gd-{slug}",
        "slug": slug,
        "title": "测试指南",
        "category": "academics",
        "campus": "jiulonghu",
        "keywords": [],
    }
    base.update(overrides)
    return base


def main() -> int:
    print("== 1. 标签与工具函数 ==")
    check("列表标签转小写集合", svc.tags_of({"tags": ["讲座", "AI"]}) == {"讲座", "ai"})
    check("文本标签按分隔符切", svc.tags_of({"tags": "讲座, 人工智能、计算机"}) == {"讲座", "人工智能", "计算机"})
    check("空标签返回空集", svc.tags_of({}) == set())
    check("limit 下限夹到 1", svc.limit_of(0) == 1)
    check("limit 上限夹到 8", svc.limit_of(99) == 8)
    check("limit 非法值回落默认", svc.limit_of("x", default=3) == 3)  # type: ignore[arg-type]
    check("中文二元组可切", len(svc._bigrams("人工智能")) >= 2)
    check("无时间的时间戳为负", svc._stamp({}) < 0)

    print("== 2. 条目打分 ==")
    a = item("a", tags=["讲座", "人工智能"])
    check("自己与自己分数为 -1", svc.score(a, a) == -1.0)
    check("同类目 +3（异校区）", svc.score(a, item("b", campus="sipailou")) == 3.0, str(svc.score(a, item("b", campus="sipailou"))))
    check("同类目 + 同校区 = 4", svc.score(a, item("b")) == 4.0, str(svc.score(a, item("b"))))
    check(
        "异类目 + 两个共同标签 = 4",
        svc.score(a, item("c", category="arts", campus="sipailou", tags=["讲座", "人工智能"])) == 4.0,
        str(svc.score(a, item("c", category="arts", campus="sipailou", tags=["讲座", "人工智能"]))),
    )
    check(
        "标签加分封顶 6",
        svc.score(
            item("a2", tags=["讲座", "人工智能", "计算机", "AI"]),
            item("d", category="arts", campus="sipailou", tags=["讲座", "人工智能", "计算机", "AI"]),
        )
        == 6.0,
        "4 个共同标签应封顶 6",
    )
    check("全无关联得 0", svc.score(a, item("e", category="arts", campus="sipailou", title="话剧")) == 0.0)
    bigram_hit = svc.score(
        item("f", title="人工智能与城市计算"),
        item("g", title="人工智能与城市治理", category="arts", campus="sipailou"),
    )
    check("无共同标签时标题弱相关加分", 0 < bigram_hit <= 2.0, str(bigram_hit))

    print("== 3. 推荐理由 ==")
    check("同类目理由", svc.reason_for(a, item("b")) == "同类目")
    check(
        "同标签理由",
        svc.reason_for(a, item("c", category="arts", campus="sipailou", tags=["人工智能"])).startswith("同标签"),
    )
    check(
        "同校区理由",
        svc.reason_for(a, item("d", category="arts", campus="jiulonghu", tags=[])) == "同校区",
    )
    check("无关系时空理由", svc.reason_for(a, item("e", category="arts", campus="sipailou", tags=[])) == "")

    print("== 4. rank_items 行为 ==")
    pool = [
        a,
        item("b", starts_at="2026-12-01T19:00:00+08:00"),
        item("c", category="arts", campus="sipailou", tags=["讲座", "人工智能"], starts_at="2026-12-04T19:00:00+08:00"),
        item("d", category="arts", campus="sipailou", title="无关话剧"),
        item("e", status="hidden"),
        item("f", kind="notice", starts_at=None, published_at="2026-11-20T10:00:00+08:00"),
    ]
    ranked = svc.rank_items(a, pool, limit=4)
    ids = [row["id"] for row in ranked]
    check("排除自己", "a" not in ids)
    check("排除零分候选", "d" not in ids)
    check("排除非 published", "e" not in ids)
    check("排序：同标签候选在前", ids[0] == "c", str(ids))
    check("每条都有理由", all(row.get("reason") for row in ranked))
    check("limit 生效", len(ranked) <= 4)
    only_events = svc.rank_items(a, pool, limit=8, same_kind=True)
    check("same_kind 过滤通知", all(row["kind"] == "event" for row in only_events))
    check("空池返回空", svc.rank_items(a, [], limit=4) == [])

    print("== 5. 条目 → 指南 ==")
    g = guide("student-card", keywords=["学生证", "补办"])
    check("指南同类目 +3", svc.guide_score(item("x", category="academics", campus="sipailou"), g) == 3.0)
    hit = svc.guide_score(item("y", category="life", campus="sipailou", title="学生证补办"), g)
    check("指南关键词命中 +4", hit == 4.0, str(hit))
    guides_ranked = svc.rank_guides(
        item("z", category="academics", title="学生证补办通知"),
        [g, guide("other", category="life", keywords=["食堂"]), guide("third", category="careers")],
        limit=3,
    )
    check("只保留相关指南", all(row["slug"] != "other" for row in guides_ranked))
    check("指南推荐带理由", all(row.get("reason") for row in guides_ranked))
    check("指南推荐有上限", len(svc.rank_guides(item("z"), [g] * 10, limit=3)) <= 3)

    print("== 6. 指南 → 条目 ==")
    guide_items = svc.rank_items_for_guide(
        guide("g1", category="academics", keywords=["选课"]),
        [
            item("i1", category="academics", title="选课通知"),
            item("i2", category="arts", title="音乐会"),
            item("i3", category="life", title="选课系统维护"),
            item("i4", category="academics", status="hidden"),
        ],
        limit=4,
    )
    got = [row["id"] for row in guide_items]
    check("同类目排在前面", got[:2] == ["i1", "i3"] or got[0] == "i1", str(got))
    check("关键词命中的也进来", "i3" in got, str(got))
    check("无关条目被排除", "i2" not in got, str(got))
    check("隐藏条目被排除", "i4" not in got, str(got))

    print("== 7. 真实种子数据 ==")
    seed_pool = [dict(row) for row in ITEMS_RAW]
    evt1002 = next(row for row in seed_pool if row["id"] == "evt-1002")
    arts_related = svc.rank_items(evt1002, seed_pool, limit=4)
    check("艺术类条目能找到相关", bool(arts_related))
    check("相关结果不含自己", all(row["id"] != "evt-1002" for row in arts_related))
    check("优先同类目", arts_related[0]["category"] == "arts", str(arts_related[0]["category"]))
    guide_rows = [dict(row) for row in GUIDES_RAW]
    lib = next(row for row in guide_rows if row["slug"] == "library-borrow")
    check("指南能找到同类目条目", bool(svc.rank_items_for_guide(lib, seed_pool, limit=4)))

    print("== 8. 取数层（回落演示数据） ==")
    related = asyncio.run(related_repo.related_items(None, "evt-1002", limit=4))
    check("回落时也能取相关条目", len(related) >= 1, str(len(related)))
    check("相关条目不是自己", all(row["id"] != "evt-1002" for row in related))
    check("不存在的条目返回空", asyncio.run(related_repo.related_items(None, "nope")) == [])
    item_guides = asyncio.run(related_repo.related_guides(None, "ntc-2005", limit=3))
    check("条目能取到相关指南", any(row["slug"] == "archive-transfer" or row["category"] == "academics" for row in item_guides), str(item_guides)[:120])
    guide_items_fallback = asyncio.run(related_repo.items_for_guide(None, "library-borrow", limit=4))
    check("指南能取到相关条目", len(guide_items_fallback) >= 1, str(len(guide_items_fallback)))
    check("不存在的指南返回空", asyncio.run(related_repo.items_for_guide(None, "nope")) == [])

    print("== 9. 接线与文件 ==")
    items_py = (ROOT / "apps/api/app/routers/items.py").read_text(encoding="utf-8")
    guides_py = (ROOT / "apps/api/app/routers/guides.py").read_text(encoding="utf-8")
    schemas_py = (ROOT / "apps/api/app/schemas.py").read_text(encoding="utf-8")
    check("条目路由有 /related", '"/items/{item_id}/related"' in items_py)
    check("条目路由有 /guides", '"/items/{item_id}/guides"' in items_py)
    check("指南路由有 /related", '"/{slug}/related"' in guides_py)
    check("schema 有 RelatedItem", "class RelatedItem(Item)" in schemas_py)
    check("schema 有 RelatedGuide", "class RelatedGuide(Guide)" in schemas_py)
    check("推荐理由字段存在", "reason: str" in schemas_py)
    check("服务文件存在", (ROOT / "apps/api/app/services/related.py").is_file())
    check("取数文件存在", (ROOT / "apps/api/app/db/related_repo.py").is_file())

    total = PASSED + len(FAILED)
    print()
    print(f"相关推荐自检：{PASSED}/{total} 通过")
    print("\n11) 同校区推荐")
    from app.services import related as rel

    now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone(timedelta(hours=8)))
    pool = [
        {"id": "x1", "campus": "jiulonghu", "kind": "event", "status": "published", "title": "晚场讲座", "starts_at": "2026-12-09T19:00:00+08:00"},
        {"id": "x2", "campus": "jiulonghu", "kind": "event", "status": "published", "title": "明天沙龙", "starts_at": "2026-12-06T14:00:00+08:00"},
        {"id": "x3", "campus": "jiulonghu", "kind": "notice", "status": "published", "title": "教务通知", "published_at": "2026-12-03T09:00:00+08:00"},
        {"id": "x4", "campus": "sipailou", "kind": "event", "status": "published", "title": "牌区活动", "starts_at": "2026-12-07T19:00:00+08:00"},
        {"id": "x5", "campus": "jiulonghu", "kind": "event", "status": "published", "title": "已结束", "starts_at": "2026-11-01T19:00:00+08:00"},
        {"id": "x6", "campus": "jiulonghu", "kind": "event", "status": "hidden", "title": "被隐藏", "starts_at": "2026-12-08T19:00:00+08:00"},
        {"id": "x7", "campus": "jiulonghu", "kind": "event", "status": "published", "title": "自己", "starts_at": "2026-12-07T19:00:00+08:00"},
    ]
    target = pool[-1]
    picked = rel.nearby(target, pool, limit=3, now=now)
    ids = [row["id"] for row in picked]
    check("同校区只留本校", "x4" not in ids)
    check("排除自己", "x7" not in ids)
    check("排除隐藏", "x6" not in ids)
    check("未开始活动在前", ids[:2] == ["x2", "x1"])
    check("通知补位", "x3" in ids)
    check("理由写同校区", picked[0]["reason"].startswith("同校区"))
    check("无校区返回空", rel.nearby({"id": "z", "campus": ""}, pool) == [])

    repo_src = (ROOT / "apps/api/app/db/related_repo.py").read_text(encoding="utf-8")
    router_src = (ROOT / "apps/api/app/routers/items.py").read_text(encoding="utf-8")
    page_src = (ROOT / "apps/web/app/item/[id]/page.tsx").read_text(encoding="utf-8")
    check("仓库有同校区取数", "async def nearby_items" in repo_src)
    check("路由挂载同校接口", "/items/{item_id}/nearby" in router_src)
    check("详情页有同校区块", "同校区还有什么" in page_src and "getNearbyItems" in page_src)

    total = PASSED + len(FAILED)
    print()
    print(f"相关推荐自检：{PASSED}/{total} 通过")
    for entry in FAILED:
        print(f"  FAIL {entry}")
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
