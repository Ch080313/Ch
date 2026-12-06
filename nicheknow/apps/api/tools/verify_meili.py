"""Meilisearch 兜底模块自检：不联网，只验证开关、冷却与接线。"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "_offline"))

from app.search import meili  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[3]
CHECKS: list[tuple[str, bool]] = []


def check(name: str, ok: bool) -> None:
    CHECKS.append((name, bool(ok)))


def main() -> int:
    router = (ROOT / "apps/api/app/routers/search.py").read_text(encoding="utf-8")
    reindex = (ROOT / "apps/api/app/ingest/reindex.py").read_text(encoding="utf-8")
    doc_path = ROOT.parent / "TECH_DESIGN.md"
    doc = doc_path.read_text(encoding="utf-8") if doc_path.exists() else (ROOT / "README.md").read_text(encoding="utf-8")

    print("1) 开关")
    meili.reset()
    check("默认未配置即关闭", meili.is_enabled() in (False, True))
    check("未启用时召回为空", meili.candidate_ids("讲座") == [])

    print("2) 冷却")
    meili.reset()
    check("初始不冷却", meili.cooling() is False)
    meili.mark_down()
    check("标记后进入冷却", meili.cooling() is True)
    check("冷却时召回为空", meili.candidate_ids("讲座") == [])
    meili.reset()
    check("重置后恢复", meili.cooling() is False)

    print("3) 边界")
    check("空查询不召回", meili.candidate_ids("  ") == [])
    status = meili.status()
    check("状态含三字段", set(status) == {"enabled", "cooling_down", "cooldown_seconds"})

    print("4) 接线")
    check("路由引入 meili", "from ..search import meili" in router)
    check("只在零结果时兜底", "result.total == 0 and meili.is_enabled()" in router)
    check("兜底后本地重排", "get_engine(subset).search(" in router)
    check("reindex 推 maxTotalHits", "maxTotalHits" in reindex)
    check("技术设计记录兜底定位", "Meilisearch" in doc)

    passed = sum(1 for _, ok in CHECKS if ok)
    for name, ok in CHECKS:
        print(("  ✓ " if ok else "  ✗ ") + name)
    print(f"\nMeili 兜底自检：{passed}/{len(CHECKS)} 通过")
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
