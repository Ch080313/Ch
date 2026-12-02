"""用标准库验证采集流水线：解析、分类、时间、合规、去重、入库。

用法：python apps/api/tools/verify_ingest.py
"""

from __future__ import annotations

import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

from app.db import sql  # noqa: E402
from app.ingest import dedup, fixtures, normalize, policy  # noqa: E402
from app.ingest import pipeline, run  # noqa: E402
from app.ingest.pipeline import RawDoc  # noqa: E402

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


def main() -> int:
    sources = run.sources_map()
    docs = fixtures.load_docs()
    check("夹具篇数", len(docs), 2)

    rows, events, report = pipeline.process(docs, sources, [])
    check("全部通过合规", (len(report.accepted), len(report.rejected)), (2, 0))
    check("两条均已发布（A 级来源）", len(report.drafts), 0)

    by_category = {row["category"]: row for row in rows}
    lecture = by_category.get("lectures", {})
    notice = by_category.get("academics", {})

    print("1) 讲座：分类、时间、校区、报名、标签")
    check("讲座分类", lecture.get("category"), "lectures")
    check("讲座类型", lecture.get("kind"), "event")
    check("开始时间", lecture.get("starts_at"), "2026-12-09T19:00:00+0800")
    check("发布时间", lecture.get("published_at"), "2026-12-01T00:00:00+0800")
    check("校区", lecture.get("campus"), "jiulonghu")
    check("地点", "教一" in str(lecture.get("venue")), True)
    check("需报名", lecture.get("need_signup"), 1)
    check("标签含讲座", "讲座" in str(lecture.get("tags")), True)
    check("来源 A 级官方", lecture.get("is_official"), 1)

    print("2) 通知：分类、无开始时间、校区、摘要长度")
    check("通知分类", notice.get("category"), "academics")
    check("通知类型", notice.get("kind"), "notice")
    check("通知不含开始时间", notice.get("starts_at"), None)
    check("通知发布时间", notice.get("published_at"), "2026-12-02T00:00:00+0800")
    check("通知校区", notice.get("campus"), "sipailou")
    check("摘要长度 ≤200", len(str(notice.get("summary"))) <= 200, True)
    check("摘要已去 HTML", "<" in str(notice.get("summary")), False)

    print("3) 场次")
    check("场次数", len(events), 1)
    check("场次日期", events[0]["occur_date"] if events else None, "2026-12-09")

    print("4) 去重")
    rows2, events2, report2 = pipeline.process(docs, sources, [(r["id"], r["title"]) for r in rows])
    check("重复运行不新增", (len(rows2), len(events2)), (0, 0))
    check("重复被识别", len(report2.duplicates), 2)
    check("近似标题判重", dedup.is_duplicate(
        "学术讲座：大模型驱动的城市计算与治理（更新）",
        "学术讲座：大模型驱动的城市计算与治理",
    ), True)
    check("无关标题不判重", dedup.is_duplicate(
        "关于 2027 年元旦放假安排的通知",
        "学术讲座：大模型驱动的城市计算与治理",
    ), False)

    print("5) 合规拒绝")
    personal = dict(sources["seu_cs"], platform="personal_wechat")
    check("个人公众号被拒", policy.check_source(personal) is not None, True)
    check("社交平台链接被拒", policy.check_url("https://weibo.com/12345/abc") is not None, True)
    check("正常官网链接通过", policy.check_url("https://cs.seu.edu.cn/a/b.htm"), None)

    bad_doc = RawDoc(source_id="unknown_source", url="https://example.com/x", html="<p>测试标题内容</p>")
    _, _, report3 = pipeline.process([bad_doc], sources, [])
    check("未登记来源被拒", len(report3.rejected), 1)

    print("6) 时间解析")
    check("中文日期+时间", normalize.parse_datetime_cn("讲座时间：2026年12月9日（周三）19:00"),
          datetime(2026, 12, 9, 19, 0, tzinfo=normalize.CST))
    check("ISO 日期+时间", normalize.parse_datetime_cn("2026-12-09 09:30 开始"),
          datetime(2026, 12, 9, 9, 30, tzinfo=normalize.CST))
    check("无时间返回 None", normalize.parse_datetime_cn("请关注后续通知"), None)

    print("7) CLI 端到端（工作区内临时 sqlite，避开系统 Temp 的权限限制）")
    tmp_dir = Path(__file__).resolve().parent / ".tmp-verify"
    tmp_dir.mkdir(exist_ok=True)
    db = tmp_dir / "dev.db"
    if db.exists():
        db.unlink()
    try:
        code1 = run.main(["--fixture", "--db", str(db)])
        check("首次运行退出码", code1, 0)
        code2 = run.main(["--fixture", "--db", str(db)])
        check("二次运行退出码", code2, 0)

        import sqlite3

        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        check("库内条目数", conn.execute("SELECT COUNT(*) c FROM items").fetchone()["c"], 2)
        check("库内场次数", conn.execute("SELECT COUNT(*) c FROM events").fetchone()["c"], 1)
        check("来源关联数", conn.execute("SELECT COUNT(*) c FROM item_sources").fetchone()["c"], 2)
        hit = conn.execute(*sql.list_items(q="讲座", limit=5, offset=0)).fetchall()
        check("入库后可被搜索命中", len(hit), 1)
        check("搜索命中标题", "讲座" in hit[0]["title"] if hit else False, True)
        conn.close()

        from app import worker

        summary = worker.run_once(db)
        check("worker 一轮不重复入库", (summary["accepted"], summary["duplicates"]), (0, 2))
        check("worker 摘要字段完整", sorted(summary), ["accepted", "drafts", "duplicates", "items", "processed", "rejected"])
    finally:
        import shutil

        shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"\n通过 {PASS} 项，失败 {FAIL} 项")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
