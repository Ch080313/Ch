"""官网适配器自检：解析、过滤、入库链路、CLI 接线。

默认**不联网**（用 `tests/fixtures/jwc_index.html` 这份真实抓取的首页）；加 `--live`
才会真的请求 `jwc.seu.edu.cn`，用于人工确认真实站点没改结构。
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
API_DIR = HERE.parents[1]
ROOT = API_DIR.parents[0]
FIXTURE = API_DIR / "tests" / "fixtures" / "jwc_index.html"
LIB_FIXTURE = API_DIR / "tests" / "fixtures" / "lib_index.html"
RADIO_FIXTURE = API_DIR / "tests" / "fixtures" / "radio_index.html"
CIVIL_FIXTURE = API_DIR / "tests" / "fixtures" / "civil_index.html"
PHYSICS_FIXTURE = API_DIR / "tests" / "fixtures" / "physics_index.html"

sys.path.insert(0, str(API_DIR))

from app.ingest import adapters, policy, policy as policy_mod  # noqa: E402
from app.ingest.pipeline import RawDoc, build_item  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(condition: bool, label: str, detail: str = "") -> None:
    if condition:
        PASSED.append(label)
    else:
        FAILED.append(f"{label} — {detail}")


def main() -> int:
    html = FIXTURE.read_text(encoding="utf-8")
    candidates = adapters.parse_jwc_list(html, "https://jwc.seu.edu.cn/")
    titles = [c.title for c in candidates]
    urls = [c.url for c in candidates]

    check(len(candidates) > 90, "首页能解析出足够多的条目", f"实际 {len(candidates)}")
    check(len(urls) == len(set(urls)), "URL 已去重", f"{len(urls)} vs {len(set(urls))}")
    hosts = {u.split("/")[2] for u in urls}
    check(all(u.startswith("https://") for u in urls), "链接已绝对化（均为 https）", str(sorted(hosts)))
    check(hosts <= {"jwc.seu.edu.cn", "mp.weixin.qq.com"}, "只出现官网与公众号两种主机", str(sorted(hosts)))
    check(sum(1 for u in urls if "jwc.seu.edu.cn" in u) > 90, "绝大多数是官网链接")
    check(all("/list.htm" not in u for u in urls), "分类入口未混进文章列表")
    check(any("中国大学MOOC" in t for t in titles), "抓到了真实标题")
    check(any("期末考试" in t for t in titles), "抓到了近期通知")

    dated = [c for c in candidates if c.published_at is not None]
    check(len(dated) > 80, "绝大多数条目解析出日期", f"{len(dated)}/{len(candidates)}")
    check(all(d.published_at.tzinfo is not None for d in dated), "日期带时区")
    check(
        all(abs((d.published_at.utcoffset() or datetime.now(timezone.utc).utcoffset()).total_seconds() - 28800) < 1 for d in dated),
        "时区是 +08:00",
    )
    newest = max(d.published_at for d in dated)
    check(newest.year >= 2026, "日期不是乱码/默认值", str(newest))

    # 公众号链接必须被策略挡住：适配器只是候选，最终由 policy 决定收不收
    wechat = [u for u in urls if "mp.weixin.qq.com" in u]
    check(bool(wechat), "列表里确实混有公众号链接（用来验证过滤有效）", str(len(wechat)))
    if wechat:
        check(all(policy.check_url(u) is not None for u in wechat), "公众号链接会被 policy 拒绝")

    check(policy.check_url("https://jwc.seu.edu.cn/2026/1202/c71422a591606/page.htm") is None, "官网文章链接被放行")

    # 用列表里第一条真实条目 + 一段详情页 HTML，走完整入库链路
    first = candidates[0]
    detail = f"""<html><head><title>{first.title}</title></head><body>
      <h1>{first.title}</h1>
      <p>发布时间：{first.published_at.strftime('%Y-%m-%d') if first.published_at else '2026-12-02'}</p>
      <p>各学院、各位同学：现将本学期课程学习安排通知如下，请于 12月10日 前完成选课。</p>
    </body></html>"""
    raw = RawDoc(source_id="seu_jwc", url=first.url, html=detail, title=first.title, published_at=first.published_at)
    row, reason = build_item(raw, {"name": "东南大学教务处", "tier": "A"})
    check(row is not None, "真实条目的详情能入库", str(reason))
    if row:
        check(row["source_id"] == "seu_jwc", "来源 id 正确")
        check(row["source_url"] == first.url, "原文链接保留")
        check(row["status"] == "published", "A 级来源直接发布", str(row["status"]))
        check(row["category"] in {"academics", "campus", "lectures", "careers", "arts", "skills", "life"},
              "分类落在 12 类内", str(row["category"]))
        check(row["published_at"].startswith(str(first.published_at.year)), "发布时间被沿用")

    table = adapters.sources()
    check("seu_jwc" in table, "适配器登记表含教务处")
    check(table["seu_jwc"]["list_url"].startswith("https://jwc.seu.edu.cn"), "登记表里的列表页地址正确")

    # —— 声明式多来源：图书馆页面的结构完全不同（a.name + span.time），同一引擎要能解析 ——
    lib_html = LIB_FIXTURE.read_text(encoding="utf-8")
    lib_rows = adapters.parse_list(lib_html, "https://lib.seu.edu.cn/", adapters.SPECS["seu_lib"])
    check(len(lib_rows) >= 12, "图书馆首页能解析出条目", f"实际 {len(lib_rows)}")
    check(all(c.url.startswith(("http://", "https://")) for c in lib_rows), "图书馆链接均为 http(s)")
    check(sum("/bencandy.php" in c.url for c in lib_rows) >= 14, "图书馆多数链接指向文章页")
    check(any("图书馆" in c.title for c in lib_rows), "图书馆标题非空且是中文")
    lib_dated = [c for c in lib_rows if c.published_at]
    check(len(lib_dated) >= 10, "图书馆条目能解析出月-日", f"{len(lib_dated)}/{len(lib_rows)}")
    check(all(c.published_at.year == 2026 for c in lib_dated), "只有月日时推断出年份")

    fixed = datetime(2026, 12, 4, tzinfo=timezone(timedelta(hours=8)))
    check(adapters.parse_date("2026-12-02") is not None, "完整日期可解析")
    check(adapters.parse_date("12-03", now=fixed).year == 2026, "当月月日推当年")
    check(adapters.parse_date("01-05", now=fixed).year == 2026, "更早的月日推当年")
    later = datetime(2027, 1, 3, tzinfo=timezone(timedelta(hours=8)))
    check(adapters.parse_date("12-28", now=later).year == 2026, "跨年月日推上一年")
    check(adapters.parse_date("", now=fixed) is None, "空日期返回 None")

    check(
        set(adapters.sources())
        == {"seu_jwc", "seu_lib", "seu_arch", "seu_radio", "seu_civil", "seu_cs", "seu_physics"},
        "登记表含七个来源",
        str(sorted(adapters.sources())),
    )
    check(adapters.sources()["seu_lib"]["name"] == "东南大学图书馆", "来源中文名正确")
    check(adapters.sources()["seu_arch"]["name"] == "东南大学建筑学院", "学院来源中文名正确")

    arch_html = (API_DIR / "tests" / "fixtures" / "seu_arch_index.html").read_text(encoding="utf-8")
    arch_rows = adapters.parse_list(arch_html, "https://arch.seu.edu.cn/", adapters.SPECS["seu_arch"])
    check(len(arch_rows) >= 25, "建筑学院能解析出条目", f"实际 {len(arch_rows)}")
    check(all(r.published_at is not None for r in arch_rows), "建筑学院每条都有日期")
    check(any("荣休教授" in r.title or "喜报" in r.title for r in arch_rows), "建筑学院标题正确")
    check(all(r.title.count(r.title[:6]) == 1 for r in arch_rows if len(r.title) > 8), "标题没有重复拼接")

    # —— 第 31 步：信息学院（dy 截断标题 + MM-DD）与土木学院（YYYY.MM.DD）——
    radio_html = RADIO_FIXTURE.read_text(encoding="utf-8")
    radio_rows = adapters.parse_list(radio_html, "https://radio.seu.edu.cn/", adapters.SPECS["seu_radio"])
    check(len(radio_rows) >= 20, "信息学院能解析出条目", f"实际 {len(radio_rows)}")
    check(len({r.url for r in radio_rows}) == len(radio_rows), "信息学院链接无重复")
    check(all(r.published_at is not None for r in radio_rows), "信息学院每条都有日期")
    check(all(r.published_at.year == 2026 for r in radio_rows), "信息学院 MM-DD 推对年份")
    truncated = [r for r in radio_rows if r.title.endswith("...")]
    check(len(truncated) <= 2, "信息学院标题基本完整（截断不超过 2 条）", f"{len(truncated)} 条截断")
    check(any("双选结果" in r.title for r in radio_rows), "信息学院抓到了完整标题")
    radio_hosts = {r.url.split("/")[2] for r in radio_rows}
    check(radio_hosts <= {"radio.seu.edu.cn", "mp.weixin.qq.com"}, "信息学院只有官网与公众号两种主机", str(sorted(radio_hosts)))
    check(any("mp.weixin.qq.com" in r.url for r in radio_rows), "信息学院列表混有公众号（用于验证过滤）")

    civil_html = CIVIL_FIXTURE.read_text(encoding="utf-8")
    civil_rows = adapters.parse_list(civil_html, "https://civil.seu.edu.cn/", adapters.SPECS["seu_civil"])
    check(len(civil_rows) >= 20, "土木学院能解析出条目", f"实际 {len(civil_rows)}")
    check(all(r.published_at is not None for r in civil_rows), "土木学院每条都有日期")
    check(all(not r.title.endswith("...") for r in civil_rows), "土木学院标题完整（无截断）")
    check(any("智慧建造" in r.title for r in civil_rows), "土木学院抓到了真实标题")
    civil_hosts = {r.url.split("/")[2] for r in civil_rows}
    check(civil_hosts <= {"civil.seu.edu.cn", "mp.weixin.qq.com"}, "土木学院只有官网与公众号", str(sorted(civil_hosts)))
    check(sum("civil.seu.edu.cn" in r.url for r in civil_rows) >= 15, "土木学院多数是官网文章")
    wechat_rows = [r for r in civil_rows if "mp.weixin.qq.com" in r.url]
    check(all(policy.check_url(r.url) for r in wechat_rows), "土木学院的公众号链接会被 policy 拒绝")

    from app.db.seed_data import SOURCES_RAW  # noqa: E402

    source_ids = {s["id"] for s in SOURCES_RAW}
    check("seu_radio" in source_ids and "seu_civil" in source_ids, "两个新来源已登记到种子")

    cli = (API_DIR / "app" / "ingest" / "run.py").read_text(encoding="utf-8")
    for token in ('--source', "--limit", "adapters.collect", "report.rejected.extend"):
        check(token in cli, f"CLI 接线：{token}")
    check("fetch_html" in (API_DIR / "app" / "ingest" / "adapters.py").read_text(encoding="utf-8"), "适配器有抓取函数")

    if "--live" in sys.argv:
        docs, rejected = adapters.collect("seu_jwc", limit=2)
        check(len(docs) >= 1, "联网抓取拿到条目", f"{len(docs)} 条，拒绝 {rejected[:1]}")
        if docs:
            check(docs[0].title != "", "联网条目有标题")
            check(docs[0].html != "", "联网条目抓到了详情页")
        lib_docs, lib_rejected = adapters.collect("seu_lib", limit=2)
        check(len(lib_docs) >= 1, "联网抓取图书馆条目", f"{len(lib_docs)} 条，拒绝 {lib_rejected[:1]}")
        if lib_docs:
            check(lib_docs[0].html != "", "图书馆条目抓到了详情页")

    # —— 第 52 步：计算机学院（首屏轮播卡片无日期，列表条目才带日期）——
    cs_html = (API_DIR / "tests" / "fixtures" / "cs_index.html").read_text(encoding="utf-8")
    cs_rows = adapters.parse_list(cs_html, "https://cs.seu.edu.cn/", adapters.SPECS["seu_cs"])
    check(len(cs_rows) >= 20, "计算机学院能解析出条目", f"实际 {len(cs_rows)}")
    check(all(r.published_at is not None for r in cs_rows), "计算机学院每条都有日期")
    check(len({r.url for r in cs_rows}) == len(cs_rows), "计算机学院无重复")
    check(cs_rows[0].published_at.strftime("%Y-%m-%d") == "2026-10-14", "计算机学院首条日期正确")
    check(
        all(h in {"cs.seu.edu.cn", "jwc.seu.edu.cn"} for h in {r.url.split("/")[2] for r in cs_rows}),
        "计算机学院只连本院与教务处",
    )
    check(any(r.title.endswith("...") for r in cs_rows), "计算机学院列表页确实有源站截断")
    adapter_src = (Path(__file__).resolve().parents[1] / "app/ingest/adapters.py").read_text(encoding="utf-8")
    check('title.endswith(("...", "…"))' in adapter_src, "截断标题会用详情页补全")

    # 物理学院：span.news_title / span.news_meta
    physics = adapters.parse_list(
        PHYSICS_FIXTURE.read_text(encoding="utf-8"),
        "https://physics.seu.edu.cn/",
        adapters.SPECS["seu_physics"],
    )
    p_urls = [c.url for c in physics]
    check(len(physics) >= 30, "物理学院解析出足够条目", f"实际 {len(physics)}")
    check(len(p_urls) == len(set(p_urls)), "物理学院 URL 去重", f"{len(p_urls)} vs {len(set(p_urls))}")
    check(all(c.published_at is not None for c in physics), "物理学院条目都带日期")
    check(all(getattr(c.published_at, "year", 0) == 2026 for c in physics), "物理学院年份解析正确")
    check(any("物理评论" in c.title for c in physics), "物理学院标题取到真实内容")
    check(
        all(u.split("/")[2].endswith("seu.edu.cn") or "mp.weixin.qq.com" in u for u in p_urls),
        "物理学院主机限定",
        str(sorted({u.split("/")[2] for u in p_urls})),
    )
    check(len([c for c in physics if c.title.endswith(("...", "…"))]) >= 1, "物理学院列表页有截断（由详情页补全）")

    print(f"通过 {len(PASSED)} 项")
    for label in FAILED:
        print(f"  ✗ {label}")
    if FAILED:
        return 1
    print("官网适配器自检：全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())