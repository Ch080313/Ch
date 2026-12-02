"""采集合规策略。

PRD/AGENT 的硬约束在这里落成代码，而不是靠人工记忆：
1. 只采机构认证号（wechat_org）、学校/院系官网（website）、RSS 与人工录入；
2. 不采个人公众号、个人微信文章、朋友圈、群聊 —— `platform` 不在白名单直接拒绝；
3. 不采社交平台与聚合站（微博/小红书/知乎/贴吧/抖音），避免二次转载失真；
4. 正文只保留摘要所需的长度，完整正文不入库、不入检索索引。
"""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlparse

ALLOWED_PLATFORMS = frozenset({"website", "wechat_org", "rss", "manual"})
ALLOWED_TIERS = frozenset({"A", "B", "C"})

BLOCKED_HOSTS = (
    "weibo.com",
    "weibo.cn",
    "xiaohongshu.com",
    "zhihu.com",
    "tieba.baidu.com",
    "douyin.com",
    "bilibili.com",
    "mp.weixin.qq.com",  # 个人转发文章常落在这里；机构号必须登记在 sources 且带 org 标记
)

# 摘要长度上限：详情页只展示摘要 + 原文链接，避免整篇转载
MAX_SUMMARY_CHARS = 200
MAX_BODY_CHARS = 2000


def check_source(source: Mapping[str, object]) -> str | None:
    """返回拒绝原因；通过时返回 None。"""
    platform = str(source.get("platform", ""))
    if platform not in ALLOWED_PLATFORMS:
        return f"来源平台不在白名单（{platform or '空'}），仅接受官网/机构认证号/RSS/人工录入"

    if source.get("org_required") in (0, False) and platform == "wechat_org":
        return "机构号缺少组织认证标记，拒绝采集"

    tier = str(source.get("tier", ""))
    if tier and tier not in ALLOWED_TIERS:
        return f"来源分级非法（{tier}）"

    if not str(source.get("url", "")).strip():
        return "来源缺少主页 URL，无法审计"

    return None


def check_url(url: str) -> str | None:
    """拒绝非 http(s) 与已知社交平台链接。"""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        return "仅接受 http(s) 链接"
    host = (parsed.hostname or "").lower()
    if not host:
        return "链接缺少主机名"
    for blocked in BLOCKED_HOSTS:
        if host == blocked or host.endswith("." + blocked):
            return f"不采集社交/聚合平台：{host}"
    return None


def summary_of(text: str) -> str:
    """压成一行摘要（详情页展示用），超长截断并加省略号。"""
    flat = " ".join(text.split())
    if len(flat) <= MAX_SUMMARY_CHARS:
        return flat
    return flat[: MAX_SUMMARY_CHARS - 1] + "…"
