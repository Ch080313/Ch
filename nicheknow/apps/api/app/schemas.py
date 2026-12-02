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
