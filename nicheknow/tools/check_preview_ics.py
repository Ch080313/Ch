"""在 node 里验证预览页的 ICS 生成逻辑（不启浏览器）。"""

import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "preview" / "index.html"
NODE = r"D:\Users\Lenovo\Desktop\新建文件夹\resources\runtime\primary-runtime\dependencies\node\bin\node.exe"

html = PREVIEW.read_text(encoding="utf-8")
start = html.index("function icsEscape")
end = html.index("function downloadIcs")
body = html[start:end]

harness = """
const ITEMS = [
  {
    id: "evt-1001",
    title: "人工智能与城市计算，从大模型到城市治理",
    startsAt: "2026-12-05T19:00:00+08:00",
    endsAt: null,
    campusName: "九龙湖校区",
    venue: "教三-105",
    organizer: "计算机科学与工程学院",
    publishedAt: "2026-12-01T10:00:00+08:00",
    sourceUrl: "https://example.seu.edu.cn/1",
  },
  {
    id: "ntc-2002",
    title: "关于 2026-2027 学年第二学期选课工作的通知（含体育选课）",
    startsAt: null,
    endsAt: null,
    campusName: "四牌楼校区",
    venue: "",
    organizer: "教务处",
    publishedAt: "2026-12-01T09:00:00+08:00",
    sourceUrl: "",
  },
];

""" + body + """
const text = buildIcs(ITEMS);
const lines = text.split("\\r\\n");
const tooLong = lines.filter((line) => new TextEncoder().encode(line).length > 75);
const events = (text.match(/BEGIN:VEVENT/g) || []).length;

console.log("begins", text.startsWith("BEGIN:VCALENDAR\\r\\n"));
console.log("ends", text.endsWith("END:VCALENDAR\\r\\n"));
console.log("events", events);
console.log("dtstart", text.includes("DTSTART;TZID=Asia/Shanghai:20261205T190000"));
console.log("dtend+120", text.includes("DTEND;TZID=Asia/Shanghai:20261205T210000"));
console.log("fold-ok", tooLong.length === 0);
console.log("crlf-only", !/[^\\r]\\n/.test(text));
console.log("title-kept", text.includes("人工智能与城市计算，从大模型到城市治理"));
console.log("no-event-for-notice", !text.includes("UID:ntc-2002@nicheknow.cn"));
console.log("single-event", events === 1);
"""

path = ROOT / "preview" / "_ics_test.js"
path.write_text(harness, encoding="utf-8")
try:
    result = subprocess.run([NODE, str(path)], capture_output=True, text=True, encoding="utf-8")
    print(result.stdout.strip())
    if result.returncode != 0:
        print(result.stderr.strip())
        raise SystemExit(1)
finally:
    path.unlink(missing_ok=True)
