"""搜索黄金集：24 条真实学生问法，人工标注期望命中的条目。

改排序/词典/权重后必须重跑 `tools/verify_search.py`；指标口径与 PRD §4.6 一致：
nDCG@10、MRR@10、零结果率、P95 延迟。新增条目要求：来自真实提问、期望 id 可核对。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Case:
    q: str
    expect: tuple[str, ...] = ()
    category: str | None = None
    campus: str | None = None
    need_signup: bool | None = None
    rule: str | None = None  # "need_signup"：期望标签由数据决定
    note: str = ""


GOLDEN: list[Case] = [
    Case("讲座", ("evt-1001",), note="纯分类词，应只命中讲座类"),
    Case("人工智能", ("evt-1001",), note="标题词"),
    Case("AI 城市计算", ("evt-1001",), note="跨语言 + 标题片段"),
    Case("宣讲会", ("evt-1005",), note="分类词 + 标签"),
    Case("华为 校招", ("evt-1005",), note="机构 + 同义词（校招→招聘）"),
    Case("音乐会", ("evt-1002",), note="标签"),
    Case("六朝松", ("evt-1006",), note="书名号里的专名"),
    Case("社团招新", ("evt-1003",), note="同义词（招新→纳新）"),
    Case("简历", ("evt-1004",), note="标签"),
    Case("国家奖学金", ("ntc-2006",), note="多字专名，验分词"),
    Case("选课", ("ntc-2005",), note="教务"),
    Case("校车", ("ntc-2004",), note="生活"),
    Case("图书馆 开放时间", ("ntc-2008",), note="两个词组合"),
    Case("一卡通 挂失", ("ntc-2007",), note="办事指南"),
    Case("元旦 放假", ("ntc-2001",), note="同义词（放假→假期）"),
    Case("基金 申报", ("ntc-2002",), note="科研"),
    Case("教学检查", ("ntc-2003",), note="院系通知"),
    Case("牌区 演出", ("evt-1006",), campus="sipailou", note="校区别名 牌区"),
    Case("湖区 宣讲", ("evt-1005",), campus="jiulonghu", note="校区别名 湖区"),
    Case("jwc 选课", ("ntc-2005",), note="机构缩写 jwc"),
    Case("教务处", ("ntc-2003", "ntc-2005"), note="按主办方找信息"),
    Case("报名", rule="need_signup", note="意图：需报名"),
    Case("助学金", ("ntc-2006",), note="同义词（助学金→资助/奖学金）"),
    Case("考试周 图书馆", ("ntc-2008",), note="组合查询"),
]

# 期望零结果：用于验证兜底建议，不计入零结果率
ZERO_CASES: list[Case] = [
    Case("量子引力纠缠实验", note="语料里确实没有"),
    Case("zzzznotfound", note="乱码"),
]
