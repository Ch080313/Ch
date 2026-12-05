"""第 5 步（VI）静态自检：文件存在性、TSX 括号/标签配平、CSS 变量、manifest 内容。"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]  # nicheknow/
WORKSPACE = ROOT.parent  # default-workspace/
WEB = ROOT / "apps" / "web"

CHECKS: list[tuple[str, bool]] = []


def check(name: str, ok: bool) -> None:
    CHECKS.append((name, bool(ok)))


# 1. 新增文件存在
for rel in [
    "apps/web/components/school-mark.tsx",
    "apps/web/app/icon.svg",
    "apps/web/app/manifest.ts",
    "assets/vi/README.md",
]:
    check(f"存在 {rel}", (ROOT / rel).is_file())

# 2. school-mark 关键行为
mark = (WEB / "components" / "school-mark.tsx").read_text(encoding="utf-8")
check("school-mark 读取 NEXT_PUBLIC_SEU_MARK", "NEXT_PUBLIC_SEU_MARK" in mark)
check("school-mark 有 onError 回退", "onError" in mark and "setBroken" in mark)
check("school-mark 声明 client 组件", mark.startswith('"use client"'))
check("school-mark 默认导出命名组件", "export function SchoolMark" in mark)

# 3. 页头已接入组件，不再硬编码字母
header = (WEB / "components" / "site-header.tsx").read_text(encoding="utf-8")
check("页头 import SchoolMark", "from \"@/components/school-mark\"" in header)
check("页头渲染 <SchoolMark />", "<SchoolMark />" in header)
check("页头不再直接写 SEU 字母", "SEU\n" not in header)
check("导航高亮用 activeKeyOf", "activeKeyOf" in header)
check("分类页按 kind 归类", "CATEGORY_KIND" in header)
check("不再用 pathname 直接判高亮", "aria-current={pathname ===" not in header)
check("导航含来源入口", 'href: "/sources"' in header)

# 4. CSS 变量：品牌色 5 个全在 :root，且存在 .seal-img
css = (WEB / "app" / "globals.css").read_text(encoding="utf-8")
root = css.split("}", 1)[0]
for token, value in [
    ("--green-900", "#0b5d3b"),
    ("--green-700", "#127a4b"),
    ("--green-050", "#e7f1ea"),
    ("--gold", "#e8b23a"),
    ("--bg", "#fafbf7"),
]:
    check(f"色板 {token} = {value}", f"{token}: {value};" in root)
check("存在 .seal-img 样式", ".seal-img {" in css)
check("存在品牌色阶别名", "--gold-400: #e8b23a;" in css and "--green-300:" in css)

# 5. icon.svg 合法（简单结构校验）
icon = (WEB / "app" / "icon.svg").read_text(encoding="utf-8")
check("icon.svg 是 svg", icon.lstrip().startswith("<svg"))
check("icon.svg 含品牌色", "#0B5D3B" in icon and "#E8B23A" in icon)
check("icon.svg 闭合", icon.rstrip().endswith("</svg>"))

# 6. manifest 关键字段
man = (WEB / "app" / "manifest.ts").read_text(encoding="utf-8")
check("manifest name 含泥车知道", "泥车知道" in man)
check("manifest theme_color 深绿", '"#0B5D3B"' in man)
check("manifest 不注册 service worker", "serviceWorker" not in man and "sw.js" not in man)

# 7. 文档同步
readme = (ROOT / "README.md").read_text(encoding="utf-8")
check("README 有 VI 小节", "## 9. VI 与品牌（第 5 步）" in readme)
check("README 指向 assets/vi", "assets/vi/README.md" in readme)
agent = (WORKSPACE / "AGENT.md").read_text(encoding="utf-8")
check("AGENT 记录第 5 步", "第 5 步，VI 与品牌" in agent)

# 8. TSX 括号配平（粗检，忽略字符串内容）
for rel in ["apps/web/components/school-mark.tsx"]:
    src = (ROOT / rel).read_text(encoding="utf-8")
    stripped = re.sub(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'', '""', src)
    for open_ch, close_ch in [("{", "}"), ("(", ")"), ("[", "]")]:
        check(f"{rel} {open_ch}{close_ch} 配平", stripped.count(open_ch) == stripped.count(close_ch))

header = (ROOT / "apps" / "web" / "components" / "site-header.tsx").read_text(encoding="utf-8")
css_text = (WEB / "app" / "globals.css").read_text(encoding="utf-8")
check("页头有折叠按钮", "nav-toggle" in header)
check("折叠按钮带 aria-expanded", "aria-expanded={open}" in header)
check("换页自动收起", "}, [pathname]);" in header)
check("移动端菜单样式", '.site-header[data-open="true"] .main-nav' in css_text)

nf = WEB / "app/not-found.tsx"
err = WEB / "app/error.tsx"
check("有 404 页面", nf.exists())
check("404 有回首页/搜索", "回首页" in nf.read_text(encoding="utf-8") and "直接搜" in nf.read_text(encoding="utf-8"))
check("404 有分类出口", "CATEGORIES.slice(0, 8)" in nf.read_text(encoding="utf-8"))
check("有错误页", err.exists())
check("错误页可重试", "reset()" in err.read_text(encoding="utf-8"))
check("错误页显示错误编号", "error.digest" in err.read_text(encoding="utf-8"))
check("404/错误页样式", ".notfound-code" in css_text and ".notfound-actions" in css_text)

ld = WEB / "app/loading.tsx"
check("有加载骨架", ld.exists())
_ld = ld.read_text(encoding="utf-8")
check("骨架可访问性", "aria-busy" in _ld and "aria-live" in _ld)
check("骨架有卡片列表", "skeleton-card" in _ld and "[0, 1, 2, 3, 4, 5]" in _ld)
check("骨架样式", ".skeleton-page" in css_text and "@keyframes skeleton-shimmer" in css_text)
check("骨架尊重减少动效", "prefers-reduced-motion" in css_text)

_about = (WEB / "app/about/page.tsx").read_text(encoding="utf-8")
check("关于页功能清单", "FEATURES" in _about and ".about-links" in css_text)
check("关于页说明无需登录", "没有注册与登录" in _about)
check("关于页链到来源页", 'href="/sources"' in _about)
check("关于页说明申诉", "/mine" in _about and "申诉" in _about)
check("关于页有 canonical", 'canonical: "/about"' in _about)

passed = sum(1 for _, ok in CHECKS if ok)
failed = [(name, ok) for name, ok in CHECKS if not ok]
for name, ok in CHECKS:
    print(("  ✓ " if ok else "  ✗ ") + name)
print(f"\n第 5 步 VI 自检：{passed}/{len(CHECKS)} 通过")
sys.exit(0 if not failed else 1)
