/**
 * 前后端共享的领域模型与常量。
 * 约定：分类固定 12 个（活动 5 + 通知 7），不含留学；改动需先改 PRD。
 */

export type CategoryKind = "event" | "notice";

export type CategorySlug =
  | "arts"
  | "recruitment"
  | "lectures"
  | "skills"
  | "careers"
  | "campus"
  | "research"
  | "departments"
  | "life"
  | "academics"
  | "scholarships"
  | "services";

export interface Category {
  slug: CategorySlug;
  name: string;
  kind: CategoryKind;
  desc: string;
  /** 分类强调色，均来自校徽绿/金色板 */
  color: string;
}

export const CATEGORIES: readonly Category[] = [
  { slug: "arts", name: "文体活动", kind: "event", desc: "晚会、比赛、演出、展览", color: "#0B5D3B" },
  { slug: "recruitment", name: "社团招新", kind: "event", desc: "社团、学生组织、志愿服务", color: "#127A4B" },
  { slug: "lectures", name: "讲座论坛", kind: "event", desc: "学术讲座、人文沙龙、论坛", color: "#0F6B45" },
  { slug: "skills", name: "学习培训", kind: "event", desc: "工作坊、技能培训、朋辈辅导", color: "#2E8B57" },
  { slug: "careers", name: "就业实习", kind: "event", desc: "宣讲会、双选会、实习内推", color: "#1F7A5C" },
  { slug: "campus", name: "校园通知", kind: "notice", desc: "校务、后勤、安全、放假安排", color: "#3F7D5A" },
  { slug: "research", name: "科研学术", kind: "notice", desc: "项目申报、基金、成果与答辩", color: "#0B5D3B" },
  { slug: "departments", name: "院系动态", kind: "notice", desc: "各学院通知、教学安排", color: "#127A4B" },
  { slug: "life", name: "生活服务", kind: "notice", desc: "食堂、宿舍、校车、一卡通", color: "#2E8B57" },
  { slug: "academics", name: "学业教务", kind: "notice", desc: "选课、考试、成绩、学籍", color: "#0F6B45" },
  { slug: "scholarships", name: "奖助学金", kind: "notice", desc: "奖学金、助学金、助学贷款", color: "#B8860B" },
  { slug: "services", name: "办事指南", kind: "notice", desc: "证明开具、场馆预约、流程指引", color: "#3F7D5A" },
] as const;

export type CampusSlug =
  | "sipailou"
  | "jiulonghu"
  | "dingjiaqiao"
  | "wuxi"
  | "suzhou"
  | "online"
  | "other";

export const CAMPUSES: readonly { slug: CampusSlug; name: string }[] = [
  { slug: "sipailou", name: "四牌楼" },
  { slug: "jiulonghu", name: "九龙湖" },
  { slug: "dingjiaqiao", name: "丁家桥" },
  { slug: "wuxi", name: "无锡" },
  { slug: "suzhou", name: "苏州" },
  { slug: "online", name: "线上" },
  { slug: "other", name: "其他" },
] as const;

export type ItemKind = "event" | "notice";

export interface Item {
  id: string;
  title: string;
  kind: ItemKind;
  category: CategorySlug;
  summary: string;
  organizer: string;
  venue: string;
  campus: CampusSlug;
  /** ISO 8601，UTC 存储，展示时转 Asia/Shanghai */
  startsAt?: string;
  endsAt?: string;
  publishedAt: string;
  needSignup: boolean;
  signupUrl?: string;
  sourceName: string;
  sourceUrl: string;
  /** 来源 id（对应 /sources/[id]）；演示数据可能为空 */
  sourceId?: string;
  isOfficial: boolean;
  tags: string[];
}

export interface SearchIntent {
  category?: string | null;
  categoryName?: string;
  campus?: string | null;
  campusName?: string;
  needSignup?: boolean | null;
}

export interface SearchResult {
  items: Item[];
  total: number;
  page: number;
  pageSize: number;
  tookMs: number;
  /** 命中词（含同义扩展），用于详情页/列表高亮 */
  terms?: string[];
  intent?: SearchIntent;
  /** 零结果时的“你是不是想找” */
  suggestion?: string | null;
  guides?: GuideHit[];
}

export interface GuideHit {
  id: string;
  slug: string;
  title: string;
  dept?: string;
  category?: string;
  campus?: string;
  summary?: string;
  categoryName?: string;
  campusName?: string;
}

export const SITE_NAME = "泥车知道";
export const SITE_DOMAIN = "nicheknow.cn";
export const SITE_TAGLINE = "东南大学校园信息聚合";

/** 零结果时给用户的「换个说法试试」——挑的是真有人搜、且站内确有内容的词。 */
export const HOT_SEARCHES: readonly string[] = [
  "讲座",
  "奖学金",
  "校车",
  "选课",
  "图书馆",
  "宿舍报修",
  "成绩单",
  "志愿者",
] as const;

export function categoryBySlug(slug: string): Category | undefined {
  return CATEGORIES.find((c) => c.slug === slug);
}

export function campusName(slug: CampusSlug): string {
  return CAMPUSES.find((c) => c.slug === slug)?.name ?? "其他";
}

/** 以东八区展示日期：2026-12-03 → 12月3日 */
export function formatDate(iso?: string): string {
  if (!iso) return "时间待定";
  const d = new Date(iso);
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "long",
    day: "numeric",
  }).format(d);
}

export function formatDateTime(iso?: string): string {
  if (!iso) return "时间待定";
  const d = new Date(iso);
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);
}

/**
 * 条目是否已经结束。
 * 只有带 startsAt 的活动才判过期；通知类没有开始时间，永远不算「已结束」。
 * 无时区的 ISO 串按 +08:00 解释（与全站时间口径一致）。
 */
export function isPast(startsAt: string | null | undefined, now: Date = new Date()): boolean {
  if (!startsAt) return false;
  const text = startsAt.includes("T") || startsAt.includes(" ") ? startsAt : `${startsAt}T00:00:00+08:00`;
  const normalized = /[+-]\d{2}:?\d{2}$|Z$/.test(text) ? text : `${text}+08:00`;
  const at = new Date(normalized);
  return Number.isFinite(at.getTime()) && at.getTime() < now.getTime();
}

/** 相对时间：刚刚 / N 分钟前 / N 小时前 / N 天前；超过 14 天给日期。 */
export function relativeTime(value: string | null | undefined, now: Date = new Date()): string {
  if (!value) return "";
  const text = /[+-]\d{2}:?\d{2}$|Z$/.test(value) ? value : `${value}+08:00`;
  const at = new Date(text);
  if (!Number.isFinite(at.getTime())) return "";
  const diff = now.getTime() - at.getTime();
  if (diff < 0) return "刚刚";
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return "刚刚";
  if (minutes < 60) return `${minutes} 分钟前`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} 小时前`;
  const days = Math.floor(hours / 24);
  if (days <= 14) return `${days} 天前`;
  return formatDate(value);
}

/**
 * 距开始还有多久（只对有时间的事件有意义）：
 * 已结束返回空串，避免“已结束”与“还有 -2 天”两种说法同时出现。
 */
export function distanceToStart(value: string | null | undefined, now: Date = new Date()): string {
  if (!value) return "";
  const iso = /(Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}+08:00`;
  const start = new Date(iso);
  if (Number.isNaN(start.getTime())) return "";
  const diff = start.getTime() - now.getTime();
  if (diff <= 0) return "";
  const days = Math.floor(diff / 86_400_000);
  if (days >= 1) return `${days} 天后`;
  const hours = Math.floor(diff / 3_600_000);
  if (hours >= 1) return `${hours} 小时后`;
  return "马上开始";
}

/** 距开始还有几天（向上取整，今天的活动返回 0）；无时间或已结束返回 null。 */
export function daysUntil(value: string | null | undefined, now: Date = new Date()): number | null {
  if (!value) return null;
  const iso = /(Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}+08:00`;
  const start = new Date(iso);
  if (Number.isNaN(start.getTime())) return null;
  const diff = start.getTime() - now.getTime();
  if (diff <= 0) return null;
  return Math.ceil(diff / 86_400_000) - 1 < 0 ? 0 : Math.floor(diff / 86_400_000);
}
