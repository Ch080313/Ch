"""办事指南的纯逻辑（无 FastAPI / 无 SQLAlchemy，可离线断言）。

为什么单独一层：指南的「排序 + 摘要 + 数据校验」是产品规则，不应该绑在 SQL 或路由上。
搜索引擎需要的关键词命中分也在这里，保证「列表搜索」与「详情页推荐」用同一套打分。
"""

from __future__ import annotations

from typing import Any

# 字段权重：标题命中最重，关键词次之，材料/步骤说明只做兜底
W_TITLE = 6.0
W_TITLE_PREFIX = 2.0
W_KEYWORDS = 4.0
W_DEPT = 2.0
W_MATERIALS = 2.0
W_STEPS = 1.0
W_VENUE = 1.0

REQUIRED_FIELDS = ("id", "slug", "title", "dept", "category", "campus")


def split_lines(text: str | list[str] | tuple[str, ...] | None) -> list[str]:
    """把换行分隔的文本切成数组，顺手去掉空行与首尾空白。

    已经是列表时原样清理：调用方既可能传 DB 里的换行文本，也可能传已切好的列表。
    """
    if not text:
        return []
    if isinstance(text, (list, tuple)):
        return [str(line).strip() for line in text if str(line).strip()]
    return [line.strip() for line in str(text).splitlines() if line.strip()]


def normalize(guide: dict[str, Any]) -> dict[str, Any]:
    """DB 行 → 可直接返回前端的 dict（列表字段切片、缺省值补齐）。"""
    out = dict(guide)
    for key in ("materials", "steps", "keywords"):
        value = out.get(key)
        out[key] = value if isinstance(value, list) else split_lines(value)
    out["venue"] = out.get("venue") or ""
    out["hours"] = out.get("hours") or ""
    out["phone"] = out.get("phone") or ""
    out["duration"] = out.get("duration") or ""
    out["fee"] = out.get("fee") or ""
    out["url"] = out.get("url")
    out["updated_at"] = out.get("updated_at")
    return out


def hit_text(guide: dict[str, Any]) -> str:
    """参与关键词匹配的全文（小写）。"""
    parts = [
        str(guide.get("title") or ""),
        str(guide.get("dept") or ""),
        str(guide.get("venue") or ""),
        " ".join(split_lines(guide.get("keywords"))),
        " ".join(split_lines(guide.get("materials"))),
        " ".join(split_lines(guide.get("steps"))),
    ]
    return " ".join(parts).lower()


def score(guide: dict[str, Any], query: str) -> float:
    """命中分：标题整串 6、标题前缀 +2、关键词 4、部门 2、材料 2、步骤 1、地点 1。"""
    q = query.strip().lower()
    if not q:
        return 0.0
    title = str(guide.get("title") or "").lower()
    total = 0.0
    if q in title:
        total += W_TITLE
        if title.startswith(q):
            total += W_TITLE_PREFIX
    if q in str(guide.get("keywords") or "").lower():
        total += W_KEYWORDS
    if q in str(guide.get("dept") or "").lower():
        total += W_DEPT
    if q in str(guide.get("materials") or "").lower():
        total += W_MATERIALS
    if q in str(guide.get("steps") or "").lower():
        total += W_STEPS
    if q in str(guide.get("venue") or "").lower():
        total += W_VENUE
    return total


def search(
    guides: list[dict[str, Any]],
    query: str,
    *,
    category: str | None = None,
    campus: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """带条件过滤 + 关键词排序；无关键词时按更新时间倒序。"""
    rows = [
        normalize(g)
        for g in guides
        if (category is None or g.get("category") == category)
        and (campus is None or g.get("campus") == campus)
    ]
    q = query.strip()
    if q:
        scored = [(score(g, q), g) for g in rows]
        scored = [(s, g) for s, g in scored if s > 0]
        scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("updated_at") or "")), reverse=False)
        return [g for _, g in scored[:limit]]
    rows.sort(key=lambda g: str(g.get("updated_at") or ""), reverse=True)
    return rows[:limit]


def summary(guide: dict[str, Any]) -> str:
    """列表卡片用的一句话：办理时长 · 费用 · 地点。"""
    bits = [str(guide.get("duration") or "").strip(), str(guide.get("fee") or "").strip()]
    place = str(guide.get("venue") or "").strip()
    text = " · ".join(b for b in bits if b)
    if place:
        text = f"{text} ｜ {place}" if text else place
    return text


def validate(guide: dict[str, Any]) -> list[str]:
    """返回问题列表（空 = 合法）。种子数据与后台录入共用。"""
    problems: list[str] = []
    for field in REQUIRED_FIELDS:
        if not str(guide.get(field) or "").strip():
            problems.append(f"缺少必填字段：{field}")
    steps = split_lines(guide.get("steps"))
    if len(steps) < 2:
        problems.append("办理步骤至少要有 2 步")
    if not split_lines(guide.get("materials")):
        problems.append("材料清单不能为空（没有材料也要写「无需材料」）")
    if not str(guide.get("hours") or "").strip():
        problems.append("缺少办理时间")
    return problems

def faq_of(guide: dict[str, Any]) -> list[dict[str, str]]:
    """把「问题::回答」逐行文本解析成结构化 FAQ。

    容错：没有分隔符的行直接跳过——宁可少显示一条，也不把回答当问题抛出去。
    """
    value = guide.get("faq")
    if isinstance(value, list):
        lines = [str(v) for v in value]
    else:
        lines = [line for line in str(value or "").splitlines() if line.strip()]
    out: list[dict[str, str]] = []
    for line in lines:
        if "::" not in line:
            continue
        question, answer = line.split("::", 1)
        question = question.strip()
        answer = answer.strip()
        if question and answer:
            out.append({"q": question, "a": answer})
    return out

_UNIT_MINUTES = {"分钟": 1, "小时": 60, "工作日": 480, "天": 1440}

# 先命中「当场」这类无数字的说法
_INSTANT = ("当场", "即时", "立即", "随到随办")


def duration_minutes(text: str) -> int | None:
    """把「多久能办完」估成分钟数，估不出来返回 None。

    只取第一个「数字 + 单位」，因为办理时长里常混着别的数量
    （「借期 30 天，可续借 2 次」「首次评估 30 分钟，咨询 50 分钟/次」），
    取最小值或求和都会算出荒谬结果；「当场」按 1 分钟处理，排在最前面。
    """
    raw = str(text or "")
    if not raw:
        return None
    for word in _INSTANT:
        if word in raw:
            return 1
    import re

    # 允许「3 个工作日」这种带量词的说法；多处出现时取最小，因为「紧急 2 小时」才是用户关心的
    found = re.findall(r"(\d+)\s*个?\s*(分钟|小时|工作日|天)", raw)
    if not found:
        return None
    return min(int(n) * _UNIT_MINUTES[unit] for n, unit in found)



def sort_guides(guides: list[dict], sort: str = "recent") -> list[dict]:
    """`fast` 按估出来的办理时长升序，估不出的排最后；`recent` 保持 SQL 的更新时间倒序。"""
    if sort != "fast":
        return guides
    return sorted(
        guides,
        key=lambda g: (
            duration_minutes(str(g.get("duration") or "")) is None,
            duration_minutes(str(g.get("duration") or "")) or 10**9,
            str(g.get("title") or ""),
        ),
    )

def siblings(guide: dict, pool: list[dict], *, limit: int = 3) -> list[dict]:
    """同一部门 / 同类目 / 同校区的其他指南。

    排序侧重“同一个窗口办完”：部门相同权重最高（同一批人、同一个办公室），
    类目次之，校区只做兜底——很多指南本身就是「各校区都能办」。
    """
    target_dept = str(guide.get("dept") or "").strip()
    target_cat = str(guide.get("category") or "")
    target_campus = str(guide.get("campus") or "")
    target_id = str(guide.get("id") or "")

    scored: list[tuple[float, str, dict]] = []
    for row in pool:
        if str(row.get("id") or "") == target_id:
            continue
        if str(row.get("status") or "published") != "published":
            continue
        score = 0.0
        dept = str(row.get("dept") or "").strip()
        if target_dept and dept == target_dept:
            score += 6.0
        if target_cat and str(row.get("category") or "") == target_cat:
            score += 3.0
        if target_campus and str(row.get("campus") or "") == target_campus:
            score += 1.0
        if score <= 0:
            continue
        reason = "同部门" if target_dept and dept == target_dept else (
            "同类目" if str(row.get("category") or "") == target_cat else "同校区"
        )
        scored.append((score, reason, dict(row)))

    scored.sort(key=lambda item: (-item[0], str(item[2].get("title") or "")))
    out: list[dict] = []
    for _, reason, row in scored[: max(1, limit)]:
        row["reason"] = reason
        out.append(row)
    return out
