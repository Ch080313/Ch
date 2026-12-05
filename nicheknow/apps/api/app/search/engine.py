"""混合检索：查询理解 → 词法召回 + 语义召回 → RRF 融合 → 加权排序。

对外只有 `search()` / `browse()` 两个入口，请求/响应形状与骨架期完全一致，
前端不需要知道底层是内存索引还是 Meilisearch——第 3 步只是把“实现”换掉。

排序公式（与 PRD §4.5、TECH_DESIGN §4.4 对齐）：

    score = 0.55 * rel + 0.20 * fresh + 0.15 * auth + 0.10 * complete

rel 由 RRF 归一化得到，关键词权重 1.0、语义权重 0.6，k=60。
"""

from __future__ import annotations

import difflib
import math
import time
from collections import defaultdict
from dataclasses import replace
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ..db.seed_data import CAMPUS_NAMES, ITEM_SOURCE, SOURCES_RAW
from ..schemas import CategorySlug, CampusSlug, Item, SearchIntent, SearchResult
from . import dictionary
from . import pinyin
from .lexical import LexicalIndex

# 来源 id → 展示名：按来源筛选时条目上只有 source_name，所以两边都认
_SOURCE_NAMES = {str(s["id"]): str(s["name"]) for s in SOURCES_RAW}



def _signup_ok(item, signup: str | None) -> bool:
    """报名状态筛选：yes=需要报名；no=不用报名、直接能去（只算有开始时间的活动，通知不算“能去”）。"""
    if not signup:
        return True
    if signup == "yes":
        return bool(item.need_signup)
    if signup == "no":
        return bool(item.starts_at) and not item.need_signup
    return True


def _matches_source(item: Item, source: str) -> bool:
    """来源筛选：先认 id→名称，再认登记的采集映射（演示数据靠它）。"""

    if source in _SOURCE_NAMES and item.source_name == _SOURCE_NAMES[source]:
        return True
    return ITEM_SOURCE.get(item.id) == source
from .tokenize import normalize, query_tokens, split_terms
from .vector import VectorIndex

RRF_K = 60
W_KEYWORD = 1.0
W_VECTOR = 0.6
RECALL_LIMIT = 100
# 语义召回的相关度地板：低于它的向量命中基本都是“共享了几个常用字”的噪声
VECTOR_FLOOR = 0.28
# 查询侧单字（如“讲座”切出的“讲”“座”）的信息量远低于二元组
SINGLE_WEIGHT = 0.35

W_REL, W_FRESH, W_AUTH, W_COMPLETE = 0.55, 0.20, 0.15, 0.10

# 结果排序模式：相关度（默认）/ 最新发布 / 即将开始（仅未发生的活动与通知，按开始时间正序）
SORTS = ("relevance", "latest", "upcoming")

CATEGORY_NAMES: dict[str, str] = {
    "arts": "文体活动",
    "recruitment": "社团招新",
    "lectures": "讲座论坛",
    "skills": "技能学习",
    "careers": "就业实习",
    "campus": "校园通知",
    "research": "科研学术",
    "departments": "院系动态",
    "life": "生活服务",
    "academics": "教务学业",
    "scholarships": "奖助学金",
    "services": "办事服务",
}

_TIERS: dict[str, str] = {str(s["name"]): str(s["tier"]) for s in SOURCES_RAW}


@dataclass(slots=True)
class Understanding:
    raw: str
    tokens: list[str]
    weighted_terms: list[tuple[str, float]]
    highlight: list[str]
    category: str | None
    campus: str | None
    need_signup: bool | None
    hints: list[str]


class SearchEngine:
    def __init__(self, items: list[Item]) -> None:
        self.items = items
        self.docs = [_doc_of(item) for item in items]
        self.lexical = LexicalIndex(self.docs)
        self.vectors = VectorIndex([_blob(doc) for doc in self.docs])
        self.fingerprint = (
            len(items),
            tuple(i.id for i in items),
            _moment(items[-1]).isoformat() if items else "",
        )

    # ---- 查询理解 ----

    def understand(
        self,
        query: str,
        *,
        category: str | None = None,
        campus: str | None = None,
        need_signup: bool | None = None,
    ) -> Understanding:
        slots = dictionary.fill_slots(query)
        tokens = query_tokens(query)
        weighted: list[tuple[str, float]] = [
            (t, SINGLE_WEIGHT if len(t) == 1 else 1.0) for t in tokens
        ]
        seen = set(tokens)
        for token in tokens:
            base = SINGLE_WEIGHT if len(token) == 1 else 1.0
            for alias in dictionary.expand(token):
                if alias not in seen:
                    seen.add(alias)
                    weighted.append((alias, 0.7 * base))
        highlight = [t for t in split_terms(query) if len(t) >= 2]
        # 拼音查询：拼音串本身不可能出现在中文语料里，先还原成中文词再参与召回
        pinyin_terms: list[str] = []
        pin_category: str | None = None
        pin_campus: str | None = None
        if pinyin.is_pinyin_query(query.strip()):
            pinyin_terms = pinyin.expand(query)
            if not pinyin_terms:
                pinyin_terms = pinyin.fuzzy_words(query, limit=2)
            for term in pinyin_terms:
                if term not in seen:
                    seen.add(term)
                    weighted.append((term, 1.0))
                # 还原出来的如果是分类名/校区名，顺带把槽位也填上：
                # jlh → 九龙湖校区，jiangzuo → 讲座分类
                for slug, name in CATEGORY_NAMES.items():
                    if term == name and pin_category is None:
                        pin_category = slug
                pin_campus = pin_campus or dictionary.campus_of(term)
            highlight.extend(pinyin_terms)
        # 同义扩展只在确实命中语料时参与高亮，避免把无关词描黄
        for alias in list(dictionary.expand(query.strip()))[:4]:
            if any(alias in doc["title"] or alias in doc["summary"] for doc in self.docs):
                highlight.append(alias)
        return Understanding(
            raw=query,
            tokens=tokens,
            weighted_terms=weighted,
            highlight=list(dict.fromkeys(highlight)),
            category=category or slots.category or pin_category,
            campus=campus or slots.campus or pin_campus,
            need_signup=need_signup if need_signup is not None else slots.need_signup,
            hints=slots.hints,
        )

    # ---- 排序 ----

    def _strong_docs(self, terms: list[tuple[str, float]]) -> set[int]:
        """至少命中一个二元组/词的文档集合（单字不算）。"""
        docs: set[int] = set()
        for term, _ in terms:
            if len(term) < 2:
                continue
            for idx, _tf in self.lexical.postings.get(term, ()):  # noqa: PERF401
                docs.add(idx)
        return docs

    def _apply_filters(
        self,
        idxs: list[int],
        *,
        category: str | None,
        campus: str | None,
        need_signup: bool | None,
    ) -> list[int]:
        out = []
        for i in idxs:
            item = self.items[i]
            if category and item.category != category:
                continue
            if campus and item.campus != campus:
                continue
            if need_signup is not None and item.need_signup is not need_signup:
                continue
            out.append(i)
        return out

    def search(
        self,
        query: str,
        *,
        category: CategorySlug | None = None,
        campus: CampusSlug | None = None,
        need_signup: bool | None = None,
        signup: str | None = None,
        source: str | None = None,
        since_days: int | None = None,
        page: int = 1,
        page_size: int = 10,
        sort: str = "relevance",
    ) -> SearchResult:
        started = time.perf_counter()
        if sort not in SORTS:
            raise ValueError(f"未知排序：{sort}（可选 {', '.join(SORTS)}）")
        if not query.strip():
            return self.browse(
                category=category,
                campus=campus,
                need_signup=need_signup,
                signup=signup,
                source=source,
                since_days=since_days,
                page=page,
                page_size=page_size,
                sort=sort,
            )

        u = self.understand(query, category=category, campus=campus, need_signup=need_signup)
        keyword_hits = self.lexical.score(u.weighted_terms, limit=RECALL_LIMIT)
        vector_hits = [
            (idx, score) for idx, score in self.vectors.search(query, limit=RECALL_LIMIT) if score >= VECTOR_FLOOR
        ]
        lex_score = dict(keyword_hits)

        fused: dict[int, float] = defaultdict(float)
        for rank, (idx, _) in enumerate(keyword_hits, start=1):
            fused[idx] += W_KEYWORD / (RRF_K + rank)
        for rank, (idx, _) in enumerate(vector_hits, start=1):
            fused[idx] += W_VECTOR / (RRF_K + rank)

        # 只靠单字命中的文档不算数：“奖学经”里那个“学”会和所有“大学”撞上
        strong = self._strong_docs(u.weighted_terms) | {idx for idx, _ in vector_hits}
        candidates = [i for i in fused if i in strong]
        # 来源与时间窗筛选先收紧候选，避免“先分页再过滤”出现空页
        now_utc = datetime.now(timezone.utc)
        if source:
            candidates = [i for i in candidates if _matches_source(self.items[i], source)]
        if since_days:
            candidates = [i for i in candidates if _within_days(self.items[i], since_days, now_utc)]
        if signup:
            candidates = [i for i in candidates if _signup_ok(self.items[i], signup)]

        filters_on = bool(
            u.category or u.campus or u.need_signup is not None or source or since_days or signup
        )
        filtered = self._apply_filters(
            candidates, category=u.category, campus=u.campus, need_signup=u.need_signup
        )
        if not filtered and u.need_signup is not None and len([w for w in split_terms(query) if w]) >= 2:
            # 「报名」这类词更像“想要什么”，不该把没标报名的活动全毙掉：先松掉报名条件再试
            relaxed = self._apply_filters(candidates, category=u.category, campus=u.campus, need_signup=None)
            if relaxed:
                filtered = relaxed
                u = replace(u, need_signup=None)

        if not filtered and filters_on:
            # 纯意图查询（“报名”“牌区”）：词面命中被条件过滤光了，就退化为带条件的浏览
            pool = [
                i
                for i in range(len(self.items))
                if (not source or _matches_source(self.items[i], source))
                and (not since_days or _within_days(self.items[i], since_days, now_utc))
                and _signup_ok(self.items[i], signup)
            ]
            filtered = self._apply_filters(
                pool, category=u.category, campus=u.campus, need_signup=u.need_signup
            )
        if not filtered:
            return SearchResult(
                items=[],
                total=0,
                page=page,
                page_size=page_size,
                took_ms=int((time.perf_counter() - started) * 1000),
                terms=u.highlight,
                intent=SearchIntent(**_intent_payload(u, explicit_category=category, explicit_campus=campus)),
                suggestion=self.suggest(query),
            )

        # 多词查询：先看有多少条能“全中”，能全中就只给全中的（“讲座 九龙湖”不该混进全校讲座）
        terms = [w for w in split_terms(query) if w.strip()]
        coverage: dict[int, int] = {}
        if len(terms) >= 2:
            coverage = {i: _coverage(self.items[i], terms) for i in filtered}
            best = max(coverage.values(), default=0)
            if best == len(terms):
                filtered = [i for i in filtered if coverage.get(i, 0) == len(terms)]

        top = max((fused.get(i, 0.0) for i in filtered), default=0.0) or 1.0
        now = datetime.now(timezone.utc)

        ranked: list[tuple[float, int]] = []
        for idx in filtered:
            # 融合分只说明“排得靠前”，绝对相关度还要看 BM25 命中的强度
            rel = 0.5 * (fused.get(idx, 0.0) / top) + 0.5 * _saturate(lex_score.get(idx, 0.0))
            score = (
                W_REL * rel
                + W_FRESH * _freshness(self.items[idx], now)
                + W_AUTH * _authority(self.items[idx])
                + W_COMPLETE * _completeness(self.items[idx])
            )
            if coverage:
                # 全中相同的候选之间，命中词更多的排前面（“九龙湖 讲座 报名”三层都沾的优先）
                rel = min(1.0, rel + 0.04 * coverage.get(idx, 0))
                score = (
                    W_REL * rel
                    + W_FRESH * _freshness(self.items[idx], now)
                    + W_AUTH * _authority(self.items[idx])
                    + W_COMPLETE * _completeness(self.items[idx])
                )
            ranked.append((score, idx))
        ranked.sort(key=lambda pair: (pair[0], _recency_key(self.items[pair[1]])), reverse=True)
        ranked = self._reorder(ranked, sort)

        total = len(ranked)
        start = max(0, (page - 1) * page_size)
        page_items = [self.items[i] for _, i in ranked[start : start + page_size]]
        suggestion = None
        if total == 0:
            suggestion = self.suggest(query)

        return SearchResult(
            items=page_items,
            total=total,
            page=page,
            page_size=page_size,
            took_ms=int((time.perf_counter() - started) * 1000),
            terms=u.highlight,
            intent=SearchIntent(**_intent_payload(u, explicit_category=category, explicit_campus=campus)),
            suggestion=suggestion,
        )

    def _reorder(self, ranked: list[tuple[float, int]], sort: str) -> list[tuple[float, int]]:
        """按用户选择的排序方式重排给定候选；分页在重排之后做，保证「最新」是真最新。"""
        if sort == "latest":
            return sorted(ranked, key=lambda pair: _recency_key(self.items[pair[1]]), reverse=True)
        if sort == "upcoming":
            now = datetime.now(timezone.utc)
            future = [pair for pair in ranked if _moment(self.items[pair[1]]) >= now]
            return sorted(future, key=lambda pair: _moment(self.items[pair[1]]))
        return ranked

    def browse(
        self,
        *,
        category: CategorySlug | None = None,
        campus: CampusSlug | None = None,
        need_signup: bool | None = None,
        signup: str | None = None,
        kind: str | None = None,
        source: str | None = None,
        since_days: int | None = None,
        page: int = 1,
        page_size: int = 10,
        sort: str = "relevance",
    ) -> SearchResult:
        started = time.perf_counter()
        now_utc = datetime.now(timezone.utc)
        rows = [
            i
            for i, item in enumerate(self.items)
            if (not source or _matches_source(item, source))
            and (not since_days or _within_days(item, since_days, now_utc))
            and (not category or item.category == category)
            and (not campus or item.campus == campus)
            and (need_signup is None or item.need_signup is need_signup)
            and _signup_ok(item, signup)
            and (kind not in ("event", "notice") or item.kind == kind)
        ]
        if sort == "upcoming":
            now = datetime.now(timezone.utc)
            rows = [i for i in rows if _moment(self.items[i]) >= now]
            rows.sort(key=lambda i: _moment(self.items[i]))
        elif sort == "latest":
            rows.sort(key=lambda i: _recency_key(self.items[i]), reverse=True)
        else:
            rows.sort(key=lambda i: _recency_key(self.items[i]), reverse=True)
        start = max(0, (page - 1) * page_size)
        return SearchResult(
            items=[self.items[i] for i in rows[start : start + page_size]],
            total=len(rows),
            page=page,
            page_size=page_size,
            took_ms=int((time.perf_counter() - started) * 1000),
        )

    # ---- 零结果兜底 ----

    def suggest(self, query: str) -> str | None:
        raw = query.strip()
        # 拼音：jiangzuo → 讲座；jiangzhuo 也能猜出来
        if pinyin.is_pinyin_query(raw):
            exact = pinyin.expand(raw, limit=1)
            if exact:
                return exact[0]
            fuzzy = pinyin.fuzzy_words(raw, limit=1)
            if fuzzy:
                return fuzzy[0]
        pool = dictionary.vocabulary()
        for term in split_terms(query) or [query.strip()]:
            match = difflib.get_close_matches(term, pool, n=1, cutoff=0.6)
            if match and match[0] not in (term, query.strip()):
                return match[0]
        # 退一步：语料里出现过的词，按最长公共子串挑一个
        best, best_len = None, 1
        for doc in self.docs:
            for term in (doc["title"], doc["category"]):
                for hit in split_terms(term):
                    for word in split_terms(query):
                        common = _lcs(word, hit)
                        if common > best_len:
                            best, best_len = hit, common
        return best

    # ---- 输入建议（搜索下拉） ----

    def suggest_many(self, query: str, limit: int = 8) -> list[dict[str, object]]:
        """返回下拉建议：空查询给热词，有查询按“前缀 → 包含 → 模糊”排序。

        只依赖内存里的分类名、校区别名、词典与语料标题，不查库；
        Meilisearch 上线后这一层可以直接换成 `/indexes/items/search` 的
        `attributesToRetrieve=[title]` 取 top-N，对外的 Suggestion 形状不变。
        """
        limit = max(1, min(limit, 10))
        raw = query.strip()
        out: list[dict[str, object]] = []
        seen: set[str] = set()

        def push(text: str, kind: str, count: int = 0) -> None:
            text = (text or "").strip()
            if not text or text in seen or len(out) >= limit:
                return
            seen.add(text)
            out.append({"text": text, "kind": kind, "count": count})

        if not raw:
            for word in dictionary.HOT_QUERIES:
                push(word, "hot")
            return out

        low = normalize(raw)
        # 1) 站内固定词表：分类名 > 校区 > 热词 > 词典词条 > 来源名
        fixed: list[tuple[str, str]] = []
        fixed += [(name, "category") for name in CATEGORY_NAMES.values()]
        for name in dictionary.CAMPUS_ALIASES:
            fixed.append((name, "campus"))
        fixed += [(w, "hot") for w in dictionary.HOT_QUERIES]
        fixed += [(w, "keyword") for w in dictionary.SYNONYMS]
        fixed += [(name, "source") for name in _TIERS]

        ranked: list[tuple[int, int, str, str]] = []
        for text, kind in fixed:
            t = normalize(text)
            if t.startswith(low):
                ranked.append((0, -len(t), text, kind))
            elif low in t:
                ranked.append((1, -len(t), text, kind))
        for _, _, text, kind in sorted(ranked):
            push(text, kind)

        # 2) 语料标题：短标题优先，长标题容易被截断
        hits = [d["title"] for d in self.docs if low in normalize(d["title"])]
        for title in sorted(set(hits), key=len)[:3]:
            push(title, "title")

        # 3) 兜底模糊：只对固定词表做，避免把标题的近邻也塞进来
        if len(out) < limit:
            pool = [text for text, _ in fixed]
            for match in difflib.get_close_matches(low, pool, n=limit, cutoff=0.55):
                kind = next(k for text, k in fixed if text == match)
                push(match, kind)

        return out


# ---- 特征计算 ----


def _doc_of(item: Item) -> dict[str, str]:
    return {
        "title": item.title,
        "tags": " ".join(item.tags),
        "category": CATEGORY_NAMES.get(item.category, item.category),
        "organizer": item.organizer,
        "source": item.source_name,
        "venue": item.venue,
        "summary": item.summary,
    }


def _blob(doc: dict[str, str]) -> str:
    """语义向量的输入：标题与摘要最相关，重复一次等于加权。"""
    return " ".join([doc["title"], doc["title"], doc["tags"], doc["category"], doc["organizer"], doc["summary"]])


def _intent_payload(u, *, explicit_category=None, explicit_campus=None) -> dict[str, object]:
    """只回报“服务端自己猜的”意图；用户手动点的筛选由前端自己标。"""
    category = u.category if u.category and u.category != explicit_category else None
    if category and u.raw.strip() in dictionary.CATEGORY_HINTS.get(category, ()):
        # 用户直接搜了分类词（“讲座”），再提示“已按讲座理解”只是噪音
        category = None
    campus = u.campus if u.campus and u.campus != explicit_campus else None
    return {
        "category": category,
        "category_name": CATEGORY_NAMES.get(category, "") if category else "",
        "campus": campus,
        "campus_name": CAMPUS_NAMES.get(campus, "") if campus else "",
        "need_signup": u.need_signup,
    }


def _coverage(item, terms: list[str]) -> int:
    """这条内容命中了几个查询词（标题/摘要/标签/地点/主办/分类/来源）。"""
    hay = " ".join(
        [
            str(getattr(item, "title", "") or ""),
            str(getattr(item, "summary", "") or ""),
            " ".join(getattr(item, "tags", []) or []),
            str(getattr(item, "venue", "") or ""),
            str(getattr(item, "organizer", "") or ""),
            str(getattr(item, "category_name", "") or ""),
            str(getattr(item, "source_name", "") or ""),
        ]
    ).lower()
    return sum(1 for term in terms if term.lower() in hay)


def _saturate(score: float) -> float:
    """BM25 分数压到 [0,1)：2 分左右即视为强命中，避免长文档靠词频刷分。"""
    return score / (score + 2.5) if score > 0 else 0.0


def _moment(item: Item) -> datetime:
    """取条目的时间基准；演示数据里可能是 ISO 字符串，这里统一成带时区的 datetime。"""
    value = item.starts_at or item.published_at
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone(timedelta(hours=8)))
    return value


def _published_moment(item: Item) -> datetime:
    """条目的发布时间（没有就退回活动开始时间），用于「近 7 天」这类窗口筛选。"""

    value = item.published_at or item.starts_at
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return datetime.now(timezone.utc)
    if not isinstance(value, datetime):
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone(timedelta(hours=8)))
    return value


def _within_days(item: Item, days: int, now: datetime) -> bool:
    return _published_moment(item) >= now - timedelta(days=days)


def _freshness(item: Item, now: datetime) -> float:
    moment = _moment(item)
    days = (moment - now).total_seconds() / 86400
    if days >= 0:
        # 未来活动越近越有价值，但不惩罚“一个月后”的讲座
        return 1.0 if days <= 30 else 0.85
    return math.exp(days / 45.0)


def _authority(item: Item) -> float:
    tier = _TIERS.get(item.source_name, "B")
    base = {"A": 1.0, "B": 0.7, "C": 0.45}.get(tier, 0.6)
    return base if item.is_official else base * 0.7


def _completeness(item: Item) -> float:
    checks = [
        bool(item.summary.strip()),
        bool(item.organizer.strip()),
        bool(item.venue.strip()) or item.campus == "online",
        bool(item.tags),
        (not item.need_signup) or bool(item.signup_url),
        item.kind != "event" or item.starts_at is not None,
    ]
    return sum(checks) / len(checks)


def _recency_key(item: Item) -> str:
    return _moment(item).isoformat()


def _lcs(a: str, b: str) -> int:
    best = 0
    prev = [0] * (len(b) + 1)
    for ch in a:
        cur = [0] * (len(b) + 1)
        for j, other in enumerate(b, start=1):
            if ch == other:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


# ---- 引擎缓存：同一批条目只建一次索引 ----

_CACHE: dict[tuple, SearchEngine] = {}


def get_engine(items: list[Item]) -> SearchEngine:
    key = (len(items), tuple(i.id for i in items), _moment(items[-1]).isoformat() if items else "")
    engine = _CACHE.get(key)
    if engine is None:
        engine = SearchEngine(items)
        _CACHE.clear()
        _CACHE[key] = engine
    return engine


def clear_cache() -> None:
    _CACHE.clear()
