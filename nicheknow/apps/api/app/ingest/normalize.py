"""HTML/文本规范化与中文时间、地点解析（只用标准库）。"""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))

_TAG_RE = re.compile(r"<[^>]+>")
_HEAD_RE = re.compile(r"<head[^>]*>.*?</head>", re.S | re.I)
_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
_H1H2_RE = re.compile(r"<h([12])[^>]*>(.*?)</h\1>", re.S | re.I)
_BLOCK_RE = re.compile(r"</?(p|div|br|li|tr|h[1-6]|section|article)[^>]*>", re.I)
_WS_RE = re.compile(r"[\u3000\t\r\f\v ]+")

CAMPUS_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("四牌楼", "sipailou"),
    ("九龙湖", "jiulonghu"),
    ("丁家桥", "dingjiaqiao"),
    ("无锡", "wuxi"),
    ("苏州", "suzhou"),
    ("线上", "online"),
    ("腾讯会议", "online"),
    ("Zoom", "online"),
)

_DATE_PATTERNS = (
    # 2026年12月9日 19:00 / 2026年12月9日（周三）19:00-20:30
    re.compile(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日[^0-9]{0,8}(\d{1,2})[:：](\d{2})"),
    # 2026-12-09 19:00 / 2026/12/9 19:00
    re.compile(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})[ T]*(\d{1,2})[:：](\d{2})"),
    # 12月9日 19:00（默认当年）
    re.compile(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*日[^0-9]{0,8}(\d{1,2})[:：](\d{2})"),
)

_SIGNUP_HINTS = ("报名", "扫码", "登记", "预约", "抢票", "问卷", "限额")

VENUE_RE = re.compile(r"(?:地点|地址|venue)[:：]?\s*([^\n。；;]{2,60})", re.I)
ORGANIZER_RE = re.compile(r"(?:主办|承办|主办方|organizer)[:：]?\s*([^\n。；;]{2,40})", re.I)


def html_to_text(raw: str) -> str:
    """极简 HTML→文本：去掉 head/脚本/样式、块级标签换行、去标签、解实体。"""
    text = _HEAD_RE.sub(" ", raw)
    text = _SCRIPT_RE.sub(" ", text)
    text = _BLOCK_RE.sub("\n", text)
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    return clean_text(text)


def extract_title(raw: str) -> str:
    """优先取 h1，其次 h2（学院/部处页面常见），都没有返回空串。"""
    for match in _H1H2_RE.finditer(raw):
        candidate = clean_text(html.unescape(_TAG_RE.sub(" ", match.group(2))))
        if 4 <= len(candidate) <= 120:
            return candidate
    return ""


def clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _WS_RE.sub(" ", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def first_line(text: str, fallback: str = "") -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return fallback


def parse_datetime_cn(text: str, *, now: datetime | None = None) -> datetime | None:
    """按常见中文公告写法解析第一个日期时间；失败返回 None。"""
    now = now or datetime.now(CST)
    for index, pattern in enumerate(_DATE_PATTERNS):
        match = pattern.search(text)
        if not match:
            continue
        groups = [int(g) for g in match.groups()]
        try:
            if index == 2:
                month, day, hour, minute = groups
                year = now.year
                if month < now.month - 6:  # 12 月看到"1 月 5 日"视为明年
                    year += 1
            else:
                year, month, day, hour, minute = groups
            return datetime(year, month, day, hour, minute, tzinfo=CST)
        except ValueError:
            continue
    return None


_PUBLISH_RE = re.compile(
    r"(?:发布时间|发布日期|发布于|发布)\s*[:：]?\s*"
    r"(20\d{2})\s*[年\-/]\s*(\d{1,2})\s*[月\-/]\s*(\d{1,2})"
)


def parse_publish_date(text: str) -> datetime | None:
    """只取"发布时间"后的日期，避免把正文里的活动时间当成发布时间。"""
    match = _PUBLISH_RE.search(text)
    if not match:
        return None
    year, month, day = (int(g) for g in match.groups())
    try:
        return datetime(year, month, day, tzinfo=CST)
    except ValueError:
        return None


def infer_campus(text: str) -> str:
    for keyword, slug in CAMPUS_KEYWORDS:
        if keyword in text:
            return slug
    return "other"


def guess_venue(text: str) -> str:
    match = VENUE_RE.search(text)
    return match.group(1).strip() if match else ""


def guess_organizer(text: str) -> str:
    match = ORGANIZER_RE.search(text)
    return match.group(1).strip() if match else ""


def needs_signup(text: str) -> bool:
    return any(hint in text for hint in _SIGNUP_HINTS)


def truncate(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"
