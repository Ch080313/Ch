"""语义召回：可插拔的向量编码。

生产环境用 bge-small-zh-v1.5（512 维）+ pgvector HNSW；本机没有模型权重、没有网络，
所以这里提供一个**确定性**的哈希向量作为离线替代：同一个词永远落在同一维度上，
余弦相似度能表达“同义/近义表述”的一部分效果（例如“招聘宣讲”与“宣讲会”共享词），
足以把混合召回的接口、融合与排序链路跑通并验证。

换真模型只需要实现 `encode(text) -> list[float]` 并保证归一化，其余代码不变。
"""

from __future__ import annotations

import hashlib
import math

from .tokenize import tokenize

DIM = 256


def encode(text: str) -> list[float]:
    vec = [0.0] * DIM
    for token in tokenize(text):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % DIM
        sign = 1.0 if digest[4] & 1 else -1.0
        # 长词（整词）比单字更有信息量
        vec[idx] += sign * (1.0 + 0.25 * min(len(token), 6))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


class VectorIndex:
    """暴力检索：几千条以内足够快；上量后换 pgvector/HNSW。"""

    def __init__(self, texts: list[str]) -> None:
        self.vectors = [encode(t) for t in texts]

    def search(self, query: str, limit: int = 100) -> list[tuple[int, float]]:
        qv = encode(query)
        scored = [(i, cosine(qv, v)) for i, v in enumerate(self.vectors)]
        scored.sort(key=lambda kv: kv[1], reverse=True)
        return [(i, s) for i, s in scored[:limit] if s > 0]
