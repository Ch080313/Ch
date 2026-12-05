import { MOCK_ITEMS } from "@nicheknow/shared/mock";
import type {
  CampusSlug,
  CategorySlug,
  Item,
  SearchResult,
} from "@nicheknow/shared";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
const TIMEOUT_MS = 1200;

/** 统一的后端访问：API 不可用时回落到本地演示数据，保证骨架可独立运行 */
async function safeGet<T>(path: string, fallback: () => T): Promise<T> {
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: { accept: "application/json" },
    });
    if (!res.ok) return fallback();
    return (await res.json()) as T;
  } catch {
    return fallback();
  }
}

export interface ListQuery {
  category?: CategorySlug;
  campus?: CampusSlug;
  needSignup?: boolean;
  signup?: "yes" | "no";
  page?: number;
  pageSize?: number;
  /** 相关度（默认）/ 最新发布 / 即将开始 */
  sort?: "relevance" | "latest" | "upcoming";
  /** 来源 id，例如 seu_jwc */
  source?: string;
  /** 只看最近 N 天发布/开始的内容（1–90） */
  since?: number;
}

type RawRecord = Record<string, unknown>;

const asNumber = (value: unknown, fallback = 0): number => {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
};

const asString = (value: unknown, fallback = ""): string =>
  typeof value === "string" ? value : fallback;

/** 后端字段是 snake_case，前端统一用 camelCase：在边界处一次转换 */
export function normalizeItem(raw: RawRecord): Item {
  return {
    id: asString(raw.id),
    title: asString(raw.title),
    kind: (raw.kind === "notice" ? "notice" : "event") as Item["kind"],
    category: asString(raw.category) as CategorySlug,
    summary: asString(raw.summary),
    organizer: asString(raw.organizer),
    venue: asString(raw.venue),
    campus: (asString(raw.campus, "other") || "other") as CampusSlug,
    startsAt: (raw.starts_at ?? raw.startsAt ?? null) as string | null,
    endsAt: (raw.ends_at ?? raw.endsAt ?? null) as string | null,
    publishedAt: asString(raw.published_at ?? raw.publishedAt),
    needSignup: Boolean(raw.need_signup ?? raw.needSignup),
    signupUrl: (raw.signup_url ?? raw.signupUrl ?? null) as string | null,
    sourceName: asString(raw.source_name ?? raw.sourceName),
    sourceId: asString(raw.source_id ?? raw.sourceId),
    sourceUrl: asString(raw.source_url ?? raw.sourceUrl),
    isOfficial: Boolean(raw.is_official ?? raw.isOfficial ?? true),
    tags: Array.isArray(raw.tags) ? (raw.tags as string[]) : [],
  };
}

function normalizeResult(raw: RawRecord): SearchResult {
  const items = Array.isArray(raw.items) ? (raw.items as RawRecord[]).map(normalizeItem) : [];
  return {
    items,
    total: Number(raw.total ?? items.length),
    page: Number(raw.page ?? 1),
    pageSize: Number(raw.page_size ?? raw.pageSize ?? 10),
    tookMs: Number(raw.took_ms ?? raw.tookMs ?? 0),
    terms: Array.isArray(raw.terms) ? (raw.terms as string[]) : [],
    suggestion: (raw.suggestion ?? null) as string | null,
    intent: raw.intent
      ? (() => {
          const it = raw.intent as Record<string, unknown>;
          return {
            category: (it.category as string | null) ?? null,
            categoryName: String(it.category_name ?? ""),
            campus: (it.campus as string | null) ?? null,
            campusName: String(it.campus_name ?? ""),
            needSignup:
              it.need_signup === true ? true : it.need_signup === false ? false : null,
          };
        })()
      : undefined,
    guides: Array.isArray(raw.guides)
      ? (raw.guides as RawRecord[]).map((g) => ({
          id: String(g.id ?? ""),
          slug: String(g.slug ?? ""),
          title: String(g.title ?? ""),
          dept: String(g.dept ?? ""),
          category: String(g.category ?? ""),
          campus: String(g.campus ?? ""),
          summary: String(g.summary ?? ""),
          categoryName: String(g.category_name ?? g.categoryName ?? ""),
          campusName: String(g.campus_name ?? g.campusName ?? ""),
        }))
      : [],
  };
}

function byRecency(a: Item, b: Item): number {
  const ta = a.startsAt ?? a.publishedAt;
  const tb = b.startsAt ?? b.publishedAt;
  return tb.localeCompare(ta);
}

export function listMock(query: ListQuery = {}): SearchResult {
  const page = query.page ?? 1;
  const pageSize = query.pageSize ?? 10;

  let rows = [...MOCK_ITEMS].sort(byRecency);
  if (query.category) rows = rows.filter((i) => i.category === query.category);
  if (query.campus) rows = rows.filter((i) => i.campus === query.campus);
  if (query.signup === "yes") rows = rows.filter((i) => i.needSignup);
  else if (query.signup === "no") rows = rows.filter((i) => Boolean(i.startsAt) && !i.needSignup);
  if (query.source) {
    const name = SOURCE_NAME[query.source];
    rows = rows.filter((i) => i.sourceName === name);
  }

  const total = rows.length;
  const start = (page - 1) * pageSize;
  return {
    items: rows.slice(start, start + pageSize),
    total,
    page,
    pageSize,
    tookMs: 0,
  };
}

export async function getItems(query: ListQuery = {}): Promise<SearchResult> {
  const qs = new URLSearchParams();
  if (query.category) qs.set("category", query.category);
  if (query.campus) qs.set("campus", query.campus);
  if (query.signup) qs.set("signup", query.signup);
  else if (query.needSignup) qs.set("need_signup", "true");
  if (query.source) qs.set("source", query.source);
  if (query.since) qs.set("since_days", String(query.since));
  qs.set("page", String(query.page ?? 1));
  qs.set("page_size", String(query.pageSize ?? 10));
  const raw = await safeGet<RawRecord | null>(`/v1/items?${qs.toString()}`, () => null);
  return raw ? normalizeResult(raw) : listMock(query);
}

/** 骨架期的本地检索：标题 > 标签 > 摘要/主办方，返回简单相关性排序 */
export const SOURCE_NAME: Record<string, string> = {
  seu_jwc: "东南大学教务处",
  seu_lib: "东南大学图书馆",
  seu_arch: "东南大学建筑学院",
};

export function searchMock(q: string, query: ListQuery = {}): SearchResult {
  const base = listMock({ ...query, page: 1, pageSize: 100 });
  const needle = q.trim().toLowerCase();

  if (!needle) {
    const browsed = listMock({ ...query, page: 1, pageSize: 100 });
    let rows = browsed.items;
    if (query.sort === "upcoming") {
      rows = rows
        .filter((i) => Boolean(i.startsAt))
        .sort((a, b) => a.startsAt!.localeCompare(b.startsAt!));
    } else if (query.sort === "latest") {
      rows = [...rows].sort(byRecency);
    }
    const page = query.page ?? 1;
    const pageSize = query.pageSize ?? 10;
    return {
      ...browsed,
      items: rows.slice((page - 1) * pageSize, page * pageSize),
      total: rows.length,
      page,
      pageSize,
      tookMs: 0,
    };
  }

  const scored = base.items
    .map((item) => {
      const title = item.title.toLowerCase();
      const tags = item.tags.join(" ").toLowerCase();
      const body = `${item.summary} ${item.organizer} ${item.venue}`.toLowerCase();
      let score = 0;
      if (title.includes(needle)) score += 6;
      if (title.startsWith(needle)) score += 2;
      if (tags.includes(needle)) score += 3;
      if (body.includes(needle)) score += 1;
      // 拆词兜底：中文按字命中，英文按空格
      for (const token of needle.split(/\s+/).filter(Boolean)) {
        if (title.includes(token)) score += 1;
      }
      return { item, score };
    })
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score || byRecency(a.item, b.item))
    .filter((x) => (query.sort === "upcoming" ? Boolean(x.item.startsAt) : true))
    .sort((a, b) => {
      if (query.sort === "latest") return byRecency(a.item, b.item);
      if (query.sort === "upcoming") return a.item.startsAt!.localeCompare(b.item.startsAt!);
      return 0;
    });

  const page = query.page ?? 1;
  const pageSize = query.pageSize ?? 10;
  const start = (page - 1) * pageSize;

  return {
    items: scored.slice(start, start + pageSize).map((x) => x.item),
    total: scored.length,
    page,
    pageSize,
    tookMs: 0,
  };
}

export async function search(q: string, query: ListQuery = {}): Promise<SearchResult> {
  const qs = new URLSearchParams();
  if (q.trim()) qs.set("q", q.trim());
  if (query.category) qs.set("category", query.category);
  if (query.campus) qs.set("campus", query.campus);
  if (query.signup) qs.set("signup", query.signup);
  else if (query.needSignup) qs.set("need_signup", "true");
  if (query.source) qs.set("source", query.source);
  if (query.sort && query.sort !== "relevance") qs.set("sort", query.sort);
  qs.set("page", String(query.page ?? 1));
  qs.set("page_size", String(query.pageSize ?? 10));
  const raw = await safeGet<RawRecord | null>(`/v1/search?${qs.toString()}`, () => null);
  return raw ? normalizeResult(raw) : searchMock(q, query);
}

export async function getItem(id: string): Promise<Item | undefined> {
  const raw = await safeGet<RawRecord | null>(`/v1/items/${id}`, () => null);
  if (raw) return normalizeItem(raw);
  return MOCK_ITEMS.find((i) => i.id === id);
}

export interface CategoryCard {
  slug: string;
  count: number;
  newThisWeek: number;
}

/**
 * 分类的数量卡：总数 + 本周新增。
 * 后端不可用时按本地演示数据现算（7 天窗口与后端一致），保证分类页角标不会突然消失。
 */
export async function getCategoryCards(): Promise<CategoryCard[]> {
  const raw = await safeGet<RawRecord[] | null>(`/v1/categories`, () => null);
  if (raw && Array.isArray(raw)) {
    return raw.map((row) => ({
      slug: asString(row.slug),
      count: asNumber(row.count),
      newThisWeek: asNumber(row.new_this_week ?? row.newThisWeek),
    }));
  }
  const since = new Date(Date.now() - 7 * 24 * 60 * 60 * 1000).toISOString();
  const cards = new Map<string, CategoryCard>();
  for (const item of MOCK_ITEMS) {
    const card = cards.get(item.category) ?? { slug: item.category, count: 0, newThisWeek: 0 };
    card.count += 1;
    if ((item.publishedAt ?? "") >= since) card.newThisWeek += 1;
    cards.set(item.category, card);
  }
  return [...cards.values()];
}

export async function getCategoryCounts(): Promise<Record<string, number>> {
  const counts: Record<string, number> = {};
  for (const item of MOCK_ITEMS) {
    counts[item.category] = (counts[item.category] ?? 0) + 1;
  }
  return counts;
}

/** 带推荐理由的条目（理由由后端给：同类目 / 同标签 · xx / 同校区） */
export type RelatedEntry = Item & { reason?: string };

export interface RelatedGuideLink {
  slug: string;
  title: string;
  categoryName: string;
  summary: string;
  reason: string;
}

/** 相关条目：后端不可用时用本地演示数据按「同类目」兜底，避免详情页空着 */
export async function getRelatedItems(id: string, limit = 4): Promise<RelatedEntry[]> {
  const raw = await safeGet<RawRecord[] | null>(`/v1/items/${encodeURIComponent(id)}/related?limit=${limit}`, () => null);
  if (raw && Array.isArray(raw)) {
    return raw.map((row) => ({ ...normalizeItem(row), reason: asString(row.reason) }));
  }
  const target = MOCK_ITEMS.find((item) => item.id === id);
  if (!target) return [];
  return MOCK_ITEMS.filter((item) => item.id !== id && item.category === target.category)
    .slice(0, limit)
    .map((item) => ({ ...item, reason: "同类目" }));
}

/** 条目详情页的「相关办事指南」：后端不可用时不强行编造，返回空数组 */
export async function getNearbyItems(id: string, limit = 3): Promise<RelatedEntry[]> {
  const raw = await safeGet<RawRecord[] | null>(`/v1/items/${encodeURIComponent(id)}/nearby?limit=${limit}`);
  if (!Array.isArray(raw)) {
    // 演示模式：同校区、未开始的活动优先，其次同校区最新通知
    const campus = MOCK_ITEMS.find((i) => i.id === id)?.campus;
    if (!campus) return [];
    const now = Date.now();
    return MOCK_ITEMS.filter((i) => i.id !== id && i.campus === campus)
      .sort((a, b) => {
        const left = a.startsAt ? Date.parse(a.startsAt) : 0;
        const right = b.startsAt ? Date.parse(b.startsAt) : 0;
        const leftUp = left > now;
        const rightUp = right > now;
        if (leftUp !== rightUp) return leftUp ? -1 : 1;
        if (leftUp) return left - right;
        return Date.parse(b.publishedAt) - Date.parse(a.publishedAt);
      })
      .slice(0, limit)
      .map((i) => normalizeItem(i as unknown as RawRecord) as unknown as RelatedEntry);
  }
  return raw.map((row) => normalizeItem(row) as unknown as RelatedEntry);
}

export async function getRelatedGuides(id: string, limit = 3): Promise<RelatedGuideLink[]> {
  const raw = await safeGet<RawRecord[] | null>(
    `/v1/items/${encodeURIComponent(id)}/guides?limit=${limit}`,
    () => null,
  );
  if (!raw || !Array.isArray(raw)) return [];
  return raw.map((row) => ({
    slug: asString(row.slug),
    title: asString(row.title),
    categoryName: asString(row.category_name ?? row.categoryName),
    summary: asString(row.summary),
    reason: asString(row.reason),
  }));
}
