"""Pydantic 模型：与 packages/shared 的 TS 类型保持字段一致（snake_case）。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

CategorySlug = Literal[
    "arts",
    "recruitment",
    "lectures",
    "skills",
    "careers",
    "campus",
    "research",
    "departments",
    "life",
    "academics",
    "scholarships",
    "services",
]
CampusSlug = Literal["sipailou", "jiulonghu", "dingjiaqiao", "wuxi", "suzhou", "online", "other"]
ItemKind = Literal["event", "notice"]


class Category(BaseModel):
    slug: CategorySlug
    name: str
    kind: ItemKind
    desc: str
    count: int = 0


class Item(BaseModel):
    id: str
    title: str
    kind: ItemKind
    category: CategorySlug
    summary: str
    organizer: str
    venue: str
    campus: CampusSlug
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    published_at: datetime
    need_signup: bool = False
    signup_url: str | None = None
    source_name: str
    source_url: str
    is_official: bool = True
    tags: list[str] = []


class SearchResult(BaseModel):
    items: list[Item]
    total: int
    page: int
    page_size: int
    took_ms: int = 0
    # 命中词（前端用于 <mark> 高亮）与零结果兜底建议
    terms: list[str] = []
    suggestion: str | None = None


class Suggestion(BaseModel):
    """搜索下拉的一条建议。

    kind 用于前端分组与配色：hot 热词 / category 分类 / campus 校区 /
    keyword 站内词条（词典里的同义词、简称）/ source 来源 / title 条目标题。
    """

    text: str
    kind: Literal["hot", "category", "campus", "keyword", "source", "title"] = "keyword"
    count: int = 0


class SuggestResponse(BaseModel):
    q: str = ""
    suggestions: list[Suggestion] = []


# ---- 个人向：收藏 / 订阅 / 举报 ----


class FavoriteEntry(BaseModel):
    item: Item
    favorited_at: datetime | None = None


class FavoriteList(BaseModel):
    items: list[FavoriteEntry] = []
    total: int = 0


class FavoriteState(BaseModel):
    item_id: str
    favorited: bool


class SubscriptionIn(BaseModel):
    """订阅条件：分类 / 校区 / 关键词，至少填一个。"""

    category: CategorySlug | None = None
    campus: CampusSlug | None = None
    keyword: str | None = None
    frequency: Literal["instant", "daily", "weekly"] = "daily"


class Subscription(BaseModel):
    id: str
    category: CategorySlug | None = None
    campus: CampusSlug | None = None
    keyword: str | None = None
    frequency: Literal["instant", "daily", "weekly"] = "daily"
    is_active: bool = True
    created_at: datetime | None = None
    title: str = ""


class SubscriptionList(BaseModel):
    items: list[Subscription] = []


class ReportIn(BaseModel):
    item_id: str
    reason: Literal["wrong", "expired", "duplicate", "copyright", "other"]
    detail: str = ""
    contact: str | None = None


class Report(BaseModel):
    id: str
    item_id: str
    reason: Literal["wrong", "expired", "duplicate", "copyright", "other"]
    detail: str = ""
    contact: str | None = None
    status: Literal["open", "handled", "rejected"] = "open"
    created_at: datetime | None = None


class ReportList(BaseModel):
    items: list[Report] = []


class MeSummary(BaseModel):
    client_id: str
    favorites: int = 0
    subscriptions: int = 0
    reports: int = 0


class Notification(BaseModel):
    """订阅提醒（站内信）。status: pending / sent / read / failed。"""

    id: str
    subscription_id: str | None = None
    event_id: str | None = None
    item_id: str
    occur_date: str | None = None
    title: str
    body: str = ""
    channel: str = "inapp"
    status: str = "pending"
    created_at: str
    sent_at: str | None = None


class NotificationList(BaseModel):
    items: list[Notification] = []
    total: int = 0
    unread: int = 0
