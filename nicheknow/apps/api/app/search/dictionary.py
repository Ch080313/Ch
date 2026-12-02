"""东大词典：校区/机构别名、同义词、意图槽位。

这是「搜索要好」的第一层差异化——通用分词器不知道“牌区”指四牌楼、不知道“jwc”是教务处，
也不知道学生说“大创”时其实在找创新创业通知。词典是纯数据，改这里不需要动引擎。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 校区别名 → campus_slug（含线上/其他，便于“线上讲座”这类查询）
CAMPUS_ALIASES: dict[str, str] = {
    "四牌楼": "sipailou",
    "牌区": "sipailou",
    "四牌楼校区": "sipailou",
    "九龙湖": "jiulonghu",
    "湖区": "jiulonghu",
    "九龙湖校区": "jiulonghu",
    "江宁": "jiulonghu",
    "丁家桥": "dingjiaqiao",
    "丁区": "dingjiaqiao",
    "桥区": "dingjiaqiao",
    "丁家桥校区": "dingjiaqiao",
    "无锡": "wuxi",
    "无锡校区": "wuxi",
    "苏州": "suzhou",
    "苏州校区": "suzhou",
    "线上": "online",
    "腾讯会议": "online",
    "雨课堂": "online",
}

# 机构别名 → 规范名（用于召回“教务处”这类按主办方找的信息）
ORG_ALIASES: dict[str, str] = {
    "jwc": "教务处",
    "教务处": "教务处",
    "教务": "教务处",
    "学生处": "学生处",
    "xsc": "学生处",
    "研究生院": "研究生院",
    "gs": "研究生院",
    "团委": "共青团东南大学委员会",
    "校团委": "共青团东南大学委员会",
    "科研院": "科研院",
    "kyy": "科研院",
    "社科处": "社会科学处",
    "就业中心": "就业指导中心",
    "就业办": "就业指导中心",
    "图书馆": "图书馆",
    "后勤": "后勤管理处",
    "宿管": "后勤管理处",
    "信息化中心": "信息化建设与管理中心",
    "网络中心": "信息化建设与管理中心",
    "资助中心": "学生资助管理中心",
    "艺术中心": "艺术指导中心",
    "社联": "学生社团联合会",
    "社团联合会": "学生社团联合会",
}

# 同义词：canonical → 其它说法（双向展开。左边是词典里的“规范词”）
SYNONYMS: dict[str, list[str]] = {
    "讲座": ["报告", "学术报告", "论坛", "沙龙", "讲堂", "分享会"],
    "宣讲会": ["招聘宣讲", "校招宣讲", "空中宣讲"],
    "招聘": ["校招", "秋招", "春招", "就业"],
    "社团": ["社联", "学生组织", "百团大战"],
    "招新": ["纳新", "招募", "百团大战"],
    "奖学金": ["评奖", "评优", "国奖", "励志奖学金"],
    "助学金": ["资助", "困难补助", "绿色通道"],
    "选课": ["退改选", "补选", "选课系统", "学分"],
    "考试": ["期末考试", "期中考试", "缓考", "补考"],
    "四六级": ["cet", "cet4", "cet6", "英语四六级"],
    "大创": ["创新创业", "srtp", "本科生科研"],
    "保研": ["推免", "免试研究生"],
    "考研": ["研究生招生", "初试", "复试"],
    "放假": ["假期", "调休", "节假日"],
    "校车": ["班车", "通勤", "时刻表"],
    "一卡通": ["校园卡", "饭卡", "补卡", "挂失"],
    "图书馆": ["李文正图书馆", "自习", "阅览室"],
    "宣讲": ["宣讲会", "说明会"],
    "音乐会": ["演出", "专场", "艺术"],
    "话剧": ["演出", "戏剧"],
    "志愿": ["志愿服务", "志愿者", "义工"],
    "报销": ["财务", "经费"],
    "宿舍": ["寝室", "公寓", "住宿"],
}

# 地标/楼宇 → 校区（学生常直接说楼名）
LANDMARKS: dict[str, str] = {
    "大礼堂": "sipailou",
    "六朝松": "sipailou",
    "梅庵": "sipailou",
    "李文正图书馆": "jiulonghu",
    "纪忠楼": "jiulonghu",
    "教一": "jiulonghu",
    "教二": "jiulonghu",
    "桃园": "jiulonghu",
    "梅园": "jiulonghu",
    "竹园": "jiulonghu",
    "兰园": "jiulonghu",
    "橘园": "jiulonghu",
}

# 分类意图词：命中即认为用户在找这一类（参数显式给 category 时以参数为准）
CATEGORY_HINTS: dict[str, list[str]] = {
    "lectures": ["讲座", "报告", "论坛", "沙龙", "讲堂", "学术报告"],
    "arts": ["演出", "音乐会", "话剧", "晚会", "展览", "电影", "文艺"],
    "recruitment": ["招新", "纳新", "社团", "百团"],
    "skills": ["工作坊", "培训", "简历", "面试", "技能", "沙龙课"],
    "careers": ["宣讲会", "招聘", "校招", "秋招", "春招", "实习", "就业"],
    "campus": ["放假", "调课", "校历", "校园", "通知", "施工", "停水", "停电"],
    "research": ["科研", "基金", "课题", "申报", "论文", "学术"],
    "departments": ["教学检查", "院系", "学院", "培养方案", "学科"],
    "life": ["校车", "食堂", "宿舍", "图书馆", "后勤", "医疗", "体育"],
    "academics": ["选课", "考试", "成绩", "学分", "四六级", "保研", "培养"],
    "scholarships": ["奖学金", "助学金", "评奖", "评优", "资助", "公示"],
    "services": ["一卡通", "补办", "挂失", "办事", "证明", "报销", "网络"],
}

SIGNUP_HINTS = ("报名", "扫码", "需报名", "预约", "抢票", "登记", "报名表")

HOT_QUERIES = ["讲座", "宣讲会", "选课", "奖学金", "校车", "社团招新", "图书馆", "元旦放假"]


@dataclass(slots=True)
class QuerySlots:
    """从自然语言里抽出的结构化条件；显式请求参数优先级更高。"""

    campus: str | None = None
    category: str | None = None
    need_signup: bool | None = None
    hints: list[str] = field(default_factory=list)


_SYNONYM_INDEX: dict[str, list[str]] = {}
for _canon, _aliases in SYNONYMS.items():
    _SYNONYM_INDEX.setdefault(_canon, [])
    for _alias in _aliases:
        _SYNONYM_INDEX.setdefault(_alias, []).append(_canon)
        _SYNONYM_INDEX[_alias].extend(a for a in _aliases if a != _alias)
for _name, _canon in ORG_ALIASES.items():
    _SYNONYM_INDEX.setdefault(_name, [])
    if _canon != _name:
        _SYNONYM_INDEX[_name].append(_canon)


def expand(term: str) -> list[str]:
    """一个词的同义扩展（不含自身）。"""
    return [t for t in _SYNONYM_INDEX.get(term, []) if t != term]


def campus_of(term: str) -> str | None:
    return CAMPUS_ALIASES.get(term) or LANDMARKS.get(term)


def fill_slots(query: str) -> QuerySlots:
    """极简槽位填充：先长词后短词，避免“校车”被“车”误伤。"""
    slots = QuerySlots()
    for alias in sorted(CAMPUS_ALIASES, key=len, reverse=True):
        if alias in query:
            slots.campus = CAMPUS_ALIASES[alias]
            slots.hints.append(f"校区:{alias}")
            break
    if slots.campus is None:
        for landmark in sorted(LANDMARKS, key=len, reverse=True):
            if landmark in query:
                slots.campus = LANDMARKS[landmark]
                slots.hints.append(f"地点:{landmark}")
                break
    for cat, words in CATEGORY_HINTS.items():
        hit = next((w for w in sorted(words, key=len, reverse=True) if w in query), None)
        if hit:
            slots.category = cat
            slots.hints.append(f"分类:{hit}")
            break
    if any(h in query for h in SIGNUP_HINTS):
        slots.need_signup = True
        slots.hints.append("需报名")
    return slots


def vocabulary() -> list[str]:
    """词典里的全部中文词，用于零结果时的“你是不是想找”。"""
    words: set[str] = set(SYNONYMS) | set(ORG_ALIASES) | set(CAMPUS_ALIASES) | set(LANDMARKS)
    for aliases in SYNONYMS.values():
        words.update(aliases)
    return sorted(w for w in words if len(w) >= 2)
