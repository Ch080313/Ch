"""iCalendar（RFC 5545）生成：日历订阅与单条活动导出。

为什么自己写而不是装 `ics` / `vobject`：本机无网络、无依赖，而 ICS 是纯文本格式，
自己实现反而能保证「同一份代码在离线自检里被逐字节断言」。生产环境若换库，
只需保持 `calendar()` / `event_block()` 的签名。

要点（容易踩）：
- 行尾必须是 CRLF；单行不超过 75 字节（UTF-8 计），超长要折叠并在续行前加空格；
- 文本里的 `\\` `;` `,` 和换行必须转义；
- 时间统一带 `TZID=Asia/Shanghai`，同时提供 VTIMEZONE，否则 Outlook 会按 UTC 显示；
- UID 必须稳定（同一条目同一场次重复导出不能变），否则客户端会生成重复日程。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

TZID = "Asia/Shanghai"
PRODID = "-//nicheknow//泥车知道//CN"
DOMAIN = "nicheknow.cn"
DEFAULT_MINUTES = 120


# ---------- 转义与折叠 ----------


def escape_text(value: str) -> str:
    """RFC 5545 §3.3.11：反斜杠、分号、逗号、换行都要转义。"""
    if not value:
        return ""
    out = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return out.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")


def fold(line: str, limit: int = 75) -> str:
    """按 UTF-8 字节折叠，续行以单个空格开头（不计入 75 字节）。"""
    if len(line.encode("utf-8")) <= limit:
        return line

    # 首行最多 limit 字节；续行前面要多一个空格，因此正文最多 limit - 1 字节。
    chunks: list[str] = []
    current = ""
    used = 0
    for ch in line:
        size = len(ch.encode("utf-8"))
        budget = limit if not chunks else limit - 1
        if current and used + size > budget:
            chunks.append(current)
            current = ch
            used = size
        else:
            current += ch
            used += size
    if current:
        chunks.append(current)
    return "\r\n ".join(chunks)


# ---------- 时间 ----------


def parse_dt(value: str | None) -> datetime | None:
    """解析 `2026-12-05T19:00:00+08:00` / `2026-12-05 19:00` / `2026-12-05`。"""
    if not value:
        return None
    text = str(value).strip().replace(" ", "T", 1) if " " in str(value) else str(value).strip()
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        try:
            return datetime.combine(date.fromisoformat(text), datetime.min.time())
        except ValueError:
            return None
    return parsed


def fmt_local(dt: datetime) -> str:
    """本地时间格式，不带时区（时区由 TZID 声明）。"""
    return dt.strftime("%Y%m%dT%H%M%S")


# ---------- 事件 ----------


@dataclass
class CalendarEvent:
    """一场活动（一个 VEVENT）。"""

    uid: str
    start: datetime
    end: datetime | None
    summary: str
    description: str = ""
    location: str = ""
    url: str = ""
    categories: list[str] = field(default_factory=list)
    status: str = "CONFIRMED"

    def end_or_default(self) -> datetime:
        return self.end or (self.start + timedelta(minutes=DEFAULT_MINUTES))

    def block(self, now: datetime) -> list[str]:
        lines = ["BEGIN:VEVENT", f"UID:{self.uid}", f"DTSTAMP:{_utc_stamp(now)}"]
        lines.append(f"DTSTART;TZID={TZID}:{fmt_local(self.start)}")
        lines.append(f"DTEND;TZID={TZID}:{fmt_local(self.end_or_default())}")
        lines.append(f"SUMMARY:{escape_text(self.summary)}")
        if self.location:
            lines.append(f"LOCATION:{escape_text(self.location)}")
        if self.description:
            lines.append(f"DESCRIPTION:{escape_text(self.description)}")
        if self.url:
            lines.append(f"URL:{self.url}")
        if self.categories:
            lines.append("CATEGORIES:" + ",".join(escape_text(c) for c in self.categories))
        lines.append(f"STATUS:{self.status}")
        lines.append("TRANSP:OPAQUE")
        lines.append("END:VEVENT")
        return lines


def _utc_stamp(now: datetime) -> str:
    from datetime import timezone

    if now.tzinfo is None:
        return now.strftime("%Y%m%dT%H%M%SZ")
    return now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def make_event(
    *,
    event_id: str,
    item_id: str,
    start_at: str | None,
    end_at: str | None,
    title: str,
    summary: str = "",
    venue: str = "",
    campus: str = "",
    organizer: str = "",
    category_name: str = "",
    source_url: str = "",
) -> CalendarEvent | None:
    """把一行场次数据转成 VEVENT；没有开始时间就返回 None（通知类没有场次）。"""
    start = parse_dt(start_at)
    if start is None:
        return None
    end = parse_dt(end_at)

    location = " · ".join(part for part in (campus, venue) if part)
    description_parts = [summary] if summary else []
    if organizer:
        description_parts.append(f"主办：{organizer}")
    if source_url:
        description_parts.append(f"原文：{source_url}")

    return CalendarEvent(
        uid=f"{event_id}@{DOMAIN}",
        start=start,
        end=end,
        summary=title,
        description="\n".join(description_parts),
        location=location,
        url=source_url or f"https://{DOMAIN}/item/{item_id}",
        categories=[category_name] if category_name else [],
    )


# ---------- 日历 ----------


def vtimezone_lines() -> list[str]:
    """固定 +08:00：中国自 1991 年后不再实行夏令时。"""
    return [
        "BEGIN:VTIMEZONE",
        f"TZID:{TZID}",
        "BEGIN:STANDARD",
        "DTSTART:19700101T000000",
        "TZOFFSETFROM:+0800",
        "TZOFFSETTO:+0800",
        "TZNAME:CST",
        "END:STANDARD",
        "END:VTIMEZONE",
    ]


def calendar(
    events: list[CalendarEvent],
    *,
    name: str = "泥车知道 · 东南大学校园活动",
    now: datetime | None = None,
) -> str:
    """生成完整日历文本（CRLF 行尾，可直接下载为 .ics）。"""
    stamp = now or datetime.now().astimezone()
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_text(name)}",
        f"X-WR-TIMEZONE:{TZID}",
        f"X-WR-DESCRIPTION:{escape_text('东南大学校园信息聚合（非官方）。活动时间以主办方公告为准。')}",
    ]
    lines += vtimezone_lines()
    for event in events:
        lines += event.block(stamp)
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"
