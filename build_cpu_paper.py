# -*- coding: utf-8 -*-
"""按 1.docx 的投稿规范生成《CPU体系结构的发展历程与未来方向》"""
import re
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn

OUT = "CPU体系结构的发展历程与未来方向.docx"

TITLE = "CPU体系结构的发展历程与未来方向"
AUTHOR = "学院：南高书院　学号：GK526209　一卡通号：213264058　姓名：程若铭"

ABSTRACT = (
    "中央处理器（central processing unit, CPU）是通用计算系统的核心部件，其体系结构演进直接决定计算性能与能效的上限。"
    "为厘清CPU技术的演进规律并判断其发展方向，以公开文献为依据，按时间顺序梳理了从4位微处理器、8位与16位处理器到超标量乱序执行、多核集成与片上系统的发展脉络，"
    "归纳出主频停滞、功耗墙、存储墙与工艺成本上升等现实约束。分析表明，单纯依靠晶体管密度提升已难以维持此前的性能增速，集成方式与计算范式正在同时发生转变。"
    "结合近年研究成果，进一步讨论了芯粒异构集成、RISC-V开放指令集、领域专用体系结构、存算一体与机器学习辅助设计等路径的技术特点及局限。"
    "结论认为，未来CPU将沿通用核、专用加速与先进封装相结合的方向演进，能效而非峰值算力将成为首要设计目标。"
)

KEYWORDS = "中央处理器；体系结构；芯粒集成；RISC-V；存算一体"

BODY = [
    ("h1", "0  引言"),
    ("p", "自1971年Intel 4004问世以来，CPU历经位数扩展、流水线深化与多核集成等多次范式转换，长期支撑着计算性能的指数级增长。"
          "当特征尺寸逼近物理极限，登纳德缩放比例定律（Dennard scaling）失效，主频提升趋于停滞，单纯依赖工艺红利的道路难以为继。"
          "文献[1]—文献[2]总结了RISC-V指令集扩展与高性能开源处理器的工程实践，文献[3]—文献[4]则从芯粒架构与互联标准论证了以先进封装换取集成度的可行性。"
          "已有研究多聚焦单一技术路线，对CPU整体演进逻辑的贯通性讨论仍显不足。据此，以体系结构演进为主线，梳理其发展历程、剖析现实瓶颈并展望未来方向。"),

    ("h1", "1  CPU的发展历程"),
    ("h2", "1.1  位数扩展与流水线深化"),
    ("p", "早期CPU以字长与集成度为核心竞争维度：4004为4位，8008与8080扩展到8位，8086确立了16位x86体系，80386将地址空间推进至32位。"
          "性能提升主要来自字长增加、频率提高与流水线加深。20世纪90年代，超标量（superscalar）与乱序执行成为主流，"
          "处理器可在单周期发射多条指令，并借助寄存器重命名与分支预测挖掘指令级并行。至2000年前后，主频逼近4 GHz，单核性能增长接近极限。"),
    ("h2", "1.2  多核集成与片上系统"),
    ("p", "主频受阻后，工业界转向线程级并行。2005年前后双核、四核处理器相继量产，多核成为延续性能增长的主要手段；"
          "同时多线程（simultaneous multithreading, SMT）通过共享执行资源提高核内利用率。随着集成度提高，内存控制器与图形处理器被移入芯片，"
          "形成片上系统（system on chip, SoC），性能增长转而依赖核数、缓存层次与专用单元的协同优化。"),

    ("h1", "2  当前面临的主要瓶颈"),
    ("p", "（1）功耗墙。动态功耗近似与频率和电压的平方成正比，频率提升伴随散热压力上升，暗硅（dark silicon）现象使部分电路难以同时满负荷工作。"
          "（2）存储墙。处理器与动态随机存储器（dynamic random access memory, DRAM）的速度差距持续扩大，缓存缺失带来的访存延迟成为制约实际性能的关键。"
          "（3）成本约束。特征尺寸进入纳米量级后，光刻与制造成本急剧攀升，大芯片面积带来的良率损失使单片集成（monolithic integration）的经济性下降。"),

    ("h1", "3  未来的发展方向"),
    ("h2", "3.1  芯粒集成与先进封装"),
    ("p", "芯粒（chiplet）将大芯片拆分为功能独立的小芯片，经高密度互连与先进封装重新组合。文献[3]从片上系统架构、互连、电子设计自动化（electronic design automation, EDA）"
          "与封装四个层面梳理了该技术，文献[4]介绍了通用芯粒互联标准（Universal Chiplet Interconnect Express, UCIe）的分层协议。"
          "该路线可提升良率、缩短开发周期并混用不同工艺节点，但热管理、测试与跨厂商互操作仍是难点。"),
    ("h2", "3.2  开放指令集与生态重构"),
    ("p", "RISC-V以模块化、可扩展的指令集降低研发门槛。文献[1]总结了向量、加密等扩展的标准化进展，文献[2]报道了面向工业级标准的高性能开源处理器实践，"
          "表明开放指令集已从学术探索走向工程可用，其风险在于生态碎片化与软件迁移成本。"),
    ("h2", "3.3  领域专用体系结构"),
    ("p", "通用核收益递减使领域专用体系结构（domain-specific architecture, DSA）受到重视。针对人工智能、网络等负载定制数据通路，"
          "可在相同工艺下获得数量级的能效提升，但专用化程度越高，适用范围越窄。"),
    ("h2", "3.4  存算一体"),
    ("p", "存算一体（compute-in-memory, CIM）在存储阵列内完成乘累加运算，减少数据搬运开销。文献[5]综述了面向深度学习加速的CIM技术，"
          "指出其能效优势与精度、工艺变动性方面的限制。"),
    ("h2", "3.5  机器学习辅助设计"),
    ("p", "机器学习正进入版图规划、逻辑综合与验证环节。文献[6]梳理了机器学习在硬件设计验证中的应用与前景，表明其可缩短迭代周期，"
          "但模型的可解释性与泛化能力仍需加强。"),

    ("h1", "4  结论"),
    ("p", "从位数扩展、流水线深化到多核集成，CPU的演进始终围绕如何高效利用有限晶体管展开。工艺红利减弱后，集成方式与计算范式成为新的突破口。"
          "芯粒集成、开放指令集、领域专用架构、存算一体与智能设计将共同塑造下一代CPU，竞争焦点由峰值算力转向能效、可扩展性与生态完整性。"),
]

REFS = [
    "[1] CUI E, LI T, WEI Q. RISC-V instruction set architecture extensions: A survey[J]. IEEE Access, 2023, 11: 24696-24711.",
    "[2] WANG K, CHEN J, XU Y, et al. XiangShan: An open source project for high-performance RISC-V processors meeting industrial-grade standards[J]. IEEE Micro, 2025, 45(3): 49-57.",
    "[3] LIU H, DU Y, PU B, et al. Survey of chiplet technology: SoC architecture, interconnect, EDA, and advanced packaging[J]. IEEE Journal on Emerging and Selected Topics in Circuits and Systems, 2025, 15(4): 514-536.",
    "[4] DAS SHARMA D. An introduction to the Universal Chiplet Interconnect Express (UCIe)[J]. ACM Computing Surveys, 2026, 58(13): 1-46.",
    "[5] MENG F, LU W D. Compute-in-memory technologies for deep learning acceleration[J]. IEEE Nanotechnology Magazine, 2024, 18(1): 44-52.",
    "[6] WU N, LI Y, YANG H, et al. Survey of machine learning for software-assisted hardware design verification: Past, present, and prospect[J]. ACM Transactions on Design Automation of Electronic Systems, 2024, 29(4): 1-42.",
]

CITE_RE = re.compile(r"(\[\d+(?:—\d+)?\])")


def style_run(run, cn_font, size, bold=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), cn_font)


def add_text(p, text, cn_font, size, bold=False):
    for part in CITE_RE.split(text):
        if not part:
            continue
        run = p.add_run(part)
        style_run(run, cn_font, size, bold)
        if CITE_RE.fullmatch(part):
            run.font.superscript = True


def body_para(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(21)
    pf.line_spacing = 1.25
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    add_text(p, text, "宋体", 10.5)
    return p


def heading(doc, text, level):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(9 if level == 1 else 6)
    pf.space_after = Pt(4 if level == 1 else 3)
    pf.line_spacing = 1.25
    pf.keep_with_next = True
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if level == 1:
        add_text(p, text, "宋体", 12, bold=True)   # 一级标题：小四宋体
    else:
        add_text(p, text, "黑体", 10.5)             # 二级标题：五号黑体
    return p


def label_para(doc, label, content):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.line_spacing = 1.25
    pf.space_before = Pt(3)
    pf.space_after = Pt(3)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r1 = p.add_run(label)
    style_run(r1, "黑体", 10.5)
    add_text(p, content, "宋体", 10.5)
    return p


doc = Document()

sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(2.5)
sec.bottom_margin = Cm(2.5)
sec.left_margin = Cm(2.5)
sec.right_margin = Cm(2.5)

normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(10.5)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
normal.paragraph_format.line_spacing = 1.25
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.space_after = Pt(0)

# 标题
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(10)
style_run(p.add_run(TITLE), "黑体", 16)

# 作者信息
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(14)
style_run(p.add_run(AUTHOR), "宋体", 12)

label_para(doc, "摘要：", ABSTRACT)
label_para(doc, "关键词：", KEYWORDS)

for kind, text in BODY:
    if kind == "h1":
        heading(doc, text, 1)
    elif kind == "h2":
        heading(doc, text, 2)
    else:
        body_para(doc, text)

# 参考文献
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(12)
p.paragraph_format.space_after = Pt(4)
p.paragraph_format.keep_with_next = True
style_run(p.add_run("参考文献"), "宋体", 12, bold=True)

for ref in REFS:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.25
    pf.space_before = Pt(0)
    pf.space_after = Pt(2)
    pf.left_indent = Pt(21)
    pf.first_line_indent = Pt(-21)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    m = re.match(r"(\[\d+\])\s*(.*)", ref)
    num_run = p.add_run(m.group(1) + " ")
    style_run(num_run, "宋体", 9)          # 序号不上标
    add_text(p, m.group(2), "宋体", 9)     # 小五

doc.save(OUT)

# 统计
plain = "".join(t for k, t in BODY if k == "p")
cn = len(re.findall(r"[\u4e00-\u9fff]", plain))
total_words = len(re.sub(r"\s", "", plain))
abstract_cn = len(re.findall(r"[\u4e00-\u9fff]", ABSTRACT))
print("saved:", OUT)
print("摘要汉字数:", abstract_cn, "摘要总字符:", len(re.sub(r"\s", "", ABSTRACT)))
print("正文汉字数:", cn, "正文总字符:", total_words)
