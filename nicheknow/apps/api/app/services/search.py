"""骨架期检索：内存过滤 + 简单相关性打分。

接入 Meilisearch / pgvector 后，本模块替换为「召回 → RRF 融合 → 排序」的完整链路，
对外签名保持不变，便于前端与测试先行。
"""

from collections.abc import Sequence

from ..db.seed_data import CATEGORIES_RAW
from ..mock import ITEMS
from ..schemas import CampusSlug, CategorySlug, Item, SearchResult

# 分类的名称/说明/类型与数据库种子同源，避免前端显示名和后端筛选值漂移
CATEGORY_NAMES: dict[str, str] = {str(c["slug"]): str(c["name"]) for c in CATEGORIES_RAW}
CATEGORY_DESCS: dict[str, str] = {str(c["slug"]): str(c["desc"]) for c in CATEGORIES_RAW}
CATEGORY_KIND: dict[str, str] = {str(c["slug"]): str(c["kind"]) for c in CATEGORIES_RAW}


def _sort_key(item: Item) -> str:
    return (item.starts_at or item.published_at).isoformat()


def _ts(item: Item) -> float:
    return (item.starts_at or item.published_at).timestamp()


def filter_items(
    *,
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    kind: str | None = None,
) -> list[Item]:
    rows = list(ITEMS)
    if category:
        rows = [i for i in rows if i.category == category]
    if campus:
        rows = [i for i in rows if i.campus == campus]
    if need_signup is not None:
        rows = [i for i in rows if i.need_signup is need_signup]
    if kind in ("event", "notice"):
        rows = [i for i in rows if i.kind == kind]
    return rows


def _score(item: Item, needle: str) -> int:
    title = item.title.lower()
    if needle not in title:
        title_hit = 0
    else:
        title_hit = 6 + (2 if title.startswith(needle) else 0)

    tag_hit = 3 if any(needle in t.lower() for t in item.tags) else 0
    body = f"{item.summary} {item.organizer} {item.venue}".lower()
    body_hit = 1 if needle in body else 0

    # 中文按字兜底：查询串逐字出现也计分，避免"讲座"搜不到"学术讲座"这类分词问题
    char_hit = 0
    if not (title_hit or tag_hit or body_hit) and len(needle) >= 2:
        if all(ch in title for ch in needle):
            char_hit = 2
    return title_hit + tag_hit + body_hit + char_hit


def search_items(
    *,
    q: str = "",
    category: CategorySlug | None = None,
    campus: CampusSlug | None = None,
    need_signup: bool | None = None,
    page: int = 1,
    page_size: int = 10,
) -> SearchResult:
    rows = filter_items(category=category, campus=campus, need_signup=need_signup)
    needle = q.strip().lower()

    if needle:
        scored = [(item, _score(item, needle)) for item in rows]
        matched = [(i, s) for i, s in scored if s > 0]
        # 相关性降序，同分按时间新到旧
        matched.sort(key=lambda pair: (-pair[1], -_ts(pair[0])))
        rows = [i for i, _ in matched]
    else:
        rows.sort(key=_sort_key, reverse=True)

    total = len(rows)
    start = max(0, (page - 1) * page_size)
    page_items = rows[start : start + page_size]
    return SearchResult(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        took_ms=0,
    )


def recent(limit: int = 10) -> Sequence[Item]:
    rows = sorted(ITEMS, key=_sort_key, reverse=True)
    return rows[:limit]
