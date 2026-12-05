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
    new_this_week: int = 0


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
    source_id: str = ""
    is_official: bool = True
    tags: list[str] = []


class GuideHit(BaseModel):
    """搜索结果里的办事指南摘要（只带列表要用的字段）。"""

    id: str
    slug: str
    title: str
    dept: str = ""
    category: str = ""
    campus: str = ""
    summary: str = ""
    category_name: str = ""
    campus_name: str = ""


class SearchIntent(BaseModel):
    """查询理解结果：服务端“猜”到的校区/分类/报名意图，用来向用户解释结果为什么是这样。"""

    category: str | None = None
    category_name: str = ""
    campus: str | None = None
    campus_name: str = ""
    need_signup: bool | None = None


class SearchResult(BaseModel):
    items: list[Item]
    total: int
    page: int
    page_size: int
    took_ms: int = 0
    # 命中词（前端用于 <mark> 高亮）与零结果兜底建议
    terms: list[str] = []
    intent: SearchIntent = SearchIntent()
    suggestion: str | None = None
    # 同一关键词命中的办事指南（搜索不只给「通知」，也给「怎么办」）
    guides: list[GuideHit] = []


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
    limit: int = 100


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


# ---------------------------------------------------------------- 管理后台

AdminAction = Literal["remove", "hide", "reject"]


class AdminReport(BaseModel):
    """后台视角的反馈：比用户侧多带条目标题、条目状态与分类，方便直接判断。"""

    id: str
    item_id: str
    item_title: str = ""
    item_status: str = "published"
    category: str = ""
    reason: str
    detail: str = ""
    contact: str | None = None
    status: str = "open"
    created_at: str | None = None


class AdminReportList(BaseModel):
    items: list[AdminReport] = []
    total: int = 0
    page: int = 1
    page_size: int = 20


class ResolveIn(BaseModel):
    action: AdminAction
    note: str = ""


class ResolveResult(BaseModel):
    report: AdminReport
    item_status: str
    audit_ids: list[str] = []


class AuditLog(BaseModel):
    id: str
    actor: str
    action: str
    target_type: Literal["report", "item", "appeal"]
    target_id: str
    from_status: str | None = None
    to_status: str | None = None
    note: str = ""
    created_at: str


class AuditList(BaseModel):
    items: list[AuditLog] = []
    total: int = 0


class AdminStats(BaseModel):
    open_reports: int = 0
    handled_reports: int = 0
    rejected_reports: int = 0
    hidden_items: int = 0
    removed_items: int = 0


# ---------------------------------------------------------------- 办事指南

class FaqItem(BaseModel):
    """一条常见问题：q 是提问，a 是一句话能说清的回答。"""

    q: str = ""
    a: str = ""


class Guide(BaseModel):
    """办事指南：去哪办、带什么、几步、多久、多少钱。"""

    id: str
    slug: str
    title: str
    dept: str
    category: str = ""
    campus: str = ""
    venue: str = ""
    hours: str = ""
    phone: str = ""
    duration: str = ""
    fee: str = ""
    materials: list[str] = []
    steps: list[str] = []
    keywords: list[str] = []
    faq: list[FaqItem] = []
    url: str | None = None
    status: str = "published"
    updated_at: str | None = None
    # 展示用派生字段（列表接口填充，详情接口同）
    category_name: str = ""
    campus_name: str = ""
    summary: str = ""
    duration_minutes: int | None = None


class GuideList(BaseModel):
    items: list[Guide] = []
    total: int = 0
    page: int = 1
    page_size: int = 20
    query: str = ""


# ---------------------------------------------------------------- 相关推荐


class RelatedItem(Item):
    """带推荐理由的条目（同类目 / 同标签 · xx / 同校区）。"""

    reason: str = ""


class RelatedGuide(Guide):
    """带推荐理由的办事指南（同类目 / 关键词相关）。"""

    reason: str = ""


# ---------------------------------------------------------------- 申诉

AppealStatus = Literal["pending", "accepted", "rejected"]


class AppealIn(BaseModel):
    """提交申诉：说清楚为什么该恢复，附上能自证的链接更好。"""

    reason: str
    evidence: str = ""


class Appeal(BaseModel):
    id: str
    item_id: str
    item_title: str = ""
    item_status: str = "published"
    report_id: str | None = None
    reason: str
    evidence: str = ""
    status: AppealStatus = "pending"
    created_at: str | None = None
    handled_at: str | None = None
    handled_by: str | None = None
    resolution_note: str = ""
    age_hours: float = 0.0
    sla_level: Literal["none", "warn", "overdue", "escalated"] = "none"


class AppealList(BaseModel):
    items: list[Appeal] = []
    total: int = 0
    page: int = 1
    page_size: int = 20


class ResolveAppealIn(BaseModel):
    action: Literal["accept", "reject"]
    note: str = ""


class ResolveAppealResult(BaseModel):
    appeal: Appeal
    item_status: str
    audit_ids: list[str] = []


class AppealStats(BaseModel):
    pending_appeals: int = 0
    accepted_appeals: int = 0
    rejected_appeals: int = 0
    overdue_appeals: int = 0


class SourceHealth(BaseModel):
    id: str
    name: str
    tier: str
    platform: str
    url: str = ""
    is_active: bool = True
    status: Literal["healthy", "stale", "failing", "paused", "unknown"]
    label: str
    age_days: float | None = None
    score: int = 0
    failures: int = 0
    last_ok_at: str | None = None
    last_error: str = ""
    item_count: int = 0
    advice: str = ""


class SourceHealthList(BaseModel):
    items: list[SourceHealth] = []
    total: int = 0
    counts: dict[str, int] = {}
    healthy_ratio: float = 0.0


class SourceHealthStats(BaseModel):
    total: int = 0
    counts: dict[str, int] = {}
    healthy_ratio: float = 0.0
    attention: list[str] = []


class SourceToggleIn(BaseModel):
    active: bool


class SourceCard(BaseModel):
    """公开来源页的一张卡片（不含错误原文等内部信息）。"""

    id: str
    name: str
    org_type: str = "department"
    org_type_label: str = ""
    tier: str = "C"
    platform: str = ""
    platform_label: str = ""
    url: str = ""
    item_count: int = 0
    status: Literal["healthy", "stale", "failing", "paused", "unknown"] = "unknown"
    status_label: str = ""
    status_hint: str = ""
    last_ok_at: str = ""
    last_run_at: str = ""
    last_run_status: str = ""
    last_run_label: str = ""
    score: int = 0
    sort_order: int = 0


class SourceStats(BaseModel):
    total: int = 0
    active: int = 0
    healthy: int = 0
    attention: int = 0
    pending: int = 0
    items: int = 0
    by_tier: dict[str, int] = {}


class SourceList(BaseModel):
    items: list[SourceCard] = []
    stats: SourceStats = SourceStats()

class SourceRun(BaseModel):
    id: str
    started_at: str
    started_label: str = ""
    status: Literal["ok", "empty", "failed"]
    status_label: str = ""
    fetched: int = 0
    inserted: int = 0
    duplicates: int = 0
    rejected: int = 0
    duration_ms: int = 0


class SourceRunList(BaseModel):
    source_id: str
    items: list[SourceRun] = []


class GuideLink(Guide):
    """指南的「相关」形态：多一个推荐理由。"""

    reason: str = ""


class SearchTerm(BaseModel):
    q: str = ""
    count: int = 0
    zero: int = 0
    last_at: str = ""


class SearchTermList(BaseModel):
    days: int = 7
    total: int = 0
    zero: int = 0
    zero_rate: float = 0.0
    unique: int = 0
    terms: list[SearchTerm] = []
    generated_at: str = ""


class ContentTodo(BaseModel):
    id: str
    term: str
    kind: Literal["missing", "thin"] = "missing"
    note: str = ""
    status: Literal["open", "done", "ignored"] = "open"
    hits: int = 0
    created_at: str = ""
    resolved_at: str = ""
    status_label: str = ""


class ContentTodoList(BaseModel):
    items: list[ContentTodo] = []
    total: int = 0
    counts: dict[str, int] = {}


class TodoIn(BaseModel):
    term: str
    note: str = ""
    kind: Literal["missing", "thin"] = "missing"
    hits: int = 0


class TodoBulkIn(BaseModel):
    ids: list[str] = []
    status: Literal["done", "ignored"] = "ignored"


class TodoBulkResult(BaseModel):
    changed: int = 0
    status: str = "ignored"


class TodoResolveIn(BaseModel):
    status: Literal["done", "ignored"]


class TodoCreateResult(BaseModel):
    todo: ContentTodo
    created: bool


class GuideFavorite(BaseModel):
    slug: str
    title: str
    dept: str = ""
    category: str = ""
    campus: str = ""
    duration: str = ""
    fee: str = ""
    favorited_at: str = ""


class GuideFavoriteList(BaseModel):
    items: list[GuideFavorite] = []
    total: int = 0
    limit: int = 30


class GuideFavoriteState(BaseModel):
    slug: str
    favorited: bool
