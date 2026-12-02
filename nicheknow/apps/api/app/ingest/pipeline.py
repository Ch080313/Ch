"""RawDoc → 入库行（纯函数，可用标准库 sqlite3 离线验证）。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping

from . import categorize, dedup, normalize, policy

UPSERT_ITEM = """
INSERT INTO items (
    id, title, kind, category, summary, organizer, venue, campus,
    starts_at, ends_at, published_at, need_signup, signup_url,
    source_id, source_name, source_url, is_official, status, tags
) VALUES (
    :id, :title, :kind, :category, :summary, :organizer, :venue, :campus,
    :starts_at, :ends_at, :published_at, :need_signup, :signup_url,
    :source_id, :source_name, :source_url, :is_official, :status, :tags
)
ON CONFLICT (id) DO UPDATE SET
    title = excluded.title,
    category = excluded.category,
    summary = excluded.summary,
    organizer = excluded.organizer,
    venue = excluded.venue,
    campus = excluded.campus,
    starts_at = excluded.starts_at,
    ends_at = excluded.ends_at,
    published_at = excluded.published_at,
    need_signup = excluded.need_signup,
    tags = excluded.tags
"""

UPSERT_EVENT = """
INSERT INTO events (id, item_id, occur_date, start_at, end_at)
VALUES (:id, :item_id, :occur_date, :start_at, :end_at)
ON CONFLICT (id) DO UPDATE SET
    occur_date = excluded.occur_date,
    start_at = excluded.start_at,
    end_at = excluded.end_at
"""

UPSERT_SOURCE_LINK = """
INSERT INTO item_sources (item_id, source_id, raw_url)
VALUES (:item_id, :source_id, :raw_url)
ON CONFLICT (item_id, source_id) DO UPDATE SET raw_url = excluded.raw_url
"""

ISO = "%Y-%m-%dT%H:%M:%S%z"


@dataclass(slots=True)
class RawDoc:
    """采集到的一篇原始文档（HTML 或已抽好的文本）。"""

    source_id: str
    url: str
    html: str = ""
    text: str = ""
    title: str = ""
    published_at: datetime | None = None


@dataclass(slots=True)
class Report:
    accepted: list[str] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)
    duplicates: list[tuple[str, str]] = field(default_factory=list)
    drafts: list[str] = field(default_factory=list)


def item_id_for(source_id: str, url: str) -> str:
    digest = hashlib.sha1(f"{source_id}|{url}".encode("utf-8")).hexdigest()[:12]
    return f"it-{digest}"


def _iso(value: datetime | None) -> str | None:
    return value.strftime(ISO) if value else None


def build_item(
    raw: RawDoc,
    source: Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """返回 (入库行, 拒绝原因)；通过时原因为 None。"""
    reason = policy.check_url(raw.url)
    if reason:
        return None, reason

    text = normalize.html_to_text(raw.html) if raw.html else normalize.clean_text(raw.text)
    if not text.strip():
        return None, "正文为空"

    title = (
        raw.title.strip()
        or (normalize.extract_title(raw.html) if raw.html else "")
        or normalize.first_line(text)
    )
    if len(title) < 4:
        return None, "标题过短，疑似无效页面"

    category, kind, hits, _score = categorize.classify(f"{title}\n{text[:800]}")
    if kind == "notice":
        kind = categorize.kind_hint(title)  # 标题里出现"讲座/演出"等，仍按活动处理

    starts_at = normalize.parse_datetime_cn(text) if kind == "event" else None
    published_at = (
        raw.published_at
        or normalize.parse_publish_date(text)
        or starts_at
        or normalize.parse_datetime_cn(text)
        or now
    )
    if published_at is None:
        published_at = datetime.now().astimezone()

    status = "published" if str(source.get("tier", "B")) in ("A", "B") else "draft"
    tags = [kw for kw in categorize.TAG_VOCAB if kw in title][:4] or hits[:4]
    summary = policy.summary_of(text.replace(title, "", 1))

    row: dict[str, Any] = {
        "id": item_id_for(raw.source_id, raw.url),
        "title": normalize.truncate(title, 120),
        "kind": kind,
        "category": category,
        "summary": summary,
        "organizer": normalize.guess_organizer(text) or str(source.get("name", "")),
        "venue": normalize.guess_venue(text),
        "campus": normalize.infer_campus(text),
        "starts_at": _iso(starts_at),
        "ends_at": None,
        "published_at": _iso(published_at),
        "need_signup": 1 if normalize.needs_signup(text) else 0,
        "signup_url": raw.url if normalize.needs_signup(text) else None,
        "source_id": raw.source_id,
        "source_name": str(source.get("name", "")),
        "source_url": raw.url,
        "is_official": 1 if source.get("tier") == "A" else 0,
        "status": status,
        "tags": ",".join(tags),
    }
    return row, None


def process(
    raws: list[RawDoc],
    sources: Mapping[str, Mapping[str, Any]],
    existing_titles: list[tuple[str, str]],
    *,
    now: datetime | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Report]:
    """批量处理。返回 (条目行, 场次行, 报告)。

    `existing_titles` 为库里已发布条目的 [(id, title)]，用于跨来源去重。
    """
    rows: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    report = Report()
    seen: list[tuple[str, str]] = list(existing_titles)

    for raw in raws:
        source = sources.get(raw.source_id)
        if source is None:
            report.rejected.append((raw.url, f"来源未登记：{raw.source_id}（只接受 sources 表中的机构来源）"))
            continue

        reason = policy.check_source(source)
        if reason:
            report.rejected.append((raw.url, reason))
            continue

        row, reason = build_item(raw, source, now=now)
        if row is None:
            report.rejected.append((raw.url, reason or "无法解析"))
            continue

        duplicate_of = dedup.find_duplicate(row["title"], seen)
        if duplicate_of:
            report.duplicates.append((row["title"], duplicate_of))
            continue

        seen.append((row["id"], row["title"]))
        rows.append(row)

        if row["kind"] == "event" and row["starts_at"]:
            start = datetime.strptime(row["starts_at"], ISO)
            events.append(
                {
                    "id": f"ev-{row['id'][3:]}",
                    "item_id": row["id"],
                    "occur_date": start.date().isoformat(),
                    "start_at": row["starts_at"],
                    "end_at": row["ends_at"],
                }
            )

        if row["status"] == "draft":
            report.drafts.append(row["id"])
        else:
            report.accepted.append(row["id"])

    return rows, events, report


def source_links(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"item_id": row["id"], "source_id": row["source_id"], "raw_url": row["source_url"]}
        for row in rows
    ]
