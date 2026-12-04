"""第 8 步自检：站点地图 / robots / 结构化数据。

跑法（工作目录 apps/api）：
    python tools/verify_seo.py

只依赖标准库：用 xml.etree 真解析生成的 sitemap（能抓到未转义字符导致的整份失效），
再对 Web 侧文件做静态断言（本机没有 Node 工具链，编译验证不可用）。
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # nicheknow/
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.db import seed_data  # noqa: E402
from app.services.seo import build_robots, build_sitemap  # noqa: E402

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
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
    items = [dict(row) for row in seed_data.ITEMS_RAW]
    body = build_sitemap(items, today=date(2026, 12, 3))
    print("\n[sitemap 结构]")
    try:
        root = ET.fromstring(body)
        check("XML 可解析", True)
    except ET.ParseError as exc:  # pragma: no cover - 只在回归时触发
        check("XML 可解析", False, str(exc))
        return 1

    check("根元素是 urlset", root.tag == "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset", root.tag)
    urls = root.findall("s:url", NS)
    check("条目数 = 4 静态 + 12 分类 + 14 条目", len(urls) == 4 + 12 + len(items), str(len(urls)))

    locs = [u.findtext("s:loc", default="", namespaces=NS) for u in urls]
    check("首页在首", locs[0] == "https://nicheknow.cn/", locs[0])
    for path in ("/search", "/calendar", "/about"):
        check(f"包含 {path}", f"https://nicheknow.cn{path}" in locs)
    for row in seed_data.CATEGORIES_RAW:
        check(f"分类 {row['slug']}", f"https://nicheknow.cn/category/{row['slug']}" in locs)
    first = items[0]["id"]
    check("包含条目详情", f"https://nicheknow.cn/item/{first}" in locs)

    print("\n[sitemap 字段]")
    home = urls[0]
    check("首页 priority=1.0", home.findtext("s:priority", namespaces=NS) == "1.0")
    check("首页 changefreq=daily", home.findtext("s:changefreq", namespaces=NS) == "daily")
    check("lastmod 为 YYYY-MM-DD", bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", home.findtext("s:lastmod", default="", namespaces=NS))))
    detail = [u for u in urls if (u.findtext("s:loc", default="", namespaces=NS) or "").endswith(f"/item/{first}")][0]
    check("详情 link 用已发布日", detail.findtext("s:lastmod", namespaces=NS) == "2026-11-28", detail.findtext("s:lastmod", namespaces=NS))

    print("\n[sitemap 转义]")
    tricky = build_sitemap(
        [{"id": "evt-&<x>", "published_at": "2026-12-01T10:00:00+08:00"}],
        today=date(2026, 12, 3),
    )
    check("& 被转义", "evt-&amp;&lt;x&gt;" in tricky)
    check("无裸 &", "evt-&<x>" not in tricky)
    ET.fromstring(tricky)
    check("含特殊字符仍可解析", True)
    dirty = build_sitemap([{"id": "evt-9", "published_at": "not-a-date"}], today=date(2026, 12, 3))
    check("脏日期回落今天", "<lastmod>2026-12-03</lastmod>" in dirty)
    check("缺 id 的条目被跳过", build_sitemap([{"id": None}], today=date(2026, 12, 3)).count("<url>") == 16)

    print("\n[robots]")
    robots = build_robots()
    check("User-agent 通配", "User-agent: *" in robots)
    for path in ("/v1/me", "/report", "/mine", "/admin"):
        check(f"Disallow {path}", f"Disallow: {path}" in robots)
    check("指向 sitemap", "Sitemap: https://nicheknow.cn/v1/sitemap.xml" in robots)
    check("allow_admin 时不屏蔽 /admin", "Disallow: /admin" not in build_robots(allow_admin=True))
    check("以换行结尾", robots.endswith("\n"))

    print("\n[Web 接入]")
    config = (ROOT / "apps" / "web" / "next.config.ts").read_text(encoding="utf-8")
    check("rewrite /sitemap.xml", 'source: "/sitemap.xml"' in config and "/v1/sitemap.xml" in config)
    check("rewrite /robots.txt", 'source: "/robots.txt"' in config and "/v1/robots.txt" in config)

    page = (ROOT / "apps" / "web" / "app" / "item" / "[id]" / "page.tsx").read_text(encoding="utf-8")
    check("详情页有 canonical", 'canonical: `/item/${item.id}`' in page)
    check("详情页有 JSON-LD", 'type="application/ld+json"' in page)
    check("JSON-LD 用 Event", '"@type": item.kind === "event" ? "Event" : "Article"' in page)
    check("JSON-LD 离线活动类型", "OfflineEventAttendanceMode" in page)
    check("JSON-LD 转义 <", 'replace(/</g, "\\\\u003c")' in page)
    check("OpenGraph 站点名", "siteName: SITE_NAME" in page)

    print("\n[办事指南收录]")
    from app.db.guide_seed import GUIDES_RAW  # noqa: PLC0415
    from app.services.seo import build_sitemap as build2  # noqa: PLC0415

    with_guides = build2(items, guides=GUIDES_RAW, today=date(2026, 12, 3))
    g_root = ET.fromstring(with_guides)
    locs = [el.text or "" for el in g_root.findall("s:url/s:loc", NS)]
    guide_locs = [loc for loc in locs if "/guides/" in loc]
    check("指南都被收录", len(guide_locs) == len(GUIDES_RAW), f"{len(guide_locs)} vs {len(GUIDES_RAW)}")
    joined = " ".join(guide_locs)
    check("指南链接用 slug", all(g["slug"] in joined for g in GUIDES_RAW))
    check("链接无重复", len(locs) == len(set(locs)), str(len(locs) - len(set(locs))))
    check("指南权重 0.7", with_guides.count("<priority>0.7</priority>") >= len(GUIDES_RAW))
    check("指南带 lastmod", all(g["updated_at"][:10] in with_guides for g in GUIDES_RAW))
    check("没有 slug 的指南被跳过", build2(items, guides=[{"title": "无 slug"}]).count("/guides/") == 0)
    check("不传 guides 时不出现指南", "/guides/" not in body)

    router_src = (ROOT / "apps/api/app/routers/seo.py").read_text(encoding="utf-8")
    check("路由取指南数据", "guide_repo.list_guides" in router_src)
    check("路由把 guides 传进去", "guides=guides" in router_src)

    print(f"\n结果：{PASSED} 项通过，{len(FAILED)} 项失败")
    for name in FAILED:
        print(f"  - {name}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
