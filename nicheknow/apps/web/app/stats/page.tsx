import type { Metadata } from "next";
import Link from "next/link";

import { campusLabel, getStats, type StatsData } from "@/lib/stats";

export const metadata: Metadata = {
  title: "数据看板",
  description: "泥车知道收录了多少东南大学的活动与通知、本周新增多少、分布在哪些分类与校区。",
  alternates: { canonical: "/stats" },
};

function pct(count: number, total: number): number {
  if (total <= 0) return 0;
  return Math.max(2, Math.round((count / total) * 100));
}

export default async function StatsPage() {
  const stats: StatsData = await getStats();
  const { totals, thisWeek } = stats;
  const maxCategory = stats.byCategory[0]?.count ?? 0;

  return (
    <main className="wrap">
      <section className="section">
        <div className="section-head">
          <h1>数据看板</h1>
          <span className="section-sub">
            截至 {stats.generatedAt.slice(0, 10)} · 只统计已发布内容
          </span>
        </div>

        <div className="stat-grid">
          <div className="stat-card">
            <span className="stat-num">{totals.items}</span>
            <span className="stat-label">收录条目</span>
            <span className="stat-note">
              活动 {totals.events} · 通知 {totals.notices}
            </span>
          </div>
          <div className="stat-card">
            <span className="stat-num">{thisWeek.newItems}</span>
            <span className="stat-label">本周新增</span>
            <span className="stat-note">最近 7 天发布</span>
          </div>
          <div className="stat-card">
            <span className="stat-num">{thisWeek.upcomingEvents}</span>
            <span className="stat-label">一周内活动</span>
            <span className="stat-note">还没开始的场次</span>
          </div>
          <div className="stat-card">
            <span className="stat-num">{totals.guides}</span>
            <span className="stat-label">办事指南</span>
            <span className="stat-note">去哪办 · 带什么</span>
          </div>
          <div className="stat-card">
            <span className="stat-num">
              {totals.sourcesWithItems}/{totals.sources}
            </span>
            <span className="stat-label">有内容的来源</span>
            <span className="stat-note">活跃 {totals.sourcesActive} 个</span>
          </div>
        </div>

        <div className="board">
          <h2 className="board-title">分类分布</h2>
          {stats.byCategory.length === 0 ? (
            <p className="muted">还没有可统计的内容。</p>
          ) : (
            <ul className="bar-list">
              {stats.byCategory.map((row) => (
                <li key={row.slug} className="bar-row">
                  <Link className="bar-name" href={`/category/${row.slug}`}>
                    {row.name}
                  </Link>
                  <span className="bar-track">
                    <span className="bar-fill" style={{ width: `${pct(row.count, maxCategory)}%` }} />
                  </span>
                  <span className="bar-count">{row.count}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="board">
          <h2 className="board-title">校区分布</h2>
          {stats.campus.length === 0 ? (
            <p className="muted">还没有可统计的内容。</p>
          ) : (
            <ul className="bar-list">
              {stats.campus.map((row) => (
                <li key={row.slug} className="bar-row">
                  <span className="bar-name">{campusLabel(row.slug)}</span>
                  <span className="bar-track">
                    <span className="bar-fill gold" style={{ width: `${pct(row.count, totals.items)}%` }} />
                  </span>
                  <span className="bar-count">{row.count}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <p className="notice-block">
          口径说明：只统计 <code>status=published</code> 的内容；草稿、已隐藏、已下线的条目不计入。
          「本周新增」按发布日期计算，「一周内活动」只统计开始时间落在未来 7 天内的场次。
          {stats.demo ? "（当前为演示数据：后端未启动时用本地样例现算。）" : ""}
        </p>
      </section>
    </main>
  );
}
