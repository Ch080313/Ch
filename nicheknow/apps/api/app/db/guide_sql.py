"""办事指南 SQL（纯字符串，可被 sqlite3 原样执行）。"""

from __future__ import annotations

GUIDE_COLUMNS = (
    "id, slug, title, dept, category, campus, venue, hours, phone, duration, fee, "
    "materials, steps, keywords, faq, url, status, updated_at"
)

LIST_SQL = f"""
SELECT {GUIDE_COLUMNS}
FROM guides
WHERE status = 'published'
  AND (:category IS NULL OR category = :category)
  AND (:campus IS NULL OR campus = :campus)
  AND (:dept IS NULL OR dept = :dept)
ORDER BY COALESCE(updated_at, '') DESC, title
LIMIT :limit OFFSET :offset
"""

COUNT_SQL = """
SELECT COUNT(*) AS n
FROM guides
WHERE status = 'published'
  AND (:category IS NULL OR category = :category)
  AND (:campus IS NULL OR campus = :campus)
  AND (:dept IS NULL OR dept = :dept)
"""

BY_SLUG_SQL = f"""
SELECT {GUIDE_COLUMNS} FROM guides WHERE slug = :slug AND status = 'published'
"""

# 关键词走 SQL 粗筛（标题/部门/关键词/地点），精排交给 services/guide.search
SEARCH_SQL = f"""
SELECT {GUIDE_COLUMNS}
FROM guides
WHERE status = 'published'
  AND (:category IS NULL OR category = :category)
  AND (:campus IS NULL OR campus = :campus)
  AND (:dept IS NULL OR dept = :dept)
  AND (
    lower(title) LIKE :kw
    OR lower(dept) LIKE :kw
    OR lower(keywords) LIKE :kw
    OR lower(venue) LIKE :kw
    OR lower(materials) LIKE :kw
  )
ORDER BY COALESCE(updated_at, '') DESC, title
LIMIT :limit OFFSET :offset
"""

SEARCH_COUNT_SQL = """
SELECT COUNT(*) AS n
FROM guides
WHERE status = 'published'
  AND (:category IS NULL OR category = :category)
  AND (:campus IS NULL OR campus = :campus)
  AND (:dept IS NULL OR dept = :dept)
  AND (
    lower(title) LIKE :kw
    OR lower(dept) LIKE :kw
    OR lower(keywords) LIKE :kw
    OR lower(venue) LIKE :kw
    OR lower(materials) LIKE :kw
  )
"""


def like_term(query: str) -> str:
    """`%关键词%`（小写）。通配符不转义：这里是参数化查询，且指南全文由我们自己维护。"""
    return f"%{query.strip().lower()}%"

DEPT_SQL = """
SELECT dept, COUNT(*) AS n
FROM guides
WHERE status = 'published' AND dept <> ''
GROUP BY dept
ORDER BY n DESC, dept
"""
