from pathlib import Path

web = Path(__file__).resolve().parent

# 1) 表单接受初始原因
f = web / "components/report-form.tsx"
t = f.read_text(encoding="utf-8")
t = t.replace(
    """interface Props {
  itemId: string;
  itemTitle: string;
}""",
    """interface Props {
  itemId: string;
  itemTitle: string;
  initialReason?: string;
}

const REASON_VALUES = REASONS.map((r) => r.value) as readonly string[];""",
    1,
)
t = t.replace(
    'export function ReportForm({ itemId, itemTitle }: Props) {\n  const [reason, setReason] = useState<string>("wrong");',
    'export function ReportForm({ itemId, itemTitle, initialReason }: Props) {\n  const [reason, setReason] = useState<string>(() =>\n    initialReason && REASON_VALUES.includes(initialReason) ? initialReason : "wrong",\n  );',
    1,
)
f.write_text(t, encoding="utf-8")

# 2) 反馈页读 reason 并传给表单
p = web / "app/report/page.tsx"
pt = p.read_text(encoding="utf-8")
pt = pt.replace(
    '  searchParams: Promise<{ item?: string }>;',
    '  searchParams: Promise<{ item?: string; reason?: string }>;',
    1,
)
pt = pt.replace(
    '  const { item: itemId } = await searchParams;',
    '  const { item: itemId, reason } = await searchParams;',
    1,
)
import re

m = re.search(r"<ReportForm\s+itemId=\{item\.id\}\s+itemTitle=\{item\.title\}\s*/>", pt)
if not m:
    print(pt[pt.index("<ReportForm") : pt.index("<ReportForm") + 200])
    raise SystemExit("form usage not found")
pt = pt.replace(m.group(0), '<ReportForm itemId={item.id} itemTitle={item.title} initialReason={reason} />', 1)
p.write_text(pt, encoding="utf-8")

# 3) 条目详情页：反馈带原因，并在来源行旁加「信息有误？」
d = web / "app/item/[id]/page.tsx"
dt = d.read_text(encoding="utf-8")
assert "反馈" in dt
old_fb = '反馈'
idx = dt.rindex(old_fb)
# 找到该链接的 href
start = dt.rfind("<Link", 0, idx)
seg = dt[start : idx + 40]
print("feedback link:", seg.replace("\n", " ")[:180])
