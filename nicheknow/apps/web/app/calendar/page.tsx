import type { Metadata } from "next";
import Link from "next/link";
import { formatDateTime } from "@nicheknow/shared";
import { FeedButtons } from "@/components/feed-buttons";
import { getItems } from "@/lib/api";

export const metadata: Metadata = {
  title: "活动日历",
  description: "东南大学校园活动日历：按日查看讲座、演出、宣讲会与社团活动。",
};

const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

type Parts = { y: number; m: number; d: number };

/** 东八区年月日，避免服务器时区把「晚上 8 点」算到第二天 */
function partsOf(iso: string): Parts {
  const fmt = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  const [y, m, d] = fmt.format(new Date(iso)).split("-").map(Number);
  return { y, m, d };
}

function monthKey(p: Parts): string {
  return `${p.y}-${String(p.m).padStart(2, "0")}`;
}

function shiftMonth(key: string, delta: number): string {
  const [y, m] = key.split("-").map(Number);
  const next = new Date(Date.UTC(y, m - 1 + delta, 1));
  return `${next.getUTCFullYear()}-${String(next.getUTCMonth() + 1).padStart(2, "0")}`;
}

function currentMonth(): string {
  const now = new Date();
  const p = partsOf(now.toISOString());
  return monthKey(p);
}

export default async function CalendarPage({
  searchParams,
}: {
  searchParams: Promise<{ m?: string }>;
}) {
  const sp = await searchParams;
  const raw = (sp.m ?? "").trim();
  const key = /^\d{4}-\d{2}$/.test(raw) ? raw : currentMonth();
  const [year, month] = key.split("-").map(Number);

  const { items } = await getItems({ pageSize: 200 });
  const events = items.filter((i) => i.kind === "event" && i.startsAt);

  // 只留当月：之前按“日”分组，跨月活动会撞到同一天上
  const byDay = new Map<number, typeof events>();
  for (const e of events) {
    const p = partsOf(e.startsAt as string);
    if (p.y !== year || p.m !== month) continue;
    byDay.set(p.d, [...(byDay.get(p.d) ?? []), e]);
  }
  const monthTotal = [...byDay.values()].reduce((sum, list) => sum + list.length, 0);

  const first = new Date(Date.UTC(year, month - 1, 1));
  const offset = (first.getUTCDay() + 6) % 7; // 周一为一周起点
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();

  const cells: (number | null)[] = [
    ...Array.from({ length: offset }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => i + 1),
  ];
  while (cells.length % 7 !== 0) cells.push(null);

  const prev = shiftMonth(key, -1);
  const next = shiftMonth(key, 1);

  return (
    <div className="container">
      <div className="page-head">
        <h1 className="page-title">活动日历</h1>
        <p className="page-lede">
          {year} 年 {month} 月 · 共 {monthTotal} 场活动。点日期下的条目直达详情。
        </p>
      </div>

      <div className="month-nav" aria-label="切换月份">
        <Link className="chip" href={`/calendar?m=${prev}`}>
          ← {shiftMonth(key, -1).replace("-", " 年 ")} 月
        </Link>
        <Link className="chip" href="/calendar">
          本月
        </Link>
        <Link className="chip" href={`/calendar?m=${next}`}>
          {shiftMonth(key, 1).replace("-", " 年 ")} 月 →
        </Link>
      </div>

      <FeedButtons
        start={`${year}-${String(month).padStart(2, "0")}-01`}
        end={`${year}-${String(month).padStart(2, "0")}-${String(daysInMonth).padStart(2, "0")}`}
        label={`本月（${month} 月）`}
      />

      {monthTotal === 0 ? (
        <div className="cal-empty" role="status">
          <p className="cal-empty-title">这个月还没有收录到活动</p>
          <p className="cal-empty-lede">
            可能是还没发，也可能是我们还没接上主办方的发布渠道。可以看看下个月，或者按「即将开始」搜一遍。
          </p>
          <div className="cal-empty-actions">
            <Link className="chip" href={`/calendar?m=${next}`}>
              看 {shiftMonth(key, 1).replace("-", " 年 ")} 月
            </Link>
            <Link className="chip" href="/search?sort=upcoming">
              搜即将开始
            </Link>
            <Link className="chip" href="/sources">
              看哪些来源还没接
            </Link>
          </div>
        </div>
      ) : null}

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
