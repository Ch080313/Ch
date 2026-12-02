"""去重：标题归一 + SimHash。

同一场活动常被学院号、校团委号、辅导员转发多次，标题只差几个字；
骨架期用 64 位 SimHash 的汉明距离 ≤ 3 判定近似重复（不需要分词库），
接入 Meilisearch 后再补语义相似度（embedding 余弦）。
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

_PUNCT_RE = re.compile(r"[\s\u3000!-/:-@\[-`{-~，。、；：？！“”‘’（）《》【】…—·]+")
# 括号里常是"（更新）""（第二轮）""【置顶】"这类噪声，先整段删掉
_BRACKET_RE = re.compile(r"[（(【\[][^）)】\]]{0,24}[）)】\]]")
_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[a-zA-Z0-9]+")

HAMMING_THRESHOLD = 3


def norm_title(title: str) -> str:
    text = unicodedata.normalize("NFKC", title).lower()
    text = _BRACKET_RE.sub("", text)
    return _PUNCT_RE.sub("", text)


def _tokens(text: str) -> list[str]:
    """中文按字二元组 + 英文数字词，避免依赖 jieba。"""
    chars = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = ["".join(chars[i : i + 2]) for i in range(len(chars) - 1)]
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    return bigrams + words


def simhash(text: str) -> int:
    vector = [0] * 64
    for token in _tokens(text):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "big")
        for bit in range(64):
            vector[bit] += 1 if value >> bit & 1 else -1
    result = 0
    for bit in range(64):
        if vector[bit] > 0:
            result |= 1 << bit
    return result


def hamming(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def is_duplicate(title_a: str, title_b: str) -> bool:
    if norm_title(title_a) == norm_title(title_b):
        return True
    return hamming(simhash(title_a), simhash(title_b)) <= HAMMING_THRESHOLD


def find_duplicate(title: str, existing: list[tuple[str, str]]) -> str | None:
    """existing: [(item_id, title)]，返回命中的 item_id。"""
    for item_id, other in existing:
        if is_duplicate(title, other):
            return item_id
    return None
