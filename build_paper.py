# -*- coding: utf-8 -*-
"""依据《AI伦理课程考核试题与评分标准》格式要求，生成 1200 字考查论文。"""
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import copy

CN_FONT = "宋体"
EN_FONT = "Times New Roman"

doc = Document()

# ---------- 页面 ----------
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(2.5)
sec.bottom_margin = Cm(2.5)
sec.left_margin = Cm(2.5)
sec.right_margin = Cm(2.5)

# ---------- 正文默认样式 ----------
normal = doc.styles["Normal"]
normal.font.name = EN_FONT
normal.font.size = Pt(12)
normal.font.color.rgb = RGBColor(0, 0, 0)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), CN_FONT)
pf = normal.paragraph_format
pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
pf.space_before = Pt(0)
pf.space_after = Pt(0)


def style_run(run, size=12, bold=False, cn=CN_FONT, en=EN_FONT):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = en
    run._element.rPr.rFonts.set(qn("w:eastAsia"), cn)
    run.font.color.rgb = RGBColor(0, 0, 0)


def para(text="", size=12, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
         first_indent=0.0, space_before=0, space_after=0,
         line_spacing=1.5, cn=CN_FONT, en=EN_FONT, left_indent=0.0):
    p = doc.add_paragraph()
    p.alignment = align
    fmt = p.paragraph_format
    fmt.line_spacing = line_spacing
    fmt.space_before = Pt(space_before)
    fmt.space_after = Pt(space_after)
    fmt.first_line_indent = Cm(first_indent)
    fmt.left_indent = Cm(left_indent)
    if text:
        r = p.add_run(text)
        style_run(r, size, bold, cn, en)
    return p


# ---------- 标题（中英文对照，<=20字） ----------
para("机器会思考之后：人工智能“四问”的伦理回应", size=18, bold=True,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=6)
para("After Machines Begin to Think: An Ethical Response to the Four Questions of AI",
     size=12, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)

# ---------- 作者信息 ----------
para("程若铭", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
para("（东南大学南高书院，江苏 南京 210000）", size=12,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
para("通讯作者：*程若铭　E-mail：1782115404@qq.com　电话：15536011626",
     size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14)

# ---------- 中文摘要 ----------
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.line_spacing = 1.5
p.paragraph_format.first_line_indent = Cm(0)
r = p.add_run("摘要：")
style_run(r, 12, True)
r = p.add_run(
    "【目的】回应“机器思考、算法决策、技术挑战伦理、鸿沟拉大”四问，为青年科技人才提供可落地的伦理立场。"
    "【方法】以课程所学的责任伦理、程序正义与分配正义为线索，结合国内外公开治理文件与可核查案例作规范分析。"
    "【结果】四问分别指向人机关系、安全底线、制度节奏与普惠分配，四者构成闭环，共同底座是“可解释、可追溯、可纠正、可拒绝”。"
    "【结论】伦理不是创新的刹车而是安全带，青年科技人才应把伦理要求前置到设计与使用环节。"
)
style_run(r, 12, False)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.line_spacing = 1.5
r = p.add_run("关键词：")
style_run(r, 12, True)
r = p.add_run("人工智能伦理；人机关系；算法治理；数字普惠；青年科技人才")
style_run(r, 12, False)
p.paragraph_format.space_after = Pt(14)

# ---------- 英文摘要 ----------
para("After Machines Begin to Think: An Ethical Response to the Four Questions of AI",
     size=12, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
para("Cheng Ruoming", size=12, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
para("(Nangao College, Southeast University, Nanjing 210000, China)", size=12,
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.line_spacing = 1.5
r = p.add_run("Abstract: ")
style_run(r, 12, True)
r = p.add_run(
    "[Purpose] Responding to four questions on machine thinking, algorithmic decisions, ethical "
    "challenges and the widening divide, this paper offers an ethical stance young scientists and "
    "engineers can act on. [Method] Drawing on responsibility ethics, procedural justice and "
    "distributive justice, it analyses public governance documents and verifiable cases. [Results] "
    "The four questions map onto human-machine relations, safety baselines, the pace of governance "
    "and inclusive distribution, forming a closed loop that rests on explainability, traceability, "
    "correctability and the right to refuse. [Conclusion] Ethics is a seatbelt, not a brake: build "
    "it into design and use from the start."
)
style_run(r, 12, False)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.line_spacing = 1.5
p.paragraph_format.space_after = Pt(14)
r = p.add_run("Keywords: ")
style_run(r, 12, True)
r = p.add_run("AI ethics; human-machine relations; algorithmic governance; digital inclusion; young technological talent")
style_run(r, 12, False)

# ---------- 正文 ----------
body = []


def h1(text):
    para(text, size=12, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT,
         space_before=10, space_after=4)


def h2(text):
    para(text, size=12, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT,
         space_before=6, space_after=3)


def bodyp(text):
    """正文段落：支持 [1]、[2-3] 形式的引注，自动排成上标。"""
    body.append(text)
    import re
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    fmt = p.paragraph_format
    fmt.line_spacing = 1.5
    fmt.first_line_indent = Cm(0.74)
    pos = 0
    for m in re.finditer(r"\[[\d,\-]+\]", text):
        if m.start() > pos:
            r = p.add_run(text[pos:m.start()])
            style_run(r, 12, False)
        r = p.add_run(m.group(0))
        style_run(r, 12, False)
        r.font.superscript = True
        pos = m.end()
    if pos < len(text):
        r = p.add_run(text[pos:])
        style_run(r, 12, False)
    return p


h1("1　引言")
bodyp("2025年秋天，一位同学用人工智能工具写完课程论文，交上去后被老师问“你自己怎么想”，他答不上来。"
      "这里没有坏人，却有一个真问题：当机器越来越像“会思考的人”，我们与它的关系、对它的信任，"
      "以及它带来的好处与代价，究竟由谁来安排？2026年世界人工智能大会提出“四问”：机器思考时人如何相处、"
      "算法决策时安全如何保障、技术挑战伦理时治理如何跟上、鸿沟拉大时普惠如何实现——问的其实是同一件事："
      "技术能走多快，人跟不跟得上。本文按这四问逐条作答，再从青年科技人才的角度说说自己能做什么。")

h1("2　理论框架")
h2("2.1　先把“机器思考”说清楚")
bodyp("机器有没有意识，短期不会有答案，也不必等。更实用的判断是：只要它的输出被人当作依据，"
      "社会后果就是真实的。四问因此不是技术难题，而是“人如何自处”的问题。")
h2("2.2　四条可用的伦理线索")
bodyp("责任伦理讲“谁受益、谁担责”，关键在可追溯[1-2]；程序正义要求算法决定可被解释、可被申诉；"
      "分配正义关注算力、数据、能力如何分配；关系伦理则提醒：人机关系不必神化，也不必恐惧，"
      "分寸感比立场更重要[3-4]。")

h1("3　研究方法")
bodyp("本文采用规范分析与案例分析：文本取自国内外公开治理文件，案例取自公开报道、可核查的事件。"
      "局限是不做实证测量，结论是“应当如何”的判断。")

h1("4　研究结果：四问的伦理回应")
h2("4.1　第一问：当机器开始思考，人类如何与之相处")
bodyp("相处之道是“机器给选项，人做决定”。三条分寸：不隐瞒，用了就要说明；不越位，涉及生命、"
      "自由、财产的决定必须留给人；不退化，保留自己动手判断的能力。陪伴类产品能缓解独居老人的孤独，"
      "但若把情感支持整体外包，人失去的恰恰是练习与人相处的能力。")
h2("4.2　第二问：当算法参与决策，安全如何保障")
bodyp("2021年，荷兰税务部门用算法筛查儿童福利欺诈，大量家庭被错误追讨，最终内阁集体辞职；2024年，"
      "香港一家公司职员在视频会议中被“换脸”的上级骗走约两亿港元。两案说明，算法的风险往往不在算错，"
      "而在错了没人发现、没人负责；“公平”本身怎么算，也仍有争议[5]。安全底线可概括为四句话："
      "可解释、可追溯、可纠正、可拒绝[6]——被算法影响的人，有权知道理由、找到责任人、要求改正，"
      "并保留拒绝自动决定的选择。")
h2("4.3　第三问：当技术挑战伦理，治理如何跟上")
bodyp("治理不可能一次到位，只能持续校准[7]。做法有三：按风险高低分级，而不是一刀切；"
      "用标识与溯源让“人工智能生成”可以被辨认，我国《生成式人工智能服务管理暂行办法》[8]"
      "与《人工智能生成合成内容标识办法》[9]已作出回应，后者于2025年9月1日施行；让规则随技术迭代，"
      "欧盟《人工智能法案》[10]的风险分级加动态调整，是一个可参照的样本。"
      "治理的目标不是管死，而是让创新在可预期的轨道上跑。")
h2("4.4　第四问：当鸿沟不断拉大，普惠如何实现")
bodyp("鸿沟有三层：能不能用上、会不会用、用不用得起。只发设备不培训，只是把鸿沟从线下搬到线上；"
      "只开放模型不做本地化，小语种地区依然被排除在外。普惠的路径是“授人以渔”[11]："
      "开源共享降门槛，能力建设育人才，语料与场景的本地化让技术真正落地。")

# ---------- 表 1（三线表） ----------
cap1 = para("表1　人工智能“四问”的伦理内涵与治理抓手", size=10.5, bold=True,
            align=WD_ALIGN_PARAGRAPH.CENTER, space_before=3, space_after=0,
            line_spacing=1.0)
cap1.paragraph_format.keep_with_next = True
cap2 = para("Table 1　Ethical implications and governance levers of the four questions",
            size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2,
            line_spacing=1.0)
cap2.paragraph_format.keep_with_next = True

rows = [
    ("四问", "核心伦理议题", "主要风险", "治理抓手"),
    ("机器开始思考", "人机关系的分寸", "过度依赖、责任模糊", "披露标识、人工复核"),
    ("算法参与决策", "程序正义与可问责", "偏见误判、无法申诉", "可解释、可追溯、可纠正"),
    ("技术挑战伦理", "制度节奏与规则供给", "规则滞后、监管套利", "分级分类、持续校准"),
    ("鸿沟不断拉大", "分配正义", "接入、素养、成本差距", "开源共享、能力建设、本地化"),
]

table = doc.add_table(rows=len(rows), cols=4)
table.alignment = WD_TABLE_ALIGNMENT.CENTER
table.autofit = False
widths = [Cm(3.3), Cm(4.3), Cm(4.2), Cm(4.2)]
for row in table.rows:
    for i, cell in enumerate(row.cells):
        cell.width = widths[i]

# 清除默认边框（严格按 tblPr 架构顺序插入，避免被忽略）
TBLPR_AFTER_BORDERS = {"shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription"}


def insert_ordered(parent, element, after_tags):
    for child in list(parent):
        tag = child.tag.split("}")[1]
        if tag in after_tags:
            child.addprevious(element)
            return
    parent.append(element)


tblPr = table._tbl.tblPr
borders = OxmlElement("w:tblBorders")
for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
    el = OxmlElement(f"w:{edge}")
    el.set(qn("w:val"), "none")
    el.set(qn("w:sz"), "0")
    borders.append(el)
insert_ordered(tblPr, borders, TBLPR_AFTER_BORDERS)

# 三线：顶线、表头下线、底线（一次性写入，避免互相覆盖）
TCPR_AFTER_BORDERS = {"shd", "noWrap", "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark"}


def set_borders(cell, spec):
    """spec: {"top": 12, "bottom": 6}  sz 单位为 1/8 磅"""
    tcPr = cell._tc.get_or_add_tcPr()
    old = tcPr.find(qn("w:tcBorders"))
    if old is not None:
        tcPr.remove(old)
    tcb = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):   # 固定顺序，保证 XML 合法
        el = OxmlElement(f"w:{edge}")
        if edge in spec:
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), str(spec[edge]))
            el.set(qn("w:color"), "000000")
        else:
            el.set(qn("w:val"), "nil")
        tcb.append(el)
    insert_ordered(tcPr, tcb, TCPR_AFTER_BORDERS)


for cell in table.rows[0].cells:
    set_borders(cell, {"top": 12, "bottom": 6})
for cell in table.rows[-1].cells:
    set_borders(cell, {"bottom": 12})

for r_i, row in enumerate(rows):
    for c_i, text in enumerate(row):
        cell = table.cell(r_i, c_i)
        cell.width = widths[c_i]
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_i == 0 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        # 行内段落除末行外与下一行同页，保证整表不被跨页拆开
        if r_i < len(rows) - 1:
            p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        style_run(run, 10.5, bold=(r_i == 0))

# 禁止单行跨页断裂
for row in table.rows:
    trPr = row._tr.get_or_add_trPr()
    cant = OxmlElement("w:cantSplit")
    trPr.append(cant)

h1("5　讨论：青年科技人才的选择")
bodyp("我们同时是开发者、使用者和传播者，三种身份对应三种责任。有两个反问值得回应。其一，"
      "“讲伦理会拖慢创新”——其实上线前一次小范围“找茬测试”，成本远低于上线后一次大规模召回；"
      "伦理是安全带，不是刹车。其二，“我只是学生，管不了”——底线由无数具体选择累积而成，"
      "不把未经核实的机器输出当成果，就是在守线。")
bodyp("具体可做的事有五件：在代码和文档里写清数据来源与能力边界；交付前做一次小范围红队测试；"
      "不把人工智能生成内容冒充原创；参与开源社区与低资源语言的语料建设；把技术讲给不懂技术的人听。")

h1("6　结论")
bodyp("四问看似分散，实则环环相扣：关系决定信任，信任决定安全边界，安全催生制度，制度决定红利能否普惠。"
      "技术跑得快，伦理与治理要跟得上；前提是每个参与其中的人愿意多问一句“这样对谁有好处，"
      "对谁有风险”。")

# ---------- 参考文献 ----------
para("参考文献", size=12, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT,
     space_before=12, space_after=4)

refs = [
    "中共中央办公厅, 国务院办公厅. 关于加强科技伦理治理的意见[Z]. 2022-03-20.",
    "国家新一代人工智能治理专业委员会. 新一代人工智能伦理规范[Z]. 2021-09-25.",
    "FLORIDI L, COWLS J, BELTRAMETTI M, et al. AI4People—an ethical framework for a good AI "
    "society: opportunities, risks, principles, and recommendations[J]. Minds and Machines, "
    "2018, 28(4): 689-707.",
    "JOBIN A, IENCA M, VAYENA E. The global landscape of AI ethics guidelines[J]. Nature Machine "
    "Intelligence, 2019, 1(9): 389-399.",
    "BINNS R. Fairness in machine learning: lessons from political philosophy[J]. Proceedings of "
    "Machine Learning Research, 2018, 81: 149-159.",
    "全国网络安全标准化技术委员会. 生成式人工智能服务安全基本要求: TC260-003[S]. 2024.",
    "CATH C. Governing artificial intelligence: ethical, legal and technical opportunities and "
    "challenges[J]. Philosophical Transactions of the Royal Society A, 2018, 376(2133): 20180080.",
    "国家互联网信息办公室, 等. 生成式人工智能服务管理暂行办法[Z]. 2023-07-13.",
    "国家互联网信息办公室, 等. 人工智能生成合成内容标识办法[Z]. 2025-03-14.",
    "欧洲议会, 欧盟理事会. 关于制定人工智能统一规则的条例(人工智能法案): (EU) 2024/1689[Z]. 2024-07-12.",
    "UNESCO. Recommendation on the ethics of artificial intelligence[R]. Paris: UNESCO, 2021.",
]
for i, ref in enumerate(refs, 1):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    fmt = p.paragraph_format
    fmt.line_spacing = 1.5
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.left_indent = Cm(0.85)
    fmt.first_line_indent = Cm(-0.85)
    r = p.add_run(f"[{i}] {ref}")
    style_run(r, 10.5)

# ---------- 页码 ----------
footer_p = sec.footer.paragraphs[0]
footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = footer_p.add_run()
fld_begin = OxmlElement("w:fldChar")
fld_begin.set(qn("w:fldCharType"), "begin")
instr = OxmlElement("w:instrText")
instr.set(qn("xml:space"), "preserve")
instr.text = " PAGE "
fld_end = OxmlElement("w:fldChar")
fld_end.set(qn("w:fldCharType"), "end")
run._r.append(fld_begin)
run._r.append(instr)
run._r.append(fld_end)
style_run(run, 10.5)

out = "AI伦理课程考查论文-程若铭-机器会思考之后.docx"
doc.save(out)

import re
cn_chars = sum(len(re.findall(r"[\u4e00-\u9fff]", t)) for t in body)
total_chars = sum(len(t) for t in body)
print("正文汉字数:", cn_chars, " 正文总字符(含标点):", total_chars)
print("saved:", out)
