"""官网适配器自检：解析、过滤、入库链路、CLI 接线。

默认**不联网**（用 `tests/fixtures/jwc_index.html` 这份真实抓取的首页）；加 `--live`
才会真的请求 `jwc.seu.edu.cn`，用于人工确认真实站点没改结构。
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
API_DIR = HERE.parents[1]
ROOT = API_DIR.parents[0]
FIXTURE = API_DIR / "tests" / "fixtures" / "jwc_index.html"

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

    cli = (API_DIR / "app" / "ingest" / "run.py").read_text(encoding="utf-8")
    for token in ('--source', "--limit", "adapters.collect", "report.rejected.extend"):
        check(token in cli, f"CLI 接线：{token}")
    check("fetch_html" in (API_DIR / "app" / "ingest" / "adapters.py").read_text(encoding="utf-8"), "适配器有抓取函数")

    if "--live" in sys.argv:
        docs, rejected = adapters.collect(limit=2)
        check(len(docs) >= 1, "联网抓取拿到条目", f"{len(docs)} 条，拒绝 {rejected[:1]}")
        if docs:
            check(docs[0].title != "", "联网条目有标题")
            check(docs[0].html != "", "联网条目抓到了详情页")

    print(f"通过 {len(PASSED)} 项")
    for label in FAILED:
        print(f"  ✗ {label}")
    if FAILED:
        return 1
    print("官网适配器自检：全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
