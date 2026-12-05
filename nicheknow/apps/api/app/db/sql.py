"""参数化 SQL 构造器（纯字符串，不依赖 SQLAlchemy/pydantic，便于 sqlite3 直接验证）。

约定：
- 命名参数 `:name`，SQLAlchemy 的 `text()` 与 sqlite3 的 `execute(sql, dict)` 都支持；
- 列名固定，行 → 模型的映射放在 `repo.py`；
- 所有查询只看 `status = 'published'`，软删/隐藏的条目不会出现在前台。

排序两套：
- 无关键词：`COALESCE(starts_at, published_at) DESC`（活动按发生时间，通知按发布时间）；
- 有关键词：先按相关性打分降序，同分再按时间降序。
"""

from __future__ import annotations

ITEM_COLUMNS = """
    id, title, kind, category, summary, organizer, venue, campus,
    starts_at, ends_at, published_at, need_signup, signup_url,
    source_id, source_name, source_url, is_official, tags
"""

# 相关性权重与 PRD 骨架期一致：标题 6、标题前缀 +2、标签 3、正文/主办/地点 1
SCORE_EXPR = """
    (
        CASE WHEN lower(title) LIKE lower(:kw) ESCAPE '\\' THEN 6 ELSE 0 END
      + CASE WHEN lower(title) LIKE lower(:kw_prefix) ESCAPE '\\' THEN 2 ELSE 0 END
      + CASE WHEN lower(tags) LIKE lower(:kw) ESCAPE '\\' THEN 3 ELSE 0 END
      + CASE WHEN lower(summary || ' ' || organizer || ' ' || venue) LIKE lower(:kw) ESCAPE '\\'
             THEN 1 ELSE 0 END
    )
"""

MATCH_CLAUSE = """(
    lower(title) LIKE lower(:kw) ESCAPE '\\'
    OR lower(tags) LIKE lower(:kw) ESCAPE '\\'
    OR lower(summary || ' ' || organizer || ' ' || venue || ' ' || source_name)
       LIKE lower(:kw) ESCAPE '\\'
)"""


def like_term(text: str) -> str:
    """把用户输入变成 LIKE 词：转义通配符，避免 `%` 把全表扫出来。"""
    cleaned = text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{cleaned}%"


def _where(
    *,
    q: str | None = None,
    category: str | None = None,
    campus: str | None = None,
    need_signup: bool | None = None,
    kind: str | None = None,
    source_id: str | None = None,
) -> tuple[str, dict[str, object]]:
    clauses = ["status = 'published'"]
    params: dict[str, object] = {}
    needle = (q or "").strip()

    if needle:
        params["kw"] = like_term(needle)
        params["kw_prefix"] = f"{needle.lower()}%"
        clauses.append(MATCH_CLAUSE)
    if category:
        clauses.append("category = :category")
        params["category"] = category
    if campus:
        clauses.append("campus = :campus")
        params["campus"] = campus
    if need_signup is not None:
        clauses.append("need_signup = :need_signup")
        params["need_signup"] = 1 if need_signup else 0
    if kind in ("event", "notice"):
        clauses.append("kind = :kind")
        params["kind"] = kind
    if source_id:
        clauses.append("source_id = :source_id")
        params["source_id"] = source_id

    return " AND ".join(clauses), params


def list_items(
    *,
    q: str | None = None,
    category: str | None = None,
    campus: str | None = None,
    need_signup: bool | None = None,
    kind: str | None = None,
    source_id: str | None = None,
    limit: int = 10,
    offset: int = 0,
) -> tuple[str, dict[str, object]]:
    where, params = _where(
        q=q,
        category=category,
        campus=campus,
        need_signup=need_signup,
        kind=kind,
        source_id=source_id,
    )
    params["limit"] = max(1, min(limit, 100))
    params["offset"] = max(0, offset)

    if (q or "").strip():
        order = f"{SCORE_EXPR} DESC, COALESCE(starts_at, published_at) DESC"
    else:
        order = "COALESCE(starts_at, published_at) DESC"

    sql = f"SELECT {ITEM_COLUMNS} FROM items WHERE {where} ORDER BY {order} LIMIT :limit OFFSET :offset"
    return sql, params


def count_items(
    *,
    q: str | None = None,
    category: str | None = None,
    campus: str | None = None,
    need_signup: bool | None = None,
    kind: str | None = None,
    source_id: str | None = None,
) -> tuple[str, dict[str, object]]:
    where, params = _where(
        q=q,
        category=category,
        campus=campus,
        need_signup=need_signup,
        kind=kind,
        source_id=source_id,
    )
    return f"SELECT COUNT(*) AS total FROM items WHERE {where}", params


def get_item(item_id: str) -> tuple[str, dict[str, object]]:
    return (
        f"SELECT {ITEM_COLUMNS} FROM items WHERE id = :id AND status = 'published'",
        {"id": item_id},
    )


def category_counts(since: str | None = None) -> tuple[str, dict[str, object]]:
    """分类计数；给了 since 就顺带算「本周新增」。

    用 SUM(CASE WHEN ...) 而不是两个查询：分类页要同时显示总数与本周数，
    两次往返既慢又可能出现两数不一致（中间刚好有人入库）。
    """
    if since:
        return (
            """SELECT category, COUNT(*) AS total,
                      SUM(CASE WHEN COALESCE(published_at, '') >= :since THEN 1 ELSE 0 END) AS fresh
               FROM items
               WHERE status = 'published'
               GROUP BY category""",
            {"since": since},
        )
    return (
        """SELECT category, COUNT(*) AS total
           FROM items
           WHERE status = 'published'
           GROUP BY category""",
        {},
    )


def events_between(start_date: str, end_date: str) -> tuple[str, dict[str, object]]:
    return (
        """SELECT e.id, e.item_id, e.occur_date, e.start_at, e.end_at,
                  i.title, i.category, i.venue, i.campus, i.need_signup, i.organizer
           FROM events e
           JOIN items i ON i.id = e.item_id
           WHERE e.occur_date >= :start_date
             AND e.occur_date <= :end_date
             AND i.status = 'published'
           ORDER BY e.occur_date, e.start_at""",
        {"start_date": start_date, "end_date": end_date},
    )


def recent_items(limit: int = 6) -> tuple[str, dict[str, object]]:
    sql = f"""SELECT {ITEM_COLUMNS} FROM items
              WHERE status = 'published'
              ORDER BY COALESCE(starts_at, published_at) DESC
              LIMIT :limit"""
    return sql, {"limit": max(1, min(limit, 50))}


def item_pool(limit: int = 2000) -> tuple[str, dict[str, object]]:
    """取候选池供内存重排：先按时间截断，避免一次拉全表。

    校园站日常条目在万级以内；上量后这里换成 Meilisearch / pgvector 的候选召回，
    接口形状不变。
    """
    sql = f"""SELECT {ITEM_COLUMNS} FROM items
              WHERE status = 'published'
              ORDER BY COALESCE(starts_at, published_at) DESC
              LIMIT :limit"""
    return sql, {"limit": max(1, min(limit, 5000))}
