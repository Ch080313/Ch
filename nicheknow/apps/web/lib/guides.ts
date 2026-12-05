import type { CampusSlug, CategorySlug } from "@nicheknow/shared";
import { MOCK_ITEMS } from "@nicheknow/shared/mock";
import { normalizeItem, type RelatedEntry } from "./api";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
const TIMEOUT_MS = 1500;

export interface FaqItem {
  q: string;
  a: string;
}

export interface Guide {
  id: string;
  slug: string;
  title: string;
  dept: string;
  category: CategorySlug;
  categoryName: string;
  campus: CampusSlug;
  campusName: string;
  venue: string;
  hours: string;
  phone: string;
  duration: string;
  durationMinutes?: number | null;
  fee: string;
  materials: string[];
  steps: string[];
  keywords: string[];
  faq?: FaqItem[];
  url: string | null;
  summary: string;
  updatedAt: string;
}

export interface GuideList {
  items: Guide[];
  total: number;
  page: number;
  pageSize: number;
  query: string;
}

export interface GuideQuery {
  q?: string;
  sort?: "recent" | "fast";
  category?: string;
  campus?: string;
  page?: number;
  pageSize?: number;
}

type Raw = Record<string, unknown>;

const str = (value: unknown, fallback = ""): string =>
  typeof value === "string" ? value : fallback;

const lines = (value: unknown): string[] => {
  if (Array.isArray(value)) return value.map((v) => String(v));
  if (typeof value === "string") {
    return value
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);
  }
  return [];
};

/** 后端 snake_case → 前端 camelCase；摘要缺失时由页面自行拼接 */
export function normalizeGuide(raw: Raw): Guide {
  return {
    id: str(raw.id),
    slug: str(raw.slug),
    title: str(raw.title),
    dept: str(raw.dept),
    category: str(raw.category) as CategorySlug,
    categoryName: str(raw.category_name ?? raw.categoryName),
    campus: (str(raw.campus, "other") || "other") as CampusSlug,
    campusName: str(raw.campus_name ?? raw.campusName),
    venue: str(raw.venue),
    hours: str(raw.hours),
    phone: str(raw.phone),
    duration: str(raw.duration),
    durationMinutes:
      typeof raw.duration_minutes === "number"
        ? (raw.duration_minutes as number)
        : typeof raw.durationMinutes === "number"
          ? (raw.durationMinutes as number)
          : null,
    fee: str(raw.fee),
    materials: lines(raw.materials),
    steps: lines(raw.steps),
    faq: Array.isArray(raw.faq)
      ? (raw.faq as Array<Record<string, unknown>>).map((f) => ({ q: str(f.q), a: str(f.a) })).filter((f) => f.q && f.a)
      : [],
    keywords: Array.isArray(raw.keywords) ? raw.keywords.map(String) : str(raw.keywords).split(/\s+/).filter(Boolean),
    url: (raw.url ?? null) as string | null,
    summary: str(raw.summary),
    updatedAt: str(raw.updated_at ?? raw.updatedAt),
  };
}

/** 演示回落：后端不可用时也能看页面结构（内容为示例，非官方） */
const MOCK: Guide[] = [
  {
    id: "guide-demo-1",
    slug: "student-card-reissue",
    title: "学生证补办",
    dept: "学生工作部（处）学生事务中心",
    category: "life",
    categoryName: "生活",
    campus: "jiulonghu",
    campusName: "九龙湖",
    venue: "大学生活动中心 1 楼服务大厅 3 号窗口",
    hours: "工作日 9:00–11:30、13:30–17:00",
    phone: "025-5209-0000",
    duration: "3 个工作日",
    fee: "工本费 10 元",
    materials: ["一英寸免冠照片 1 张", "校园卡或身份证"],
    steps: ["先在「一站式」大厅取号", "填写《学生证补办申请表》", "窗口核验后缴费", "3 个工作日后凭回执领取"],
    keywords: ["学生证", "补办", "丢证"],
    url: null,
    summary: "3 个工作日 · 工本费 10 元 ｜ 大学生活动中心 1 楼服务大厅 3 号窗口",
    updatedAt: "2026-11-20",
  },
  {
    id: "guide-demo-2",
    slug: "dorm-repair",
    title: "宿舍报修",
    dept: "后勤管理处 维修中心",
    category: "life",
    categoryName: "生活",
    campus: "jiulonghu",
    campusName: "九龙湖",
    venue: "线上报修（宿舍楼下二维码）",
    hours: "全天可提交，维修 24 小时内响应",
    phone: "025-5209-1111",
    duration: "1–2 个工作日",
    fee: "免费（人为损坏另计）",
    materials: ["宿舍号与故障照片"],
    steps: ["扫码进入报修页面", "选择故障类型并上传照片", "等待维修师傅电话联系", "修好后在页面确认"],
    keywords: ["报修", "宿舍", "维修"],
    url: null,
    summary: "1–2 个工作日 · 免费（人为损坏另计） ｜ 线上报修（宿舍楼下二维码）",
    updatedAt: "2026-11-22",
  },
  {
    id: "guide-demo-3",
    slug: "transcript-certificate",
    title: "成绩单与在读证明打印",
    dept: "教务处 学籍管理科",
    category: "academics",
    categoryName: "学业",
    campus: "sipailou",
    campusName: "四牌楼",
    venue: "教务处一楼自助打印机",
    hours: "工作日 8:30–17:00",
    phone: "025-8379-0000",
    duration: "当场取",
    fee: "中文 5 元/份，英文 10 元/份",
    materials: ["校园卡"],
    steps: ["校园卡刷卡登录自助机", "选择「成绩单」或「在读证明」", "确认份数并扫码支付", "取走打印件"],
    keywords: ["成绩单", "在读证明", "打印"],
    url: null,
    summary: "当场取 · 中文 5 元/份，英文 10 元/份 ｜ 教务处一楼自助打印机",
    updatedAt: "2026-11-25",
  },
];

function mockList(query: GuideQuery = {}): GuideList {
  const page = query.page ?? 1;
  const pageSize = query.pageSize ?? 20;
  const needle = (query.q ?? "").trim();
  let rows = MOCK;
  if (query.category) rows = rows.filter((g) => g.category === query.category);
  if (query.campus) rows = rows.filter((g) => g.campus === query.campus);
  if (needle) {
    rows = rows.filter((g) =>
      [g.title, g.dept, g.venue, g.keywords.join(" "), g.materials.join(" "), g.steps.join(" ")]
        .join(" ")
        .includes(needle),
    );
  }
  const start = (page - 1) * pageSize;
  return {
    items: rows.slice(start, start + pageSize),
    total: rows.length,
    page,
    pageSize,
    query: needle,
  };
}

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

export async function getGuides(query: GuideQuery = {}): Promise<GuideList> {
  const qs = new URLSearchParams();
  if (query.q?.trim()) qs.set("q", query.q.trim());
  if (query.category) qs.set("category", query.category);
  if (query.campus) qs.set("campus", query.campus);
  if (query.sort && query.sort !== "recent") qs.set("sort", query.sort);
  qs.set("page", String(query.page ?? 1));
  qs.set("page_size", String(query.pageSize ?? 20));
  const raw = await safeGet<Raw | null>(`/v1/guides?${qs.toString()}`, () => null);
  if (!raw) return mockList(query);
  const items = Array.isArray(raw.items) ? (raw.items as Raw[]).map(normalizeGuide) : [];
  return {
    items,
    total: Number(raw.total ?? items.length),
    page: Number(raw.page ?? 1),
    pageSize: Number(raw.page_size ?? raw.pageSize ?? 20),
    query: str(raw.query),
  };
}

export async function getGuide(slug: string): Promise<Guide | undefined> {
  const raw = await safeGet<Raw | null>(`/v1/guides/${encodeURIComponent(slug)}`, () => null);
  if (raw) return normalizeGuide(raw);
  return MOCK.find((g) => g.slug === slug);
}

/** 指南详情页的「相关通知与活动」：后端不可用时用同分类的演示条目兜底 */
export async function getRelatedItemsForGuide(slug: string, limit = 4): Promise<RelatedEntry[]> {
  const raw = await safeGet<Raw[] | null>(`/v1/guides/${encodeURIComponent(slug)}/related?limit=${limit}`, () => null);
  if (raw && Array.isArray(raw)) {
    return raw.map((row) => ({ ...normalizeItem(row), reason: str(row.reason) }));
  }
  const guide = MOCK.find((g) => g.slug === slug);
  if (!guide) return [];
  return MOCK_ITEMS.filter((item) => item.category === guide.category)
    .slice(0, limit)
    .map((item) => ({ ...item, reason: "同类目" }));
}
export interface GuideSibling extends Guide {
  reason?: string;
}

export async function getSiblings(slug: string, limit = 3): Promise<GuideSibling[]> {
  const raw = await safeGet<Raw[] | null>(
    `/v1/guides/${encodeURIComponent(slug)}/siblings?limit=${limit}`,
  );
  if (!Array.isArray(raw)) {
    // 演示：同部门优先，其次同类目
    const target = MOCK.find((g) => g.slug === slug);
    if (!target) return [];
    return MOCK.filter((g) => g.slug !== slug && (g.dept === target.dept || g.category === target.category))
      .slice(0, limit)
      .map((g) => ({ ...g, reason: g.dept === target.dept ? "同部门" : "同类目" }));
  }
  return raw.map((row) => ({ ...normalizeGuide(row), reason: str(row.reason) }));
}
export interface DeptFacet {
  dept: string;
  count: number;
}

export async function getDepts(): Promise<DeptFacet[]> {
  const raw = await safeGet<Raw[] | null>("/v1/guides/depts");
  if (!Array.isArray(raw)) {
    // 演示：从本地 MOCK 数一遍
    const counts = new Map<string, number>();
    MOCK.forEach((g) => {
      if (g.dept) counts.set(g.dept, (counts.get(g.dept) ?? 0) + 1);
    });
    return [...counts.entries()]
      .map(([dept, count]) => ({ dept, count }))
      .sort((a, b) => b.count - a.count || a.dept.localeCompare(b.dept, "zh"));
  }
  return raw.map((row) => ({ dept: str(row.dept), count: Number(row.count) || 0 }));
}
