"""日历订阅（.ics）与订阅提醒的离线自检。

本机没有 SQLAlchemy / FastAPI / 网络，但 `app/services/ics.py`、`app/db/feed_sql.py`、
`app/db/notify_sql.py` 全是标准库 + 字符串 SQL，所以可以：

1. 逐字节断言 ICS 的转义、折叠、CRLF、时区、UID 稳定性，并做一次「展开→解析」往返；
2. 用 sqlite3 真跑日历/提醒的 SQL（区间、分类、校区、关键词、场次）；
3. 真跑 `notifications` 表的幂等去重、未读数、已读。

用法：python apps/api/tools/verify_calendar.py
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

from app.db import feed_sql, notify_sql, seed_rows, user_memory  # noqa: E402
from app.services import ics, reminder  # noqa: E402

SCHEMA_PATH = API_DIR / "app" / "db" / "schema.sql"
TZ = "+08:00"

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


def ok(label: str, condition: bool) -> None:
    check(label, bool(condition), True)


def rows(conn: sqlite3.Connection, statement: tuple[str, dict[str, object]]) -> list[sqlite3.Row]:
    query, params = statement
    return conn.execute(query, params).fetchall()


def build_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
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


def unfold(text: str) -> list[str]:
    """把 ICS 的折行还原成逻辑行。"""
    logical: list[str] = []
    for raw in text.split("\r\n"):
        if raw.startswith(" ") and logical:
            logical[-1] += raw[1:]
        elif raw:
            logical.append(raw)
    return logical


def fields(logical: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in logical:
        if ":" not in line:
            continue
        name = line.partition(":")[0].split(";")[0]
        out.setdefault(name, []).append(line)
    return out


def main() -> int:
    print("== 1. ICS 转义 ==")
    check("反斜杠", ics.escape_text("a\\b"), "a\\\\b")
    check("分号", ics.escape_text("a;b"), "a\\;b")
    check("逗号", ics.escape_text("a,b"), "a\\,b")
    check("换行", ics.escape_text("a\nb"), "a\\nb")
    check("CRLF 换行", ics.escape_text("a\r\nb"), "a\\nb")
    check("空串", ics.escape_text(""), "")

    print("\n== 2. 折叠 ==")
    short = "SUMMARY:短标题"
    check("短行不折叠", ics.fold(short), short)
    long_line = "DESCRIPTION:" + "东南大学校园活动信息聚合" * 8
    folded = ics.fold(long_line)
    parts = folded.split("\r\n")
    ok("折叠后每行 ≤75 字节", all(len(p.encode("utf-8")) <= 75 for p in parts))
    ok("续行以空格开头", all(p.startswith(" ") for p in parts[1:]))
    check("展开可还原", unfolded_ok := "".join([parts[0]] + [p[1:] for p in parts[1:]]), long_line)
    ok("展开等于原文", unfolded_ok == long_line)

    print("\n== 3. 时间解析 ==")
    check("ISO 带时区", ics.parse_dt("2026-12-05T19:00:00+08:00"), datetime.fromisoformat("2026-12-05T19:00:00+08:00"))
    spaced = ics.parse_dt("2026-12-05 19:00")
    check("空格分隔", spaced.strftime("%H:%M") if spaced else None, "19:00")
    date_only = ics.parse_dt("2026-12-05")
    check("纯日期", date_only.strftime("%Y-%m-%d") if date_only else None, "2026-12-05")
    check("空值", ics.parse_dt(None), None)
    check("非法值", ics.parse_dt("不是时间"), None)

    print("\n== 4. 单场活动 ==")
    event = ics.make_event(
        event_id="occ-1001",
        item_id="evt-1001",
        start_at="2026-12-05T19:00:00+08:00",
        end_at="2026-12-05T20:30:00+08:00",
        title="人工智能与城市计算，从大模型到城市治理",
        summary="计算机学院讲座",
        venue="教三-105",
        campus="九龙湖校区",
        organizer="计算机科学与工程学院",
        category_name="讲座",
        source_url="https://example.seu.edu.cn/news/1001",
    )
    assert event is not None
    check("UID 稳定", event.uid, "occ-1001@nicheknow.cn")
    check("无开始时间返回 None", ics.make_event(event_id="x", item_id="y", start_at=None, end_at=None, title="t"), None)
    check("地点拼接", event.location, "九龙湖校区 · 教三-105")
    ok("描述含主办", "主办：计算机科学与工程学院" in event.description)
    ok("描述含原文", "https://example.seu.edu.cn/news/1001" in event.description)

    no_end = ics.make_event(event_id="occ-9", item_id="evt-9", start_at="2026-12-09T19:00:00+08:00", end_at=None, title="t")
    assert no_end is not None
    check("无结束时间默认 2 小时", ics.fmt_local(no_end.end_or_default()), "20261209T210000")

    print("\n== 5. 日历输出 ==")
    other = ics.make_event(event_id="occ-1003", item_id="evt-1003", start_at="2026-12-06T09:00:00+08:00", end_at="2026-12-06T17:00:00+08:00", title="社团招新; 百团大战", category_name="社团招新")
    assert other is not None
    now = datetime.fromisoformat(f"2026-12-04T12:00:00{TZ}")
    text = ics.calendar([event, other], now=now)

    ok("以 BEGIN:VCALENDAR 开头", text.startswith("BEGIN:VCALENDAR\r\n"))
    ok("以 END:VCALENDAR 结尾", text.endswith("END:VCALENDAR\r\n"))
    check("无裸换行", text.count("\n"), text.count("\r\n"))
    ok("VERSION", "VERSION:2.0" in text)
    ok("PRODID", "PRODID:-//nicheknow//泥车知道//CN" in text)
    ok("VTIMEZONE", "BEGIN:VTIMEZONE" in text and "TZID:Asia/Shanghai" in text)
    ok("时区偏移", "TZOFFSETFROM:+0800" in text and "TZOFFSETTO:+0800" in text)
    check("VEVENT 数量", text.count("BEGIN:VEVENT"), 2)
    ok("DTSTART 带 TZID", "DTSTART;TZID=Asia/Shanghai:20261205T190000" in text)
    ok("DTEND 带 TZID", "DTEND;TZID=Asia/Shanghai:20261205T203000" in text)
    ok("DTSTAMP 为 UTC", "DTSTAMP:20261204T040000Z" in text)
    ok("所有物理行 ≤75 字节", all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n")))

    logical = unfold(text)
    parsed = fields(logical)
    ok("标题全角逗号不转义", "SUMMARY:人工智能与城市计算，从大模型到城市治理" in parsed["SUMMARY"])
    ok("标题分号转义", "SUMMARY:社团招新\\; 百团大战" in parsed["SUMMARY"])
    ok("CATEGORIES", "CATEGORIES:讲座" in text)
    ok("STATUS", "STATUS:CONFIRMED" in text)
    ok("URL 指向详情页", "URL:https://example.seu.edu.cn/news/1001" in text)

    check("往返 SUMMARY 数量", len(parsed["SUMMARY"]), 2)
    event_start = [line for line in parsed["DTSTART"] if "TZID=Asia/Shanghai" in line]
    check("往返 DTSTART", event_start[0] if event_start else None, "DTSTART;TZID=Asia/Shanghai:20261205T190000")
    ok("往返后行数合理", len(logical) < len(text.split("\r\n")))

    empty = ics.calendar([], now=now)
    ok("空日历仍合法", empty.startswith("BEGIN:VCALENDAR") and empty.endswith("END:VCALENDAR\r\n"))

    print("\n== 6. 日历 SQL ==")
    conn = build_db()
    start_date, end_date = "2026-12-01", "2026-12-31"
    all_rows = rows(conn, feed_sql.events_in_range(start_date, end_date))
    check("区间内场次", len(all_rows), 7)
    lectures = rows(conn, feed_sql.events_in_range(start_date, end_date, category="lectures"))
    check("分类过滤", len(lectures), 1)
    check("分类过滤标题", lectures[0]["title"], "人工智能与城市计算：从大模型到城市治理")
    campus_rows = rows(conn, feed_sql.events_in_range(start_date, end_date, campus="jiulonghu"))
    ok("校区过滤非空", len(campus_rows) >= 1)
    keyword_rows = rows(conn, feed_sql.events_in_range(start_date, end_date, keyword="话剧"))
    check("关键词过滤", len(keyword_rows), 1)
    check("关键词命中标题", keyword_rows[0]["item_id"], "evt-1006")
    check("关键词空结果", len(rows(conn, feed_sql.events_in_range(start_date, end_date, keyword="不存在的词"))), 0)

    item_rows = rows(conn, feed_sql.item_events("evt-1002"))
    check("单条目多场次", len(item_rows), 2)
    check("场次按时间排序", [r["occur_date"] for r in item_rows], ["2026-12-20", "2026-12-21"])
    check("未知条目无场次", len(rows(conn, feed_sql.item_events("no-such"))), 0)

    window = rows(conn, feed_sql.upcoming_events("2026-12-05T00:00:00+08:00", "2026-12-06T00:00:00+08:00"))
    check("24 小时窗口", len(window), 1)
    check("窗口命中 evt-1001", window[0]["item_id"], "evt-1001")

    header = rows(conn, feed_sql.item_header("evt-1001"))
    check("条目头信息", header[0]["title"][:4], "人工智能")

    print("\n== 7. 提醒匹配 ==")
    row_1001 = {
        "event_id": "occ-1001",
        "item_id": "evt-1001",
        "occur_date": "2026-12-05",
        "start_at": "2026-12-05T19:00:00+08:00",
        "title": "人工智能与城市计算：从大模型到城市治理",
        "summary": "计算机学院讲座",
        "category": "lectures",
        "venue": "教三-105",
        "campus": "jiulonghu",
        "organizer": "计算机科学与工程学院",
        "need_signup": 0,
    }
    ok("分类命中", reminder.matches({"category": "lectures"}, row_1001))
    ok("分类不命中", not reminder.matches({"category": "arts"}, row_1001))
    ok("校区命中", reminder.matches({"campus": "jiulonghu"}, row_1001))
    ok("校区不命中", not reminder.matches({"campus": "sipailou"}, row_1001))
    ok("关键词命中标题", reminder.matches({"keyword": "人工智能"}, row_1001))
    ok("关键词命中主办", reminder.matches({"keyword": "计算机学院"}, row_1001))
    ok("关键词不命中", not reminder.matches({"keyword": "音乐会"}, row_1001))
    ok("空条件全命中", reminder.matches({}, row_1001))

    body = reminder.describe(row_1001)
    ok("正文含时间", "2026-12-05 19:00" in body)
    ok("正文含地点", "jiulonghu" in body and "教三-105" in body)
    ok("正文不含报名（无需报名）", "需要报名" not in body)
    ok("需要报名时提示", "需要报名" in reminder.describe({**row_1001, "need_signup": 1}))

    print("\n== 8. 提醒任务（演示回落） ==")
    user_memory.reset()
    reminder.reset_memory()
    user_memory.add_subscription(
        "u-reminder",
        {"id": "sub-reminder", "category": "lectures", "campus": None, "keyword": None, "frequency": "daily", "is_active": 1, "created_at": f"2026-12-04T10:00:00{TZ}"},
    )
    fixed_now = datetime.fromisoformat(f"2026-12-05T00:00:00{TZ}")
    pending = __import__("asyncio").run(reminder.collect(None, now=fixed_now))
    check("待投递数量", len(pending), 1)
    check("待投递条目", pending[0]["event"]["item_id"], "evt-1001")

    import asyncio

    first = asyncio.run(reminder.run_digest(None, now=fixed_now))
    check("首轮新增", first["created"], 1)
    check("首轮跳过", first["skipped"], 0)
    check("窗口小时", first["window_hours"], 24)
    second = asyncio.run(reminder.run_digest(None, now=fixed_now))
    check("重跑不重复", second["created"], 0)
    check("重跑计为跳过", second["skipped"], 1)

    listed = asyncio.run(reminder.list_for_user(None, "u-reminder"))
    check("内存提醒条数", len(listed), 1)
    check("未读数", asyncio.run(reminder.unread_count(None, "u-reminder")), 1)
    ok("标记已读", asyncio.run(reminder.mark_read(None, "u-reminder", listed[0]["id"])))
    check("已读后未读数", asyncio.run(reminder.unread_count(None, "u-reminder")), 0)
    ok("重复标记返回 False", not asyncio.run(reminder.mark_read(None, "u-reminder", listed[0]["id"])))

    print("\n== 9. notifications 表 ==")
    conn.execute(
        "INSERT INTO users (id, client_id, email, display_name, digest_opt_in, created_at) VALUES (?, ?, NULL, '', 0, ?)",
        ("u-db", "client-db", f"2026-12-04T10:00:00{TZ}"),
    )
    conn.execute(
        "INSERT INTO subscriptions (id, user_id, category, campus, keyword, frequency, is_active, created_at) VALUES (?,?,?,?,?,?,1,?)",
        ("sub-db", "u-db", "lectures", None, None, "daily", f"2026-12-04T10:00:00{TZ}"),
    )
    conn.commit()

    insert_stmt = notify_sql.insert_notification(
        notification_id="ntf-1",
        user_id="u-db",
        subscription_id="sub-db",
        event_id="occ-1001",
        item_id="evt-1001",
        occur_date="2026-12-05",
        title="人工智能与城市计算：从大模型到城市治理",
        body=body,
        channel="inapp",
        now=f"2026-12-05T00:00:00{TZ}",
    )
    first_insert = conn.execute(*insert_stmt)
    check("首次插入行数", first_insert.rowcount, 1)
    second_insert = conn.execute(*insert_stmt)
    check("唯一索引去重", second_insert.rowcount, 0)
    conn.commit()

    unread = conn.execute(*notify_sql.unread_count("u-db")).fetchone()[0]
    check("未读数", unread, 1)
    listed_rows = conn.execute(*notify_sql.list_notifications("u-db")).fetchall()
    check("列表条数", len(listed_rows), 1)
    check("状态 pending", listed_rows[0]["status"], "pending")
    check("正文保留", "2026-12-05 19:00" in listed_rows[0]["body"], True)

    marked = conn.execute(*notify_sql.mark_read("u-db", "ntf-1", f"2026-12-05T09:00:00{TZ}"))
    check("标记已读", marked.rowcount, 1)
    check("已读时间", conn.execute("SELECT sent_at FROM notifications WHERE id = 'ntf-1'").fetchone()[0], f"2026-12-05T09:00:00{TZ}")
    check("已读后未读", conn.execute(*notify_sql.unread_count("u-db")).fetchone()[0], 0)
    check("重复已读", conn.execute(*notify_sql.mark_read("u-db", "ntf-1", f"2026-12-05T09:00:00{TZ}")).rowcount, 0)

    conn.execute(
        "INSERT INTO notifications (id, user_id, subscription_id, event_id, item_id, title, status) VALUES ('ntf-2','u-db','sub-db','occ-1002','evt-1002','x','pending')"
    )
    conn.commit()
    check("全部已读", conn.execute(*notify_sql.mark_all_read("u-db", f"2026-12-05T10:00:00{TZ}")).rowcount, 1)
    check("全部已读后未读", conn.execute(*notify_sql.unread_count("u-db")).fetchone()[0], 0)

    subs = conn.execute(*notify_sql.active_subscriptions()).fetchall()
    check("活跃订阅查询", len(subs), 1)

    try:
        conn.execute(
            "INSERT INTO notifications (id, user_id, item_id, title) VALUES ('ntf-3','no-user','evt-1001','x')"
        )
        fk_rejected = False
    except sqlite3.IntegrityError:
        fk_rejected = True
    check("外键拒绝未知用户", fk_rejected, True)
    conn.rollback()

    print(f"\n通过 {PASS} 项，失败 {FAIL} 项")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
