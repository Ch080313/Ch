"""RSS/Atom 生成器自检（离线，只依赖标准库）。

为什么要单独测：feed 是「机器读的 HTML」，一个未转义的 `&` 或控制字符就会让
整份文档解析失败，而失败是静默的（阅读器只显示"无法解析"）。所以这里用
`xml.etree` 真解析一遍，再逐个字段比对。

用法：python tools/verify_rss.py
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import seed_data  # noqa: E402
from app.services import rss  # noqa: E402

ATOM = "{http://www.w3.org/2005/Atom}"
CATEGORY_NAMES = {row["slug"]: row["name"] for row in seed_data.CATEGORIES_RAW}

failures: list[str] = []
checks = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    if not ok:
        failures.append(f"{name}{(' — ' + detail) if detail else ''}")


def parse(doc: str) -> ET.Element:
    return ET.fromstring(doc)


def sample(n: int = 3) -> list[dict[str, object]]:
    return [dict(row) for row in seed_data.ITEMS_RAW[:n]]


def main() -> int:
    items = sample(3)

    # 1) RSS 基本结构 ------------------------------------------------------
    doc = parse(
        rss.rss(items, title="泥车知道 · 讲座", link="https://nicheknow.cn/search?category=lectures", self_url="https://nicheknow.cn/v1/feeds/rss.xml", category_names=CATEGORY_NAMES)
    )
    check("rss 根节点是 rss", doc.tag == "rss")
    channel = doc.find("channel")
    check("rss 有 channel", channel is not None)
    assert channel is not None
    check("channel title", channel.findtext("title") == "泥车知道 · 讲座")
    check("channel link", channel.findtext("link") == "https://nicheknow.cn/search?category=lectures")
    check("channel language", channel.findtext("language") == "zh-cn")
    check("channel generator", channel.findtext("generator") == "nicheknow")
    self_link = channel.find(f"{{{rss.ATOM_NS}}}link")
    check("atom:link rel=self", self_link is not None and self_link.get("rel") == "self")
    check("lastBuildDate 可解析", _rfc_ok(channel.findtext("lastBuildDate") or ""))

    # 2) 条目字段 ----------------------------------------------------------
    entries = channel.findall("item")
    check("条目数", len(entries) == 3, f"实际 {len(entries)}")
    first = entries[0]
    check("item title 与源一致", first.findtext("title") == items[0]["title"])
    check("item link 指向 /item/{id}", first.findtext("link") == f"https://nicheknow.cn/item/{items[0]['id']}")
    guid = first.find("guid")
    check("guid isPermaLink", guid is not None and guid.get("isPermaLink") == "true")
    check("pubDate 可解析", _rfc_ok(first.findtext("pubDate") or ""))
    check("description 含摘要", (first.findtext("description") or "").startswith(str(items[0]["summary"])[:10]))
    check("description 含分类名", "分类：" in (first.findtext("description") or ""))
    check("category 用中文名", first.findtext("category") == CATEGORY_NAMES[str(items[0]["category"])])

    # 3) 转义：标题里的 XML 元字符 -----------------------------------------
    tricky = dict(items[0])
    tricky["title"] = 'A & B <C> "D" ]]> 结束'
    tricky["summary"] = "摘要 <b>加粗</b> & 符号"
    tricky_doc = parse(rss.rss([tricky], title="T & <U>", link="https://nicheknow.cn/", self_url="https://nicheknow.cn/v1/feeds/rss.xml"))
    tricky_channel = tricky_doc.find("channel")
    assert tricky_channel is not None
    check("标题转义后可还原", tricky_channel.findtext("title") == "T & <U>")
    check("item 标题转义后可还原", tricky_channel.findtext("item/title") == tricky["title"])
    check("摘要中的 ]]&gt; 不破坏 CDATA", "摘要 <b>加粗</b> & 符号" in (tricky_channel.findtext("item/description") or ""))

    # 4) 控制字符被清掉 ----------------------------------------------------
    ctrl = dict(items[0])
    ctrl["title"] = "标题\x00带\x07控制"
    ctrl_doc = parse(rss.rss([ctrl], title="t", link="https://nicheknow.cn/", self_url="https://nicheknow.cn/v1/feeds/rss.xml"))
    check("控制字符被清理", ctrl_doc.findtext("channel/item/title") == "标题带控制")

    # 5) 空列表也是合法文档 ------------------------------------------------
    empty = parse(rss.rss([], title="空", link="https://nicheknow.cn/", self_url="https://nicheknow.cn/v1/feeds/rss.xml"))
    check("空 feed 合法", empty.tag == "rss" and len(empty.findall("channel/item")) == 0)

    # 6) Atom --------------------------------------------------------------
    atom_doc = parse(
        rss.atom(items, title="泥车知道 · 全部", link="https://nicheknow.cn/", self_url="https://nicheknow.cn/v1/feeds/atom.xml", category_names=CATEGORY_NAMES)
    )
    check("atom 根节点", atom_doc.tag == f"{ATOM}feed")
    check("atom title", atom_doc.findtext(f"{ATOM}title") == "泥车知道 · 全部")
    check("atom id", (atom_doc.findtext(f"{ATOM}id") or "").startswith("tag:nicheknow.cn"))
    atom_entries = atom_doc.findall(f"{ATOM}entry")
    check("atom 条目数", len(atom_entries) == 3, f"实际 {len(atom_entries)}")
    atom_first = atom_entries[0]
    check("atom entry id", (atom_first.findtext(f"{ATOM}id") or "").endswith(f"item/{items[0]['id']}"))
    alternate = atom_first.find(f"{ATOM}link")
    check("atom alternate 链接", alternate is not None and alternate.get("rel") == "alternate")
    check("atom summary type=html", atom_first.find(f"{ATOM}summary") is not None and atom_first.find(f"{ATOM}summary").get("type") == "html")  # type: ignore[union-attr]
    check("atom category term", atom_first.find(f"{ATOM}category") is not None and atom_first.find(f"{ATOM}category").get("term") == str(items[0]["category"]))  # type: ignore[union-attr]
    check("atom updated 可解析", _iso_ok(atom_first.findtext(f"{ATOM}updated") or ""))

    # 7) 时间格式函数 ------------------------------------------------------
    check("rfc822 带 +0800", rss.rfc822("2026-12-09T19:00:00+08:00").endswith("+0800"))
    check("iso8601 带时区", rss.iso8601("2026-12-09T19:00:00+08:00") == "2026-12-09T19:00:00+08:00")
    check("无时间时不炸", _rfc_ok(rss.rfc822(None)))

    # 8) 无 UUID/无未替换占位符 --------------------------------------------
    check("文档无 %s 占位符", "%s" not in rss.rss(items, title="t", link="l", self_url="s"))

    print(f"\n{'=' * 60}")
    if failures:
        print(f"FAILED {len(failures)}/{checks}")
        for item in failures:
            print("  ✗", item)
        return 1
    print(f"PASSED {checks}/{checks}")
    return 0


def _rfc_ok(value: str) -> bool:
    try:
        parsedate_to_datetime(value)
        return True
    except (TypeError, ValueError):
        return False


def _iso_ok(value: str) -> bool:
    from datetime import datetime

    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    raise SystemExit(main())
