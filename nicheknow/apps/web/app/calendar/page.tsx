import type { Metadata } from "next";
import Link from "next/link";
import { formatDateTime } from "@nicheknow/shared";
import { FeedButtons } from "@/components/feed-buttons";
import { getItems } from "@/lib/api";

export const metadata: Metadata = {
  title: "活动日历",
  description: "东南大学校园活动日历：按日查看讲座、演出、宣讲会与社团活动。",
};

const YEAR = 2026;
const MONTH = 11; // 0-based：12 月
const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

/** 取东八区的“日”数字，避免服务器时区干扰 */
function dayOfMonth(iso: string): number {
  return Number(
    new Intl.DateTimeFormat("en-US", { timeZone: "Asia/Shanghai", day: "numeric" }).format(
      new Date(iso),
    ),
  );
}

export default async function CalendarPage() {
  const { items } = await getItems({ pageSize: 60 });
  const events = items.filter((i) => i.kind === "event" && i.startsAt);

  const byDay = new Map<number, typeof events>();
  for (const e of events) {
    const d = dayOfMonth(e.startsAt as string);
    byDay.set(d, [...(byDay.get(d) ?? []), e]);
  }

  const first = new Date(Date.UTC(YEAR, MONTH, 1));
  const offset = (first.getUTCDay() + 6) % 7; // 周一为一周起点
  const daysInMonth = new Date(Date.UTC(YEAR, MONTH + 1, 0)).getUTCDate();

  const cells: (number | null)[] = [
    ...Array.from({ length: offset }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => i + 1),
  ];
  while (cells.length % 7 !== 0) cells.push(null);

  return (
    <div className="container">
      <div className="page-head">
        <h1 className="page-title">活动日历</h1>
        <p className="page-lede">
          2026 年 12 月 · 共 {events.length} 场活动。点日期下的条目直达详情。
        </p>
      </div>

      <FeedButtons />

      <div className="cal">
        <div className="cal-head">
          {WEEKDAYS.map((w) => (
            <div key={w}>周{w}</div>
          ))}
        </div>
        <div className="cal-grid">
          {cells.map((day, idx) => (
            <div key={idx} className={`cal-cell${day ? "" : " is-muted"}`}>
              {day && (
                <>
                  <span className="d">{day}</span>
                  <div className="cal-events">
                    {(byDay.get(day) ?? []).map((e) => (
                      <Link key={e.id} href={`/item/${e.id}`} title={e.title}>
                        {formatDateTime(e.startsAt).replace(/^.*?日/, "")} {e.title}
                      </Link>
                    ))}
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      </div>

      <p className="page-lede" style={{ marginTop: 16, fontSize: 13 }}>
        日历只收录有明确开始时间的活动；通知类信息请在 <Link href="/category/campus">校园通知</Link>{" "}
        中查看。
      </p>
    </div>
  );
}
