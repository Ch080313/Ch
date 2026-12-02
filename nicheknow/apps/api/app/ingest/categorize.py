"""关键词规则分类：文本 → 12 类之一 + 活动/通知。

规则优先、可解释：每条规则给出类目、关键词与权重，命中数相同时按规则顺序取前者。
关键词表刻意包含东大语境词（"百团大战""大礼堂""一卡通""选课""国奖"等），
后续接入 LLM 兜底时，这里是"高置信度直通"的第一层。
"""

from __future__ import annotations

import re

# (category, kind, keywords)
RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "lectures",
        "event",
        ("讲座", "学术报告", "论坛", "沙龙", "院士", "主旨演讲", "研讨会", "报告会", "学术会议"),
    ),
    (
        "arts",
        "event",
        ("演出", "音乐会", "话剧", "晚会", "比赛", "展览", "文艺", "合唱", "六朝松", "大礼堂", "电影"),
    ),
    (
        "recruitment",
        "event",
        ("招新", "百团大战", "社团", "纳新", "志愿者", "学生组织", "招募"),
    ),
    (
        "skills",
        "event",
        ("工作坊", "培训", "讲座实操", "训练营", "朋辈", "简历门诊", "技能", "辅导"),
    ),
    (
        "careers",
        "event",
        ("宣讲会", "双选会", "招聘", "实习", "校招", "内推", "就业", "面试"),
    ),
    (
        "scholarships",
        "notice",
        ("奖学金", "助学金", "国奖", "助学贷款", "资助", "评奖评优", "励志奖学金"),
    ),
    (
        "academics",
        "notice",
        ("选课", "考试", "成绩", "学籍", "学分", "培养方案", "毕业", "推免", "四六级", "补考", "教学检查"),
    ),
    (
        "research",
        "notice",
        ("基金", "申报", "科研", "项目", "成果", "答辩", "论文", "重点实验室", "自然科学基金"),
    ),
    (
        "departments",
        "notice",
        ("学院", "院系", "系所", "教研室", "教学安排", "师资", "公示"),
    ),
    (
        "life",
        "notice",
        ("食堂", "宿舍", "校车", "一卡通", "水电", "供暖", "快递", "医疗", "医保", "图书馆", "开放时间"),
    ),
    (
        "services",
        "notice",
        ("补办", "挂失", "证明", "预约", "办事", "流程", "指南", "窗口", "盖章", "申请材料"),
    ),
    (
        "campus",
        "notice",
        ("放假", "调课", "校历", "开学", "报到", "安全", "消防", "停电", "停水", "校门", "通知"),
    ),
)

CATEGORY_NAMES = {
    "arts": "文体活动",
    "recruitment": "社团招新",
    "lectures": "讲座论坛",
    "skills": "学习培训",
    "careers": "就业实习",
    "campus": "校园通知",
    "research": "科研学术",
    "departments": "院系动态",
    "life": "生活服务",
    "academics": "学业教务",
    "scholarships": "奖助学金",
    "services": "办事指南",
}

TAG_VOCAB = (
    "讲座", "音乐会", "话剧", "社团", "招新", "宣讲会", "校招", "奖学金",
    "选课", "考试", "基金", "科研", "校车", "一卡通", "图书馆", "放假",
    "调课", "报名", "志愿", "六朝松", "大礼堂", "九龙湖", "四牌楼",
)


def classify(text: str) -> tuple[str, str, list[str], int]:
    """返回 (category, kind, 命中关键词, 命中数量)。"""
    lowered = text.lower()
    best: tuple[str, str, list[str], int] = ("campus", "notice", [], 0)

    for category, kind, keywords in RULES:
        hits = [kw for kw in keywords if kw.lower() in lowered]
        if len(hits) > best[3]:
            best = (category, kind, hits, len(hits))

    return best


def kind_hint(text: str) -> str:
    """活动类文本通常带时间地点；纯通知没有具体时间。"""
    if re.search(r"(讲座|演出|宣讲|比赛|沙龙|工作坊|音乐会)", text):
        return "event"
    return "notice"
