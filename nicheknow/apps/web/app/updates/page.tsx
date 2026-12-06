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
  description: "东南大学活动与通知的按时间倒序列表，可按类型、分类与时间范围筛选。",
  alternates: { canonical: "/updates" },
};

const PAGE_SIZE = 20;

interface Params {
  category?: string;
  kind?: string;
  since?: string;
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

type Patch = {
  category?: string | null;
  kind?: string | null;
  since?: string | null;
  page?: string;
};

export default async function UpdatesPage({ searchParams }: { searchParams: Promise<Params> }) {
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page ?? "1") || 1);
  const category = CATEGORIES.some((c) => c.slug === sp.category) ? (sp.category as CategorySlug) : undefined;
  const since = sp.since === "7" ? 7 : sp.since === "30" ? 30 : undefined;
  const kind = sp.kind === "event" || sp.kind === "notice" ? sp.kind : undefined;

  const result = await search("", { sort: "latest", page, pageSize: PAGE_SIZE, category, since });
  // 类型在本地筛：接口一次给 20 条，筛完再按天分组，避免“这一页刚好全是通知”
  const items = kind ? result.items.filter((i) => i.kind === kind) : result.items;
  const groups = groupByDay(items);
  const totalPages = Math.max(1, Math.ceil(result.total / PAGE_SIZE));

  const href = (patch: Patch) => {
    const qs = new URLSearchParams();
    const nextCategory = patch.category === null ? undefined : patch.category ?? category;
    const nextKind = patch.kind === null ? undefined : patch.kind ?? kind;
    const nextSince = patch.since === null ? undefined : patch.since ?? (since ? String(since) : undefined);
    if (nextCategory) qs.set("category", nextCategory);
    if (nextKind) qs.set("kind", nextKind);
    if (nextSince) qs.set("since", nextSince);
    if (patch.page) qs.set("page", patch.page);
    const text = qs.toString();
    return text ? `/updates?${text}` : "/updates";
  };

  const kindChips = [
    { key: null as string | null, label: "全部" },
    { key: "event", label: "活动" },
    { key: "notice", label: "通知" },
  ];

  return (
    <div className="container page">
      <header className="page-head">
        <h1>最近更新</h1>
        <p className="page-sub">
          按发布时间倒序{since ? `，只看近 ${since} 天` : ""}
          {kind ? `，只看${kind === "event" ? "活动" : "通知"}` : ""}。点标题直接打开发布单位的原文，
          想看站内的摘要与收藏点「站内详情」。要更细的筛选，去
          <Link href="/search?sort=latest">搜索</Link>。
        </p>
      </header>

      <div className="filters" role="group" aria-label="按类型筛选">
        <span className="filter-label">类型</span>
        {kindChips.map((opt) => (
          <Link
            key={opt.label}
            className={`chip${(kind ?? null) === opt.key ? " chip-on" : ""}`}
            data-on={(kind ?? null) === opt.key ? "true" : "false"}
            href={href({ kind: opt.key, page: "" })}
          >
            {opt.label}
          </Link>
        ))}
      </div>

      <div className="filters" role="group" aria-label="按时间筛选">
        <span className="filter-label">时间</span>
        {[
          { key: null as string | null, label: "全部" },
          { key: "7", label: "近 7 天" },
          { key: "30", label: "近 30 天" },
        ].map((opt) => (
          <Link
            key={opt.label}
            className={`chip${(since ? String(since) : null) === opt.key ? " chip-on" : ""}`}
            data-on={(since ? String(since) : null) === opt.key ? "true" : "false"}
            href={href({ since: opt.key, page: undefined })}
          >
            {opt.label}
          </Link>
        ))}
      </div>

      <div className="filters" role="group" aria-label="按分类筛选">
        <span className="filter-label">分类</span>
        <Link
          className={`chip${category ? "" : " chip-on"}`}
          data-on={category ? "false" : "true"}
          href={href({ category: null, page: "" })}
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
                <ItemCard key={item.id} item={item} sourceFirst />
              ))}
            </ul>
          </section>
        ))
      ) : (
        <p className="empty">
          没有符合筛选的内容{kind ? `（只看${kind === "event" ? "活动" : "通知"}）` : ""}，试试放宽时间或分类。
        </p>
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
