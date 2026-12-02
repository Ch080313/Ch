"""分词与归一：中文按「单字 + 二元组」，英文/数字按词。

为什么不依赖 jieba：部署环境要能离线跑（本机没有网络装包），而且检索侧和索引侧必须
用同一套分词，否则召回率会被无声地砍掉。二元组（bigram）对中文短查询的召回足够好，
代价是倒排表更大——对校园站这种十万级条目量完全可接受。

生产环境如果换成 jieba 自定义词典，这里只改 `tokenize()`，索引与查询两侧同时生效。
"""

from __future__ import annotations

import re
import unicodedata

_ASCII_WORD = re.compile(r"[a-z0-9][a-z0-9+#._-]*")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")

# 搜索时不该参与打分的虚词（只影响查询侧，索引侧照常建，避免文档里出现被误伤）
STOPWORDS = frozenset(
    "的 了 是 在 和 与 及 或 我 你 他 她 它 们 有 没有 吗 呢 吧 啊 呀 请问 请 想 找 查 看看 一下 关于 相关 什么 怎么 如何 哪些 哪个 这个 那个".split()
)


def normalize(text: str) -> str:
    """全角转半角、英文小写；保留中文原样。"""
    return unicodedata.normalize("NFKC", text or "").lower().strip()


def tokenize(text: str) -> list[str]:
    """文本 → 检索词列表（位置信息丢失，BM25 不需要）。"""
    norm = normalize(text)
    out: list[str] = []
    for m in _ASCII_WORD.finditer(norm):
        word = m.group(0).strip("._-")
        if len(word) >= 2 or word.isdigit():
            out.append(word)
    for m in _CJK_RUN.finditer(norm):
        run = m.group(0)
        if len(run) == 1:
            if run not in STOPWORDS:
                out.append(run)
            continue
        out.extend(ch for ch in run if ch not in STOPWORDS)
        out.extend(run[i : i + 2] for i in range(len(run) - 1))
    return out


def query_tokens(text: str) -> list[str]:
    """查询侧分词：额外丢掉虚词二元组，减少“讲座的”这类噪声。"""
    return [t for t in tokenize(text) if t not in STOPWORDS]


def split_terms(text: str) -> list[str]:
    """按空白/标点切出“人读的词”，用于高亮与查询解释。"""
    parts = re.split(r"[\s,，、;；:：/|·。！？!?()（）\[\]【】\"'“”‘’]+", normalize(text))
    return [p for p in parts if len(p) >= 2]
