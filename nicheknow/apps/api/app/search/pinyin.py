"""拼音检索：让 `jiangzuo` / `jz` / `jiangzhuo` 都能找到「讲座」。

为什么自己写一张词表，而不是引 `pypinyin`：
本机处于离线环境，装不了包；而站内真正需要拼音的只有**固定词表**
（12 个分类名、7 个校区、地标、热词、来源名、常见标签）。生产环境用
`pypinyin` + 索引期派生字段（PRD §4.3 的 `title_pinyin` / `title_initials`），
这里的 `expand()` 签名与返回形状保持不变，替换时不影响 `engine.py`。

词表格式：`("讲座", "jiang zuo")`，音节之间用空格分隔——
这样既保留了“词”的可读性，又能自动派生出每个字的拼音（`CHAR`），
从而同时支持全拼（`jiangzuo`）、首字母（`jz`）与前缀（`jiang`）。
"""

from __future__ import annotations

import difflib
import re

# 词 → 逐字拼音（空格分隔音节）
WORDS: list[tuple[str, str]] = [
    # 分类
    ("文体活动", "wen ti huo dong"),
    ("社团招新", "she tuan zhao xin"),
    ("讲座论坛", "jiang zuo lun tan"),
    ("技能学习", "ji neng xue xi"),
    ("就业实习", "jiu ye shi xi"),
    ("校园通知", "xiao yuan tong zhi"),
    ("科研学术", "ke yan xue shu"),
    ("院系动态", "yuan xi dong tai"),
    ("生活服务", "sheng huo fu wu"),
    ("教务学业", "jiao wu xue ye"),
    ("奖助学金", "jiang zhu xue jin"),
    ("办事服务", "ban shi fu wu"),
    # 校区与地标
    ("四牌楼", "si pai lou"),
    ("九龙湖", "jiu long hu"),
    ("丁家桥", "ding jia qiao"),
    ("无锡", "wu xi"),
    ("苏州", "su zhou"),
    ("线上", "xian shang"),
    ("其他", "qi ta"),
    ("大礼堂", "da li tang"),
    ("六朝松", "liu chao song"),
    ("梅庵", "mei an"),
    ("李文正图书馆", "li wen zheng tu shu guan"),
    # 机构与来源
    ("教务处", "jiao wu chu"),
    ("研究生院", "yan jiu sheng yuan"),
    ("团委", "tuan wei"),
    ("学生会", "xue sheng hui"),
    ("就业中心", "jiu ye zhong xin"),
    ("网络中心", "wang luo zhong xin"),
    ("计算机学院", "ji suan ji xue yuan"),
    ("电子学院", "dian zi xue yuan"),
    ("建筑学院", "jian zhu xue yuan"),
    ("人文学院", "ren wen xue yuan"),
    ("医学院", "yi xue yuan"),
    ("校医院", "xiao yi yuan"),
    # 热词与同义词
    ("讲座", "jiang zuo"),
    ("报告", "bao gao"),
    ("论坛", "lun tan"),
    ("沙龙", "sha long"),
    ("奖学金", "jiang xue jin"),
    ("国奖", "guo jiang"),
    ("助学金", "zhu xue jin"),
    ("资助", "zi zhu"),
    ("选课", "xuan ke"),
    ("退课", "tui ke"),
    ("抢课", "qiang ke"),
    ("抢票", "qiang piao"),
    ("报名", "bao ming"),
    ("校车", "xiao che"),
    ("社团", "she tuan"),
    ("简历", "jian li"),
    ("求职", "qiu zhi"),
    ("面试", "mian shi"),
    ("实习", "shi xi"),
    ("考研", "kao yan"),
    ("保研", "bao yan"),
    ("出国", "chu guo"),
    ("夏令营", "xia ling ying"),
    ("招聘", "zhao pin"),
    ("宣讲", "xuan jiang"),
    ("双选", "shuang xuan"),
    ("志愿", "zhi yuan"),
    ("志愿者", "zhi yuan zhe"),
    ("支教", "zhi jiao"),
    ("体测", "ti ce"),
    ("军训", "jun xun"),
    ("迎新", "ying xin"),
    ("考勤", "kao qin"),
    ("请假", "qing jia"),
    ("补考", "bu kao"),
    ("缓考", "huan kao"),
    ("转专业", "zhuan zhuan ye"),
    ("报销", "bao xiao"),
    ("宿舍", "su she"),
    ("食堂", "shi tang"),
    ("图书馆", "tu shu guan"),
    ("教务", "jiao wu"),
    # 常见标签
    ("人工智能", "ren gong zhi neng"),
    ("大模型", "da mo xing"),
    ("创新创业", "chuang xin chuang ye"),
    ("演出", "yan chu"),
    ("展览", "zhan lan"),
    ("竞赛", "jing sai"),
    ("马拉松", "ma la song"),
    ("献血", "xian xue"),
    ("消防", "xiao fang"),
    ("反诈", "fan zha"),
    ("实验室安全", "shi yan shi an quan"),
    ("心理健康", "xin li jian kang"),
]

_ASCII = re.compile(r"^[a-z0-9]+$")


def _char_table() -> dict[str, str]:
    table: dict[str, str] = {}
    for word, spelling in WORDS:
        syllables = spelling.split()
        if len(syllables) != len(word):  # 词表写错时立刻炸掉，别静默返回半截拼音
            raise ValueError(f"拼音词表长度不匹配：{word} / {spelling}")
        for ch, syllable in zip(word, syllables):
            table.setdefault(ch, syllable)
    return table


CHAR: dict[str, str] = _char_table()


def syllables(term: str) -> list[str] | None:
    """整词逐字拼音；有任何一个字不在词表里就返回 None。"""
    out: list[str] = []
    for ch in term:
        syllable = CHAR.get(ch)
        if syllable is None:
            return None
        out.append(syllable)
    return out


def full(term: str) -> str | None:
    parts = syllables(term)
    return "".join(parts) if parts else None


def initials(term: str) -> str | None:
    parts = syllables(term)
    return "".join(part[0] for part in parts) if parts else None


def is_pinyin_query(query: str) -> bool:
    return bool(_ASCII.match(query))


_PAIRS: list[tuple[str, str, str]] = [
    (word, full(word) or "", initials(word) or "") for word in dict.fromkeys(w for w, _ in WORDS)
]


def expand(query: str, limit: int = 8) -> list[str]:
    """拼音串 → 候选中文词，按“全拼精确 > 首字母精确 > 前缀”排序。"""
    low = query.strip().lower()
    if not _ASCII.match(low):
        return []
    scored: list[tuple[int, int, str]] = []
    for word, spelled, abbr in _PAIRS:
        if not spelled:
            continue
        if spelled == low or abbr == low:
            rank = 0
        elif spelled.startswith(low) or abbr.startswith(low):
            rank = 1
        elif low in spelled:
            rank = 2
        else:
            continue
        scored.append((rank, len(word), word))
    scored.sort()
    return [word for _, _, word in scored[:limit]]


def fuzzy(query: str, limit: int = 3) -> list[str]:
    """拼错一点也能猜：`jiangzhuo` → 讲座。"""
    low = query.strip().lower()
    if not _ASCII.match(low):
        return []
    spellings = [spelled for _, spelled, _ in _PAIRS if spelled]
    return difflib.get_close_matches(low, spellings, n=limit, cutoff=0.72)


def fuzzy_words(query: str, limit: int = 3) -> list[str]:
    """模糊匹配后把拼音还原成中文词。"""
    by_spelling = {spelled: word for word, spelled, _ in _PAIRS if spelled}
    return [by_spelling[item] for item in fuzzy(query, limit=limit) if item in by_spelling]
