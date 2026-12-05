import { CATEGORIES, CATEGORY_SLUGS, CAMPUSES } from "@nicheknow/shared";
import { MOCK_ITEMS } from "@nicheknow/shared/mock";

export interface CategoryCount {
  slug: string;
  name: string;
  count: number;
}

export interface CampusCount {
  slug: string;
  count: number;
}

export interface StatsData {
  generatedAt: string;
  totals: {
    items: number;
    events: number;
    notices: number;
    guides: number;
    sources: number;
    sourcesActive: number;
    sourcesWithItems: number;
  };
  thisWeek: { newItems: number; upcomingEvents: number };
  byCategory: CategoryCount[];
  lastIngest: { at: string; label: string };
  campus: CampusCount[];
  demo?: boolean;
}

interface RawStats {
  generated_at?: string;
  totals?: Record<string, number>;
  this_week?: Record<string, number>;
  by_category?: { slug?: string; name?: string; count?: number }[];
  campus?: { slug?: string; count?: number }[];
  last_ingest?: { at?: string; label?: string };
}

const SOURCE_COUNT = 3;
const GUIDE_COUNT = 5;

function campusName(slug: string): string {
  return CAMPUSES.find((c) => c.slug === slug)?.name ?? slug;
}

export function normalizeStats(raw: RawStats): StatsData {
  const totals = raw.totals ?? {};
  const week = raw.this_week ?? {};
  return {
    generatedAt: raw.generated_at ?? new Date().toISOString(),
    totals: {
      items: Number(totals.items ?? 0),
      events: Number(totals.events ?? 0),
      notices: Number(totals.notices ?? 0),
      guides: Number(totals.guides ?? 0),
      sources: Number(totals.sources ?? 0),
      sourcesActive: Number(totals.sources_active ?? 0),
      sourcesWithItems: Number(totals.sources_with_items ?? 0),
    },
    thisWeek: {
      newItems: Number(week.new_items ?? 0),
      upcomingEvents: Number(week.upcoming_events ?? 0),
    },
    byCategory: (raw.by_category ?? []).map((row) => ({
      slug: String(row.slug ?? ""),
      name: String(row.name ?? row.slug ?? ""),
      count: Number(row.count ?? 0),
    })),
    campus: (raw.campus ?? []).map((row) => ({
      slug: String(row.slug ?? ""),
      count: Number(row.count ?? 0),
    })),
    lastIngest: {
      at: String(raw.last_ingest?.at ?? ""),
      label: String(raw.last_ingest?.label ?? "暂无更新记录"),
    },
  };
}

/** 演示回落：用同一套 mock 数据现算，数字虽小但结构一致。 */
export function demoStats(): StatsData {
  const items = MOCK_ITEMS.filter((i) => i.status === "published");
  const events = items.filter((i) => i.kind === "event");
  const counts = new Map<string, number>();
  for (const item of items) counts.set(item.category, (counts.get(item.category) ?? 0) + 1);

  const campusCounts = new Map<string, number>();
  for (const item of items) {
    const key = item.campus ?? "unknown";
    campusCounts.set(key, (campusCounts.get(key) ?? 0) + 1);
  }

  return {
    generatedAt: new Date().toISOString(),
    totals: {
      items: items.length,
      events: events.length,
      notices: items.length - events.length,
      guides: GUIDE_COUNT,
      sources: SOURCE_COUNT,
      sourcesActive: SOURCE_COUNT,
      sourcesWithItems: SOURCE_COUNT,
    },
    thisWeek: { newItems: items.length, upcomingEvents: events.length },
    byCategory: [...counts.entries()]
      .map(([slug, count]) => ({
        slug,
        name: CATEGORIES.find((c) => c.slug === slug)?.name ?? CATEGORY_SLUGS.find((s) => s === slug) ?? slug,
        count,
      }))
      .sort((a, b) => b.count - a.count),
    campus: [...campusCounts.entries()]
      .map(([slug, count]) => ({ slug, count }))
      .sort((a, b) => b.count - a.count),
    lastIngest: { at: "", label: "演示数据" },
    demo: true,
  };
}

export function campusLabel(slug: string): string {
  return slug === "unknown" ? "未标注校区" : campusName(slug);
}

export async function getStats(): Promise<StatsData> {
  const base = process.env.NEXT_PUBLIC_API_BASE ?? "";
  try {
    const response = await fetch(`${base}/v1/stats`, {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
    });
    if (!response.ok) throw new Error(String(response.status));
    return normalizeStats((await response.json()) as RawStats);
  } catch {
    return demoStats();
  }
}
