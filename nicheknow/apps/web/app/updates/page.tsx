import Link from "next/link";
import type { Metadata } from "next";
import {
  CATEGORIES,
  formatDate,
  type CategorySlug,
  type Item,
} from "@nicheknow/shared";

import { ItemCard } from "@/components/item-card";
import { search } from "@/lib/api";

export const metadata: Metadata = {
  title: "最近更新 · 泥车知道",
  description: "东南大学活动与通知的按时间倒序列表，可按分类筛选。",
  alternates: { canonical: "/updates" },
};

const PAGE_SIZE = 20;

interface Params {
  category?: string;
  page?: string;
}

function dayLabel(iso: string, now = new Date()): string {
  const text = /[+-]\d{2}:?\d{2}$|Z$/.test(iso) ? iso : `${iso}+08:00`;
  const at = new Date(text);
  if (!Number.isFinite(at.getTime())) return "日期不明";
  const startOf = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((startOf(now) - startOf(at)) / 86400000);
  if (days <= 0) return "今天";
  if (days === 1) return "昨天";
  if (days < 7) return `${days} 天前`;
  return formatDate(iso);
}

function groupByDay(items: Item[], now = new Date()): Array<{ label: string; items: Item[] }> {
  const buckets = new Map<string, Item[]>();
  for (const item of items) {
    const stamp = item.publishedAt ?? item.startsAt ?? "";
    const label = stamp ? dayLabel(stamp, now) : "日期不明";
    const list = buckets.get(label) ?? [];
    list.push(item);
    buckets.set(label, list);
  }
  return Array.from(buckets, ([label, list]) => ({ label, items: list }));
}

export default async function UpdatesPage({ searchParams }: { searchParams: Promise<Params> }) {
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page ?? "1") || 1);
  const category = CATEGORIES.some((c) => c.slug === sp.category) ? (sp.category as CategorySlug) : undefined;
  const since = sp.since === "7" ? 7 : sp.since === "30" ? 30 : undefined;

  const result = await search("", { sort: "latest", page, pageSize: PAGE_SIZE, category, since });
  const groups = groupByDay(result.items);
  const totalPages = Math.max(1, Math.ceil(result.total / PAGE_SIZE));

  const href = (patch: { category?: string | null; page?: string; since?: string | null }) => {
    const qs = new URLSearchParams();
    const nextCategory = patch.category === null ? undefined : patch.category ?? category;
    const nextSince = patch.since === null ? undefined : patch.since ?? (since ? String(since) : undefined);
    if (nextCategory) qs.set("category", nextCategory);
    if (nextSince) qs.set("since", nextSince);
    if (patch.page) qs.set("page", patch.page);
    const text = qs.toString();
    return text ? `/updates?${text}` : "/updates";
  };

  return (
    <div className="container page">
      <header className="page-head">
        <h1>最近更新</h1>
        <p className="page-sub">
          按发布时间倒序{since ? `，只看近 ${since} 天` : ""}。想看更细的筛选，去
          <Link href="/search?sort=latest">搜索</Link>。
        </p>
      </header>

      <div className="filters">
        <span className="filter-label">时间</span>
        {[
          { key: null, label: "全部" },
          { key: "7", label: "近 7 天" },
          { key: "30", label: "近 30 天" },
        ].map((opt) => (
          <Link
            key={opt.label}
            className={`chip${(since ? String(since) : null) === opt.key ? " chip-on" : ""}`}
            data-on={(since ? String(since) : null) === opt.key ? "true" : undefined}
            href={href({ since: opt.key, page: undefined })}
          >
            {opt.label}
          </Link>
        ))}
      </div>


        <span className="chip-label">分类</span>
        <Link
          className={`chip${category ? "" : " chip-on"}`}
          data-on={category ? "false" : "true"}
          href={href({ category: "", page: "" })}
        >
          全部
        </Link>
        {CATEGORIES.map((c) => (
          <Link
            key={c.slug}
            className={`chip${category === c.slug ? " chip-on" : ""}`}
            data-on={category === c.slug ? "true" : "false"}
            href={href({ category: c.slug, page: "" })}
          >
            {c.name}
          </Link>
        ))}
      </div>

      {groups.length > 0 ? (
        groups.map((group) => (
          <section className="update-day" key={group.label}>
            <h2 className="update-day-head">
              {group.label}
              <span>{group.items.length} 条</span>
            </h2>
            <ul className="item-list">
              {group.items.map((item) => (
                <ItemCard key={item.id} item={item} />
              ))}
            </ul>
          </section>
        ))
      ) : (
        <p className="empty">这个分类下还没有内容。</p>
      )}

      {totalPages > 1 && (
        <nav className="pager" aria-label="分页">
          {page > 1 && <Link href={href({ page: String(page - 1) })}>上一页</Link>}
          <span>
            第 {page} / {totalPages} 页
          </span>
          {page < totalPages && <Link href={href({ page: String(page + 1) })}>下一页</Link>}
        </nav>
      )}
    </div>
  );
}
