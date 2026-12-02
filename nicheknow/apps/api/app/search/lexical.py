"""词法检索：字段加权的 BM25。

字段权重按“用户先看什么”排：标题 > 标签 > 分类 > 主办 > 摘要。BM25 的 tf 饱和能避免
摘要里反复出现“讲座”把标题命中的结果压下去——这正是 pkuknow 那种 LIKE 打分的通病。
"""

from __future__ import annotations

import math
from collections import defaultdict

from .tokenize import tokenize

FIELD_WEIGHTS: dict[str, float] = {
    "title": 3.0,
    "tags": 2.2,
    "category": 1.6,
    "organizer": 1.4,
    "source": 1.2,
    "venue": 1.0,
    "summary": 1.0,
}

K1 = 1.2
B = 0.75


class LexicalIndex:
    """小型倒排索引：内存常驻，条目数在十万级以内都够用。"""

    def __init__(self, docs: list[dict[str, str]]) -> None:
        self.n = len(docs)
        self.postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
        self.doc_len: list[int] = []
        self._build(docs)
        self.avg_len = (sum(self.doc_len) / self.n) if self.n else 0.0
        self.idf: dict[str, float] = {
            term: math.log(1 + (self.n - len(plist) + 0.5) / (len(plist) + 0.5))
            for term, plist in self.postings.items()
        }

    def _build(self, docs: list[dict[str, str]]) -> None:
        for idx, doc in enumerate(docs):
            weighted: dict[str, float] = defaultdict(float)
            raw_len = 0
            for field, weight in FIELD_WEIGHTS.items():
                for token in tokenize(doc.get(field, "")):
                    weighted[token] += weight
                    raw_len += 1
            for token, tf in weighted.items():
                self.postings[token].append((idx, tf))
            self.doc_len.append(raw_len)

    def score(self, terms: list[tuple[str, float]], limit: int | None = None) -> list[tuple[int, float]]:
        """terms 为 (检索词, 权重)；返回 (文档下标, 分数) 降序。"""
        scores: dict[int, float] = defaultdict(float)
        touched: set[str] = set()
        for term, qweight in terms:
            if term in touched:
                continue
            touched.add(term)
            plist = self.postings.get(term)
            if not plist:
                continue
            idf = self.idf[term]
            for idx, tf in plist:
                norm = K1 * (1 - B + B * (self.doc_len[idx] / self.avg_len if self.avg_len else 1))
                scores[idx] += qweight * idf * (tf * (K1 + 1)) / (tf + norm)
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        return ranked[:limit] if limit else ranked
