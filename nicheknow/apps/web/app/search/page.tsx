import type { Metadata } from "next";
import Link from "next/link";
import {
  CAMPUSES,
  CATEGORIES,
  HOT_SEARCHES,
  categoryBySlug,
  type CampusSlug,
  type CategorySlug,
} from "@nicheknow/shared";
import { SearchBox } from "@/components/search-box";
import { RecentSearches } from "@/components/recent-searches";
import { ItemCard } from "@/components/item-card";
import { search, SOURCE_NAME } from "@/lib/api";
import { getGuides } from "@/lib/guides";
import { getSources } from "@/lib/sources";

export const metadata: Metadata = {
  title: "搜索",
  description: "按关键词、分类、校区、是否需报名检索东南大学的讲座、活动与通知。",
};

type Params = {
  q?: string;
  category?: string;
  campus?: string;
  signup?: string;
  sort?: string;
  group?: string;
  source?: string;
  since?: string;
  page?: string;
};

const SINCES = [
  { key: "7", label: "近 7 天" },
  { key: "30", label: "近 30 天" },
] as const;

function readSince(value: string | undefined): "7" | "30" | undefined {
  return SINCES.some((s) => s.key === value) ? (value as "7" | "30") : undefined;
}

const SORTS = [
  { key: "relevance", label: "相关度" },
  { key: "latest", label: "最新发布" },
  { key: "upcoming", label: "即将开始" },
] as const;

type SortKey = (typeof SORTS)[number]["key"];

function readSort(value: string | undefined): SortKey {
  return SORTS.some((s) => s.key === value) ? (value as SortKey) : "relevance";
}

function chipHref(params: Params, patch: Partial<Params>): string {
  const next = { ...params, ...patch, page: undefined };
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(next)) {
    if (v) qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `/search?${s}` : "/search";
}

export default async function SearchPage({
  searchParams,
}: {
  searchParams: Promise<Params>;
}) {
  const sp = await searchParams;
  const q = (sp.q ?? "").trim();
  const category = CATEGORIES.some((c) => c.slug === sp.category)
    ? (sp.category as CategorySlug)
    : undefined;
  const campus = CAMPUSES.some((c) => c.slug === sp.campus)
    ? (sp.campus as CampusSlug)
    : undefined;
  const signup = sp.signup === "yes" ? "yes" : sp.signup === "no" ? "no" : sp.signup === "1" ? "yes" : undefined;
  const needSignup = signup === "yes";
  const sort = readSort(sp.sort);
  const source = sp.source?.trim() || undefined;
  const since = readSince(sp.since);
  const page = Math.max(1, Number(sp.page ?? "1") || 1);

  const [result, sourceData] = await Promise.all([
    search(q, {
      category,
      campus,
      needSignup,
      signup,
      source,
      since: since ? Number(since) : undefined,
      page,
      pageSize: 10,
      sort,
    }),
    getSources().catch(() => null),
  ]);
  // 只列「有内容」的来源；没有后端时退回到已知的三个来源名（不带计数，避免编数字）
  const sourceChips = (sourceData?.items ?? []).filter((s) => s.itemCount > 0);
  const sourceLinks =
    sourceChips.length > 1
      ? sourceChips.map((s) => ({
          id: s.id,
          label: s.name.replace(/^东南大学/, "") || s.name,
          count: s.itemCount,
        }))
      : Object.entries(SOURCE_NAME).map(([id, name]) => ({
          id,
          label: name.replace(/^东南大学/, "") || name,
          count: 0,
        }));
  const activeFilters: Array<{ key: string; label: string; href: string }> = [];
  if (category) {
    const name = CATEGORIES.find((c) => c.slug === category)?.name ?? category;
    activeFilters.push({
      key: "category",
      label: `分类：${name}`,
      href: chipHref(sp, { category: undefined }),
    });
  }
  if (campus) {
    const name = CAMPUSES.find((c) => c.slug === campus)?.name ?? campus;
    activeFilters.push({
      key: "campus",
      label: `校区：${name}`,
      href: chipHref(sp, { campus: undefined }),
    });
  }
  if (signup) {
    activeFilters.push({
      key: "signup",
      label: signup === "yes" ? "需报名" : "免报名",
      href: chipHref(sp, { signup: undefined }),
    });
  }
  if (since) {
    const label = SINCES.find((s) => s.key === since)?.label ?? `近 ${since} 天`;
    activeFilters.push({ key: "since", label, href: chipHref(sp, { since: undefined }) });
  }
  if (sort !== "relevance") {
    const label = SORTS.find((s) => s.key === sort)?.label ?? sort;
    activeFilters.push({ key: "sort", label: `排序：${label}`, href: chipHref(sp, { sort: undefined }) });
  }
  if (source) {
    activeFilters.push({
      key: "source",
      label: `来源：${SOURCE_NAME[source] ?? source}`,
      href: chipHref(sp, { source: undefined }),
    });
  }
  const totalPages = Math.max(1, Math.ceil(result.total / result.pageSize));
  const groupView = sp.group === "1";
  const grouped = groupView
    ? Array.from(
        result.items.reduce((map, item) => {
          const key = item.category;
          const list = map.get(key) ?? [];
          list.push(item);
          map.set(key, list);
          return map;
        }, new Map<string, typeof result.items>()),
      ).sort((a, b) => b[1].length - a[1].length)
    : null;
  const intentParts = [result.intent?.categoryName, result.intent?.campusName].filter(Boolean) as string[];
  if (result.intent?.needSignup === true) intentParts.push("需报名");
  // 后端返回的命中词（含同义扩展）与原始查询一起做高亮
  const highlightQuery = [q, ...(result.terms ?? [])].filter(Boolean).join(" ");
  const suggestion = result.suggestion ?? null;
  // 零结果时才有必要多拉一次指南：既省一次请求，也避免正常搜索被它拖慢
  const rescued = result.items.length === 0 ? await getGuides({ pageSize: 3 }) : [];
  const hotWords = HOT_SEARCHES.filter((word) => word !== q).slice(0, 6);
  const nearby = CATEGORIES.filter((c) => c.slug !== category).slice(0, 8);

  return (
    <div className="container">
      <div className="page-head">
        <h1 className="page-title">{q ? `“${q}” 的搜索结果` : "搜索"}</h1>
        <p className="page-lede">
          支持关键词、简称（如“车大”“东大”）、错别字与拼音；筛选条件可与关键词叠加。
        </p>
        <SearchBox initial={q} />
      </div>

      {!q && (
        <section className="search-home" aria-label="没有关键词时看什么">
          <div className="search-home-block">
            <span className="search-home-title">大家常搜</span>
            <div className="search-home-chips">
              {HOT_SEARCHES.map((word) => (
                <Link key={word} className="home-chip" href={`/search?q=${encodeURIComponent(word)}`}>
                  {word}
                </Link>
              ))}
            </div>
          </div>
          <RecentSearches />
          <div className="search-home-block">
            <span className="search-home-title">按分类翻</span>
            <div className="search-home-chips">
              {CATEGORIES.map((c) => (
                <Link key={c.slug} className="home-chip" href={`/search?category=${c.slug}&sort=latest`}>
                  {c.name}
                </Link>
              ))}
            </div>
          </div>
          <p className="search-home-hint">
            直接输入关键词也可以；支持简称、错别字与拼音（如 jiangzuo → 讲座）。
          </p>
        </section>
      )}

      <div className="filters" role="group" aria-label="按分类筛选">
        <span className="label">分类</span>
        <Link className="chip" data-on={!category} href={chipHref(sp, { category: undefined })}>
          全部
        </Link>
        {CATEGORIES.map((c) => (
          <Link
            key={c.slug}
            className="chip"
            data-on={category === c.slug}
            href={chipHref(sp, { category: category === c.slug ? undefined : c.slug })}
          >
            {c.name}
          </Link>
        ))}
      </div>

      <div className="filters" role="group" aria-label="按校区筛选">
        <span className="label">校区</span>
        <Link className="chip" data-on={!campus} href={chipHref(sp, { campus: undefined })}>
          全部
        </Link>
        {CAMPUSES.map((c) => (
          <Link
            key={c.slug}
            className="chip"
            data-on={campus === c.slug}
            href={chipHref(sp, { campus: campus === c.slug ? undefined : c.slug })}
          >
            {c.name}
          </Link>
        ))}
        <span className="label" style={{ marginLeft: 8 }}>
          报名
        </span>
        <Link
          className="chip"
          data-on={signup === "yes"}
          href={chipHref(sp, { signup: signup === "yes" ? undefined : "yes" })}
        >
          需报名
        </Link>
        <Link
          className="chip"
          data-on={signup === "no"}
          href={chipHref(sp, { signup: signup === "no" ? undefined : "no" })}
        >
          免报名
        </Link>
      </div>

      {sourceLinks.length > 1 ? (
        <div className="filters" role="group" aria-label="按来源筛选">
          <span className="label">来源</span>
          <Link
            className="chip"
            data-on={!source}
            href={chipHref(sp, { source: undefined, page: undefined })}
          >
            全部
          </Link>
          {sourceLinks.map((s) => (
            <Link
              key={s.id}
              className="chip"
              data-on={source === s.id}
              href={chipHref(sp, { source: s.id, page: undefined })}
            >
              {s.label}
              {s.count > 0 ? <span className="chip-count">{s.count}</span> : null}
            </Link>
          ))}
        </div>
      ) : null}

      <div className="filters" role="group" aria-label="排序方式">
        <span className="label">排序</span>
        {SORTS.map((s) => (
          <Link
            key={s.key}
            className="chip"
            data-on={sort === s.key}
            href={chipHref(sp, { sort: s.key === "relevance" ? undefined : s.key })}
          >
            {s.label}
          </Link>
        ))}
        <span className="label" style={{ marginLeft: 8 }}>
          时间
        </span>
        {SINCES.map((option) => (
          <Link
            key={option.key}
            className="chip"
            data-on={since === option.key}
            href={chipHref(sp, { since: since === option.key ? undefined : option.key })}
          >
            {option.label}
          </Link>
        ))}
        <span className="hint">
          {sort === "upcoming" ? "只看还没开始的活动与通知，按开始时间正序" : ""}
        </span>
      </div>

      {activeFilters.length > 0 && (
        <div className="active-filters">
          <span className="label">已筛选</span>
          {activeFilters.map((f) => (
            <Link key={f.key} className="active-chip" href={f.href}>
              {f.label}
              <span aria-hidden="true">×</span>
            </Link>
          ))}
          <Link
            className="active-clear"
            href={chipHref(sp, {
              category: undefined,
              campus: undefined,
              signup: undefined,
              since: undefined,
              sort: undefined,
              source: undefined,
            })}
          >
            清空筛选
          </Link>
        </div>
      )}

      {intentParts.length > 0 && (
        <p className="intent-line">
          已按 {intentParts.join(" · ")} 理解
          <span className="intent-hint">—— 猜错了就改下面筛选，或换个说法</span>
        </p>
      )}

      <div className="filters">
        <span className="chip-label">视图</span>
        <Link className={`chip${groupView ? "" : " chip-on"}`} data-on={groupView ? "false" : "true"} href={chipHref(sp, { group: undefined })}>
          列表
        </Link>
        <Link className={`chip${groupView ? " chip-on" : ""}`} data-on={groupView ? "true" : "false"} href={chipHref(sp, { group: "1" })}>
          按分类分组
        </Link>
      </div>

      <div className="result-head">
        <span>
          共 {result.total} 条
              {result.tookMs > 0 ? ` · 用时 ${result.tookMs} ms` : " · 演示数据"}
          {result.terms && result.terms.length > 0 ? ` · 命中：${result.terms.slice(0, 4).join("、")}` : ""}
          {since ? ` · 近 ${since} 天` : ""}
        </span>
        <span>
          第 {page} / {totalPages} 页
        </span>
      </div>

      {result.guides && result.guides.length > 0 && (
        <div className="guide-hits">
          <span className="guide-hits-label">办事指南</span>
          {result.guides.map((g) => (
            <Link key={g.id} className="guide-hit" href={`/guides/${g.slug}`}>
              {g.title}
              <small>{g.dept}</small>
            </Link>
          ))}
        </div>
      )}

      {result.items.length > 0 && grouped ? (
        grouped.map(([slug, list]) => (
          <section className="result-group" key={slug}>
            <h2 className="result-group-head">
              {categoryBySlug(slug)?.name ?? slug}
              <span className="result-group-count">{list.length} 条</span>
            </h2>
            <ul className="item-list">
              {list.map((item) => (
                <ItemCard key={item.id} item={item} query={highlightQuery} />
              ))}
            </ul>
          </section>
        ))
      ) : result.items.length > 0 ? (
        <ul className="item-list">
          {result.items.map((item) => (
            <ItemCard key={item.id} item={item} query={highlightQuery} />
          ))}
        </ul>
      ) : (
        <div className="empty">
          <strong>没有找到“{q}”相关内容</strong>
          {suggestion ? (
            <p className="suggest-line">
              你是不是想找：
              <Link className="suggest-link" href={chipHref(sp, { q: suggestion, page: undefined })}>
                {suggestion}
              </Link>
            </p>
          ) : null}

          {activeFilters.length > 0 ? (
            <div className="relax" aria-label="放宽筛选">
              <span className="relax-title">当前筛选可能太窄，去掉一个试试：</span>
              <span className="relax-chips">
                {activeFilters.map((f) => (
                  <Link key={f.key} className="chip chip-ghost" href={f.href}>
                    去掉「{f.label}」
                  </Link>
                ))}
              </span>
            </div>
          ) : null}

          <div className="rescue">
            <div className="rescue-block">
              <span className="rescue-title">换个说法试试</span>
              <span className="rescue-chips">
                {hotWords.map((word) => (
                  <Link
                    key={word}
                    className="chip"
                    href={chipHref(sp, { q: word, page: undefined })}
                  >
                    {word}
                  </Link>
                ))}
              </span>
            </div>

            {rescued.length > 0 && (
              <div className="rescue-block">
                <span className="rescue-title">也许你要办的是</span>
                <span className="rescue-chips">
                  {rescued.map((g) => (
                    <Link key={g.id} className="guide-hit" href={`/guides/${g.slug}`}>
                      {g.title}
                      <small>{g.dept}</small>
                    </Link>
                  ))}
                </span>
              </div>
            )}

            <div className="rescue-block">
              <span className="rescue-title">或者按分类翻</span>
              <span className="rescue-chips">
                {nearby.map((c) => (
                  <Link
                    key={c.slug}
                    className="chip"
                    href={chipHref(sp, { category: c.slug, q: undefined, page: undefined })}
                  >
                    {c.name}
                  </Link>
                ))}
              </span>
            </div>
          </div>

          <p className="rescue-foot">
            也可以
            <Link href="/about#takedown" style={{ color: "var(--green-700)" }}>
              告诉我们你缺什么
            </Link>
            ——没人收录的信息，我们会补。
          </p>
        </div>
      )}

      {totalPages > 1 && (
        <div className="filters" style={{ marginTop: 24 }}>
          {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
            <Link
              key={p}
              className="chip"
              data-on={p === page}
              href={chipHref(sp, { page: String(p) })}
            >
              {p}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
