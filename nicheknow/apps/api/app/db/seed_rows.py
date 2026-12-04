"""种子数据的 SQL 与行构造（纯 Python，不依赖 SQLAlchemy）。

单独成文件的原因：`tools/verify_db.py` 要用标准库 sqlite3 原样执行这些语句，
如果和引擎相关的 import 混在一起，本地没有 SQLAlchemy 时就没法验证。
"""

from __future__ import annotations

from typing import Any

from .guide_seed import FAQ_RAW, GUIDES_RAW
from .seed_data import CATEGORIES_RAW, EVENTS_RAW, ITEM_SOURCE, ITEMS_RAW, SOURCES_RAW

INSERT_CATEGORY = """
INSERT INTO categories (slug, name, kind, description, color, sort_order)
VALUES (:slug, :name, :kind, :description, :color, :sort_order)
ON CONFLICT (slug) DO UPDATE SET
    name = excluded.name,
    kind = excluded.kind,
    description = excluded.description,
    color = excluded.color,
    sort_order = excluded.sort_order
"""

INSERT_SOURCE = """
INSERT INTO sources (id, name, org_type, tier, platform, url, is_active, sort_order)
VALUES (:id, :name, :org_type, :tier, :platform, :url, 1, :sort_order)
ON CONFLICT (id) DO UPDATE SET
    name = excluded.name,
    org_type = excluded.org_type,
    tier = excluded.tier,
    platform = excluded.platform,
    url = excluded.url,
    sort_order = excluded.sort_order
"""

INSERT_ITEM = """
INSERT INTO items (
    id, title, kind, category, summary, organizer, venue, campus,
    starts_at, ends_at, published_at, need_signup, signup_url,
    source_id, source_name, source_url, is_official, status, tags
) VALUES (
    :id, :title, :kind, :category, :summary, :organizer, :venue, :campus,
    :starts_at, :ends_at, :published_at, :need_signup, :signup_url,
    :source_id, :source_name, :source_url, :is_official, 'published', :tags
)
ON CONFLICT (id) DO UPDATE SET
    title = excluded.title,
    kind = excluded.kind,
    category = excluded.category,
    summary = excluded.summary,
    organizer = excluded.organizer,
    venue = excluded.venue,
    campus = excluded.campus,
    starts_at = excluded.starts_at,
    ends_at = excluded.ends_at,
    published_at = excluded.published_at,
    need_signup = excluded.need_signup,
    signup_url = excluded.signup_url,
    source_id = excluded.source_id,
    source_name = excluded.source_name,
    source_url = excluded.source_url,
    is_official = excluded.is_official,
    tags = excluded.tags
"""

INSERT_ITEM_SOURCE = """
INSERT INTO item_sources (item_id, source_id, raw_url)
VALUES (:item_id, :source_id, :raw_url)
ON CONFLICT (item_id, source_id) DO UPDATE SET raw_url = excluded.raw_url
"""

INSERT_EVENT = """
INSERT INTO events (id, item_id, occur_date, start_at, end_at)
VALUES (:id, :item_id, :occur_date, :start_at, :end_at)
ON CONFLICT (id) DO UPDATE SET
    occur_date = excluded.occur_date,
    start_at = excluded.start_at,
    end_at = excluded.end_at
"""


def category_rows() -> list[dict[str, Any]]:
    return [
        {
            "slug": cat["slug"],
            "name": cat["name"],
            "kind": cat["kind"],
            "description": cat["desc"],
            "color": cat["color"],
            "sort_order": index,
        }
        for index, cat in enumerate(CATEGORIES_RAW)
    ]


def source_rows() -> list[dict[str, Any]]:
    return [
        {
            "id": src["id"],
            "name": src["name"],
            "org_type": src["org_type"],
            "tier": src["tier"],
            "platform": src["platform"],
            "url": src["url"],
            "sort_order": src.get("sort_order", index),
        }
        for index, src in enumerate(SOURCES_RAW)
    ]


def item_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw in ITEMS_RAW:
        rows.append(
            {
                "id": raw["id"],
                "title": raw["title"],
                "kind": raw["kind"],
                "category": raw["category"],
                "summary": raw["summary"],
                "organizer": raw["organizer"],
                "venue": raw["venue"],
                "campus": raw["campus"],
                "starts_at": raw.get("starts_at"),
                "ends_at": raw.get("ends_at"),
                "published_at": raw["published_at"],
                "need_signup": 1 if raw["need_signup"] else 0,
                "signup_url": raw.get("signup_url"),
                "source_id": ITEM_SOURCE.get(raw["id"]),
                "source_name": raw["source_name"],
                "source_url": raw["source_url"],
                "is_official": 1 if raw["is_official"] else 0,
                "tags": ",".join(raw["tags"]),
            }
        )
    return rows


def item_source_rows() -> list[dict[str, Any]]:
    by_id = {raw["id"]: raw for raw in ITEMS_RAW}
    return [
        {
            "item_id": item_id,
            "source_id": source_id,
            "raw_url": by_id[item_id]["source_url"],
        }
        for item_id, source_id in ITEM_SOURCE.items()
        if item_id in by_id
    ]


def event_rows() -> list[dict[str, Any]]:
    return [
        {
            "id": event["id"],
            "item_id": event["item_id"],
            "occur_date": event["occur_date"],
            "start_at": event["start_at"],
            "end_at": event["end_at"],
        }
        for event in EVENTS_RAW
    ]


INSERT_GUIDE = """
INSERT INTO guides (
    id, slug, title, dept, category, campus, venue, hours, phone,
    duration, fee, materials, steps, keywords, faq, url, status, updated_at
)
VALUES (
    :id, :slug, :title, :dept, :category, :campus, :venue, :hours, :phone,
    :duration, :fee, :materials, :steps, :keywords, :faq, :url, 'published', :updated_at
)
ON CONFLICT (id) DO UPDATE SET
    slug = excluded.slug,
    title = excluded.title,
    dept = excluded.dept,
    category = excluded.category,
    campus = excluded.campus,
    venue = excluded.venue,
    hours = excluded.hours,
    phone = excluded.phone,
    duration = excluded.duration,
    fee = excluded.fee,
    materials = excluded.materials,
    steps = excluded.steps,
    keywords = excluded.keywords,
    faq = excluded.faq,
    url = excluded.url,
    status = excluded.status,
    updated_at = excluded.updated_at
"""


def guide_rows() -> list[dict[str, Any]]:
    """列表字段落库前拼成换行文本（仓库层读出时再 split）。"""
    return [
        {
            **guide,
            "materials": "\n".join(guide["materials"]),
            "steps": "\n".join(guide["steps"]),
            "keywords": " ".join(guide["keywords"]),
            "faq": "\n".join(f"{q}::{a}" for q, a in FAQ_RAW.get(guide["slug"], [])),
        }
        for guide in GUIDES_RAW
    ]


SEED_PLAN = (
    ("categories", INSERT_CATEGORY, category_rows),
    ("sources", INSERT_SOURCE, source_rows),
    ("items", INSERT_ITEM, item_rows),
    ("item_sources", INSERT_ITEM_SOURCE, item_source_rows),
    ("events", INSERT_EVENT, event_rows),
    ("guides", INSERT_GUIDE, guide_rows),
)
