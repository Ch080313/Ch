import Link from "next/link";
import { CATEGORIES, categoryBySlug, formatDate, relativeTime } from "@nicheknow/shared";
import { SearchBox } from "@/components/search-box";
import { ItemCard } from "@/components/item-card";
import { getCategoryCards, getItems } from "@/lib/api";
import { getStats } from "@/lib/stats";
import { getGuides } from "@/lib/guides";

const HOT = ["讲座", "奖学金", "选课", "校车", "社团招新", "简历"];

export default async function HomePage() {
  const [cards, all, stats, guides] = await Promise.all([
    getCategoryCards(),
    getItems({ pageSize: 60 }),
    getStats(),
    getGuides({ pageSize: 4 }),
  ]);
  const counts: Record<string, { count: number; fresh: number }> = {};
  for (const card of cards) counts[card.slug] = { count: card.count, fresh: card.newThisWeek };

  // 近期活动：只要还没开始的，按开始时间从近到远；都结束了才回退到最近几场
  const now = Date.now();
  const upcomingEvents = all.items
    .filter((i) => i.kind === "event" && i.startsAt)
    .filter((i) => {
      const start = new Date(i.startsAt as string).getTime();
      return Number.isFinite(start) && start >= now;
    })
    .sort((a, b) => String(a.startsAt).localeCompare(String(b.startsAt)))
    .slice(0, 4);
  const events = upcomingEvents.length
    ? upcomingEvents
    : all.items
        .filter((i) => i.kind === "event" && i.startsAt)
        .sort((a, b) => String(b.startsAt).localeCompare(String(a.startsAt)))
        .slice(0, 4);
  const notices = all.items.filter((i) => i.kind === "notice").slice(0, 4);
  const updated = [...all.items]
    .sort((a, b) => String(b.publishedAt ?? "").localeCompare(String(a.publishedAt ?? "")))
    .slice(0, 5);

  return (
    <>
      <section className="hero">
        <div className="container">
          <span className="hero-kicker">止于至善 · 信息也该如此</span>
          <h1>
            东大的活动与通知，<em>搜一次就够</em>
          </h1>
          <p>
            讲座、社团、文体、就业、教务、奖学金、办事指南——12 类信息来自机构公众号与学校官网，
            按校区、时间、是否需报名筛选，关键词、简称、错别字都能找到。
          </p>

          <SearchBox />

          <div className="hot">
            <span>大家在搜：</span>
            {HOT.map((k) => (
              <Link key={k} href={`/search?q=${encodeURIComponent(k)}`}>
                {k}
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="week-band" aria-label="本周概览">
        <div className="container week-inner">
          <span className="week-label">本周</span>
          <ul className="week-facts">
            <li>
              <Link href="/search?since=7&sort=latest">
                <strong>{stats.thisWeek.newItems}</strong> 条新增
              </Link>
            </li>
            <li>
              <Link href="/search?sort=upcoming">
                <strong>{stats.thisWeek.upcomingEvents}</strong> 场活动即将开始
              </Link>
            </li>
            <li>
              <strong>{CATEGORIES.length}</strong> 个分类 ·{" "}
              <strong>{stats.totals.sourcesWithItems}</strong> 个来源有内容
            </li>
          </ul>
          <span className="week-links">
            <Link href="/calendar">看日历</Link>
            <Link href="/stats">数据看板</Link>
          </span>
          {stats.demo ? <span className="week-demo">演示数据</span> : null}
          <span className="week-updated">
            数据更新：{stats.lastIngest.label}
            {stats.lastIngest.at ? `（${formatDate(stats.lastIngest.at)}）` : ""}
          </span>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>按分类浏览</h2>
            <Link className="more" href="/category/lectures">
              12 个分类
            </Link>
          </div>
          <div className="cat-grid">
            {CATEGORIES.map((c) => (
              <Link
                key={c.slug}
                className="cat-card"
                href={`/category/${c.slug}`}
                style={{ borderTopColor: c.color }}
              >
                <span className="cat-name">{c.name}</span>
                <span className="cat-desc">{c.desc}</span>
                <span className="cat-count">
                {counts[c.slug]?.count ?? 0} 条
                {(counts[c.slug]?.fresh ?? 0) > 0 && (
                  <em className="cat-fresh">本周 +{counts[c.slug]?.fresh}</em>
                )}
              </span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>常用办事指南</h2>
            <Link className="more" href="/guides">
              全部指南
            </Link>
          </div>
          <ul className="guide-grid">
            {guides.items.map((g) => (
              <li key={g.slug}>
                <Link className="guide-card" href={`/guides/${g.slug}`}>
                  <span className="guide-title">{g.title}</span>
                  <span className="guide-dept">{g.dept}</span>
                  <span className="guide-summary">{g.summary}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </section>


      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>最近更新</h2>
            <Link className="more" href="/updates">
              全部更新 →
            </Link>
          </div>
          <ul className="update-list">
            {updated.map((item) => (
              <li key={item.id} className="update-row">
                <span className="update-dot" style={{ background: categoryBySlug(item.category)?.color }} />
                <Link className="update-title" href={`/item/${item.id}`}>
                  {item.title}
                </Link>
                <span className="update-cat">{categoryBySlug(item.category)?.name ?? ""}</span>
                <span className="update-time">{relativeTime(item.publishedAt)}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>近期活动</h2>
            <Link className="more" href="/category/arts">
              查看全部活动
            </Link>
          </div>
          <ul className="item-list">
            {events.map((item) => (
              <ItemCard key={item.id} item={item} />
            ))}
          </ul>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>最新通知</h2>
            <Link className="more" href="/category/campus">
              查看全部通知
            </Link>
          </div>
          <ul className="item-list">
            {notices.map((item) => (
              <ItemCard key={item.id} item={item} />
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}
