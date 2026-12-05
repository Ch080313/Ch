/**
 * 个人向数据的浏览器端封装：收藏 / 订阅 / 举报。
 *
 * 策略是「本地优先」：localStorage 立即生效，接口可用时再与后端对齐。
 * 这样没有后端（纯静态预览、`next dev` 未启动 API）时交互依然完整，
 * 有后端时数据落库、跨刷新保留。
 */
import { MOCK_ITEMS } from "@nicheknow/shared/mock";
import { CAMPUSES, CATEGORIES } from "@nicheknow/shared";
import type { CampusSlug, CategorySlug, Item } from "@nicheknow/shared";
import { normalizeItem } from "./api";
import { getClientId } from "./client-id";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
const TIMEOUT_MS = 1500;

const FAV_KEY = "nk:fav";
const SUB_KEY = "nk:subs";
const REPORT_KEY = "nk:reports";

export type Frequency = "instant" | "daily" | "weekly";

export interface FavoriteView {
  item: Item;
  source: "server" | "local";
  favoritedAt?: string | null;
}

export interface SubscriptionView {
  id: string;
  category?: CategorySlug | null;
  campus?: CampusSlug | null;
  keyword?: string | null;
  frequency: Frequency;
  title: string;
  createdAt?: string | null;
}

export interface ReportView {
  id: string;
  itemId: string;
  reason: string;
  status: string;
  detail: string;
  createdAt?: string | null;
}

function readLocal<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function writeLocal(key: string, value: unknown): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* 隐私模式下写失败：内存态仍可用 */
  }
}

async function api<T>(path: string, init: RequestInit = {}): Promise<T | null> {
  const clientId = getClientId();
  if (!clientId) return null;
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: {
        accept: "application/json",
        "content-type": "application/json",
        "X-Client-Id": clientId,
        ...(init.headers ?? {}),
      },
    });
    if (!res.ok) return null;
    if (res.status === 204) return {} as T;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

function itemById(id: string): Item | undefined {
  return MOCK_ITEMS.find((item) => item.id === id);
}

// ---- 收藏 ----

export function localFavoriteIds(): string[] {
  return readLocal<string[]>(FAV_KEY, []);
}

export function isFavorite(id: string): boolean {
  return localFavoriteIds().includes(id);
}

export function localFavorites(): FavoriteView[] {
  return localFavoriteIds()
    .map((id) => itemById(id))
    .filter((item): item is Item => Boolean(item))
    .map((item) => ({ item, source: "local" as const }));
}

export async function loadFavorites(): Promise<FavoriteView[]> {
  const local = localFavorites();
  const raw = await api<{
    items?: { item?: Record<string, unknown>; favorited_at?: string | null }[];
  }>("/v1/me/favorites");
  const remote: FavoriteView[] = (raw?.items ?? [])
    .map((row) => {
      const item = row.item ? normalizeItem(row.item) : undefined;
      if (!item) return undefined;
      return {
        item,
        source: "server" as const,
        favoritedAt: row.favorited_at ? String(row.favorited_at) : null,
      };
    })
    .filter((row): row is FavoriteView => Boolean(row));

  // 后端有的以服务端为准；服务端不可用时退回本地
  if (remote.length > 0) {
    const ids = new Set(remote.map((f) => f.item.id));
    return [...remote, ...local.filter((f) => !ids.has(f.item.id))];
  }
  return local;
}

export async function toggleFavorite(item: Item, on: boolean): Promise<boolean> {
  const ids = new Set(localFavoriteIds());
  if (on) ids.add(item.id);
  else ids.delete(item.id);
  writeLocal(FAV_KEY, [...ids]);

  if (on) await api(`/v1/me/favorites/${encodeURIComponent(item.id)}`, { method: "PUT" });
  else await api(`/v1/me/favorites/${encodeURIComponent(item.id)}`, { method: "DELETE" });
  return on;
}

// ---- 订阅 ----

export function localSubscriptions(): SubscriptionView[] {
  return readLocal<SubscriptionView[]>(SUB_KEY, []);
}

export interface SubscriptionInput {
  category?: CategorySlug | null;
  campus?: CampusSlug | null;
  keyword?: string | null;
  frequency?: Frequency;
}

function subTitle(input: SubscriptionInput): string {
  const categoryName = input.category
    ? (CATEGORIES.find((c) => c.slug === input.category)?.name ?? input.category)
    : "";
  const campusName = input.campus
    ? (CAMPUSES.find((c) => c.slug === input.campus)?.name ?? input.campus)
    : "";
  return [categoryName, campusName, input.keyword].filter(Boolean).join(" · ") || "全部更新";
}

export async function loadSubscriptions(): Promise<SubscriptionView[]> {
  const raw = await api<{ items?: Record<string, unknown>[] }>("/v1/me/subscriptions");
  const remote = (raw?.items ?? []).map((row) => ({
    id: String(row.id),
    category: (row.category ?? null) as CategorySlug | null,
    campus: (row.campus ?? null) as CampusSlug | null,
    keyword: (row.keyword ?? null) as string | null,
    frequency: (row.frequency ?? "daily") as Frequency,
    title: String(row.title ?? ""),
    createdAt: (row.created_at ?? null) as string | null,
  }));
  const local = localSubscriptions();

  if (remote.length > 0) {
    const seen = new Set(remote.map((s) => s.title));
    return [...remote, ...local.filter((s) => !seen.has(s.title))];
  }
  return local;
}

export async function addSubscription(input: SubscriptionInput): Promise<SubscriptionView> {
  const payload: SubscriptionInput = { frequency: "daily", ...input };
  const created = await api<Record<string, unknown>>("/v1/me/subscriptions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  const view: SubscriptionView = created
    ? {
        id: String(created.id),
        category: (created.category ?? null) as CategorySlug | null,
        campus: (created.campus ?? null) as CampusSlug | null,
        keyword: (created.keyword ?? null) as string | null,
        frequency: (created.frequency ?? "daily") as Frequency,
        title: String(created.title ?? subTitle(payload)),
        createdAt: (created.created_at ?? null) as string | null,
      }
    : {
        id: `local-${Date.now().toString(36)}`,
        category: payload.category ?? null,
        campus: payload.campus ?? null,
        keyword: payload.keyword ?? null,
        frequency: payload.frequency ?? "daily",
        title: subTitle(payload),
        createdAt: new Date().toISOString(),
      };

  const list = localSubscriptions().filter((s) => s.title !== view.title);
  writeLocal(SUB_KEY, [view, ...list]);
  return view;
}

export async function removeSubscription(id: string): Promise<void> {
  writeLocal(SUB_KEY, localSubscriptions().filter((s) => s.id !== id));
  if (!id.startsWith("local-")) {
    await api(`/v1/me/subscriptions/${encodeURIComponent(id)}`, { method: "DELETE" });
  }
}

// ---- 举报 ----

export interface ReportInput {
  itemId: string;
  reason: "wrong" | "expired" | "duplicate" | "copyright" | "other";
  detail?: string;
  contact?: string;
}

export async function submitReport(input: ReportInput): Promise<ReportView> {
  const created = await api<Record<string, unknown>>("/v1/me/reports", {
    method: "POST",
    body: JSON.stringify({
      item_id: input.itemId,
      reason: input.reason,
      detail: input.detail ?? "",
      contact: input.contact || null,
    }),
  });
  const view: ReportView = {
    id: String(created?.id ?? `local-${Date.now().toString(36)}`),
    itemId: input.itemId,
    reason: input.reason,
    status: String(created?.status ?? "open"),
    detail: input.detail ?? "",
    createdAt: String(created?.created_at ?? new Date().toISOString()),
  };
  const list = readLocal<ReportView[]>(REPORT_KEY, []);
  writeLocal(REPORT_KEY, [view, ...list].slice(0, 50));
  return view;
}

export function localReports(): ReportView[] {
  return readLocal<ReportView[]>(REPORT_KEY, []);
}

// ---- 提醒与日历 ----

export interface NotificationView {
  id: string;
  title: string;
  body: string;
  status: string;
  occurDate: string;
  createdAt?: string | null;
}

function toNotification(row: Record<string, unknown>): NotificationView {
  return {
    id: String(row.id ?? ""),
    title: String(row.title ?? ""),
    body: String(row.body ?? ""),
    status: String(row.status ?? "pending"),
    occurDate: String(row.occur_date ?? row.occurDate ?? ""),
    createdAt: (row.created_at ?? row.createdAt ?? null) as string | null,
  };
}

export async function loadNotifications(): Promise<NotificationView[]> {
  const raw = await api<{ items?: Record<string, unknown>[] }>("/v1/me/notifications");
  return (raw?.items ?? []).map(toNotification);
}

export async function markNotificationRead(id: string): Promise<void> {
  await api(`/v1/me/notifications/${encodeURIComponent(id)}/read`, { method: "POST" });
}

export async function runReminders(): Promise<{ created: number; skipped: number } | null> {
  const raw = await api<Record<string, unknown>>("/v1/me/notifications/run", { method: "POST" });
  if (!raw) return null;
  return { created: Number(raw.created ?? 0), skipped: Number(raw.skipped ?? 0) };
}

/** 下载「我的订阅」日历（.ics）：需要带匿名标识，所以用 fetch 拿文本再落盘 */
export async function downloadFeedIcs(): Promise<boolean> {
  const clientId = getClientId();
  if (!clientId) return false;
  try {
    const res = await fetch(`${API_BASE}/v1/me/feed.ics`, {
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: { "X-Client-Id": clientId },
    });
    if (!res.ok) return false;
    const text = await res.text();
    const blob = new Blob([text], { type: "text/calendar;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "nicheknow.ics";
    link.click();
    URL.revokeObjectURL(url);
    return true;
  } catch {
    return false;
  }
}

// ---- 申诉（条目被隐藏/下线后的申辩） ----

const APPEAL_KEY = "nk:appeals";

export interface AppealView {
  id: string;
  itemId: string;
  itemTitle: string;
  reason: string;
  evidence: string;
  status: "pending" | "accepted" | "rejected" | string;
  resolutionNote: string;
  createdAt?: string | null;
  handledAt?: string | null;
}

function toAppeal(row: Record<string, unknown>): AppealView {
  return {
    id: String(row.id ?? ""),
    itemId: String(row.item_id ?? row.itemId ?? ""),
    itemTitle: String(row.item_title ?? row.itemTitle ?? ""),
    reason: String(row.reason ?? ""),
    evidence: String(row.evidence ?? ""),
    status: String(row.status ?? "pending"),
    resolutionNote: String(row.resolution_note ?? row.resolutionNote ?? ""),
    createdAt: (row.created_at ?? row.createdAt ?? null) as string | null,
    handledAt: (row.handled_at ?? row.handledAt ?? null) as string | null,
  };
}

export function localAppeals(): AppealView[] {
  return readLocal<AppealView[]>(APPEAL_KEY, []);
}

export async function loadAppeals(): Promise<AppealView[]> {
  const raw = await api<{ items?: Record<string, unknown>[] }>("/v1/me/appeals");
  const remote = (raw?.items ?? []).map(toAppeal);
  if (remote.length > 0) return remote;
  return localAppeals();
}

export interface AppealResult {
  ok: boolean;
  appeal?: AppealView;
  detail?: string;
}

/** 提交申诉：失败时把后端的中文原因透出来（理由太短、条目未下线等） */
export async function submitAppeal(
  itemId: string,
  reason: string,
  evidence = "",
): Promise<AppealResult> {
  const clientId = getClientId();
  if (!clientId) return { ok: false, detail: "浏览器未生成匿名标识，请刷新页面" };
  try {
    const res = await fetch(`${API_BASE}/v1/me/appeals`, {
      method: "POST",
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: {
        "content-type": "application/json",
        "X-Client-Id": clientId,
      },
      body: JSON.stringify({ item_id: itemId, reason, evidence }),
    });
    const payload = (await res.json().catch(() => ({}))) as Record<string, unknown>;
    if (!res.ok) {
      return { ok: false, detail: String(payload.detail ?? `提交失败（${res.status}）`) };
    }
    const view = toAppeal(payload);
    writeLocal(APPEAL_KEY, [view, ...localAppeals()].slice(0, 50));
    return { ok: true, appeal: view };
  } catch {
    // 后端不可用：本地记一条待同步，交互不中断
    const view: AppealView = {
      id: `local-${Date.now().toString(36)}`,
      itemId,
      itemTitle: itemById(itemId)?.title ?? itemId,
      reason,
      evidence,
      status: "pending",
      resolutionNote: "",
      createdAt: new Date().toISOString(),
      handledAt: null,
    };
    writeLocal(APPEAL_KEY, [view, ...localAppeals()].slice(0, 50));
    return { ok: true, appeal: view };
  }
}

// ---- 办事指南收藏（键与条目收藏分开，避免互相覆盖） ----

const GUIDE_FAV_KEY = "nk:guide-fav";
const PENDING_KEY = "nk:guide-fav-pending";

/** 与后端 MAX_GUIDE_FAVORITES 保持一致：超出时丢最旧的一条。 */
export const MAX_GUIDE_FAVORITES = 30;

// 服务端可能配置了别的上限（settings.guide_favorite_limit），拉到后以它为准
let serverLimit = MAX_GUIDE_FAVORITES;

export function guideFavoriteLimit(): number {
  return serverLimit;
}

export interface GuideFavoriteView {
  slug: string;
  title: string;
  dept: string;
  duration: string;
  favoritedAt?: string | null;
}

export function loadGuideFavorites(): GuideFavoriteView[] {
  return readLocal<GuideFavoriteView[]>(GUIDE_FAV_KEY, []);
}

export function localGuideFavorite(slug: string): boolean {
  return loadGuideFavorites().some((g) => g.slug === slug);
}

export function toggleGuideFavorite(guide: GuideFavoriteView): boolean {
  const list = loadGuideFavorites();
  const exists = list.some((g) => g.slug === guide.slug);
  const next = exists
    ? list.filter((g) => g.slug !== guide.slug)
    : [{ ...guide, favoritedAt: new Date().toISOString() }, ...list].slice(0, MAX_GUIDE_FAVORITES);
  writeLocal(GUIDE_FAV_KEY, next);
  return !exists;
}

function pending(): string[] {
  return readLocal<string[]>(PENDING_KEY, []).filter((s) => typeof s === "string" && s);
}

function markPending(slug: string, on: boolean): void {
  const list = pending().filter((s) => s !== slug);
  if (on) list.push(slug);
  writeLocal(PENDING_KEY, list.slice(0, MAX_GUIDE_FAVORITES));
}

export function pendingGuideFavorites(): number {
  return pending().length;
}

async function pushOne(slug: string, on: boolean): Promise<boolean> {
  try {
    const clientId = getClientId();
    const url = `${API_BASE}/v1/me/guide-favorites/${encodeURIComponent(slug)}`;
    const res = await fetch(url, {
      method: on ? "PUT" : "DELETE",
      headers: { "X-Client-Id": clientId },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function syncGuideFavorite(slug: string, guide: GuideFavoriteView, on: boolean): Promise<void> {
  const ok = await pushOne(slug, on);
  markPending(slug, !ok);
  void guide;
}

/** 重试所有待同步条目；返回仍失败的条数。 */
export async function flushGuideFavorites(): Promise<number> {
  const slugs = pending();
  let left = 0;
  for (const slug of slugs) {
    const on = localGuideFavorite(slug);
    const ok = await pushOne(slug, on);
    if (!ok) left += 1;
    else markPending(slug, false);
  }
  return left;
}

/**
 * 从服务端拉工具指南收藏并与本地合并。
 *
 * 合并规则：服务端为准（它有真实时间戳），本地只保留“服务端还没有”的条目
 * （刚点完、同步尚未成功）。返回 null 表示后端不可用，调用方继续用本地数据。
 */
export async function fetchGuideFavorites(): Promise<GuideFavoriteView[] | null> {
  try {
    const clientId = getClientId();
    const res = await fetch(`${API_BASE}/v1/me/guide-favorites`, {
      headers: { "X-Client-Id": clientId },
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!res.ok) return null;
    const payload = (await res.json()) as { items?: Record<string, unknown>[]; limit?: number };
    if (typeof payload.limit === "number" && payload.limit > 0) serverLimit = payload.limit;
    const rows = Array.isArray(payload.items) ? payload.items : [];
    const server: GuideFavoriteView[] = rows
      .map((row) => ({
        slug: String(row.slug ?? ""),
        title: String(row.title ?? ""),
        dept: String(row.dept ?? ""),
        duration: String(row.duration ?? ""),
        favoritedAt: row.favorited_at ? String(row.favorited_at) : null,
      }))
      .filter((g) => g.slug && g.title);

    const local = loadGuideFavorites();
    const merged = [
      ...server,
      ...local.filter((item) => !server.some((s) => s.slug === item.slug)),
    ].slice(0, MAX_GUIDE_FAVORITES);
    writeLocal(GUIDE_FAV_KEY, merged);
    return merged;
  } catch {
    return null;
  }
}

export type ServerState = "ok" | "unreachable";

/** 探测服务端可用性：只读，不改变任何本地数据。 */
export async function probeServer(): Promise<ServerState> {
  const base = API_BASE;
  if (!base) return "unreachable";
  try {
    const res = await fetch(`${base}/v1/me`, {
      headers: { "X-Client-Id": clientId() },
      signal: AbortSignal.timeout(2500),
    });
    return res.ok ? "ok" : "unreachable";
  } catch {
    return "unreachable";
  }
}

/** 把本机所有个人数据打包成可读的 JSON（用于备份/换设备）。 */
export function exportAllData(now: Date = new Date()) {
  return {
    app: "泥车知道",
    version: 1,
    exportedAt: now.toISOString(),
    clientId: clientId(),
    counts: {
      favorites: localFavorites().length,
      subscriptions: localSubscriptions().length,
      reports: localReports().length,
      appeals: localAppeals().length,
      guideFavorites: loadGuideFavorites().length,
    },
    favorites: localFavorites().map((f) => ({
      itemId: f.item.id,
      title: f.item.title,
      category: f.item.category,
      campus: f.item.campus,
      startsAt: f.item.startsAt ?? null,
      url: `https://nicheknow.cn/item/${f.item.id}`,
    })),
    subscriptions: localSubscriptions(),
    guideFavorites: loadGuideFavorites(),
    reports: localReports(),
    appeals: localAppeals(),
  };
}

export interface ImportResult {
  ok: boolean;
  error?: string;
  imported: { subscriptions: number; guideFavorites: number; reports: number; appeals: number };
  skippedFavorites: number;
}

/**
 * 从导出的 JSON 恢复。收藏条目只统计、不恢复：导出的收藏是摘要，
 * 缺 kind/summary/organizer 等字段，硬塞回来会渲染成坏卡片。
 */
export function importAllData(raw: string): ImportResult {
  const empty = { subscriptions: 0, guideFavorites: 0, reports: 0, appeals: 0 };
  let data: Record<string, unknown>;
  try {
    data = JSON.parse(raw) as Record<string, unknown>;
  } catch {
    return { ok: false, error: "不是合法的 JSON 文件", imported: empty, skippedFavorites: 0 };
  }
  if (data.app !== "泥车知道") {
    return { ok: false, error: "这不是泥车知道的备份文件", imported: empty, skippedFavorites: 0 };
  }
  if (data.version !== 1) {
    return { ok: false, error: `不认识的备份版本：${String(data.version)}`, imported: empty, skippedFavorites: 0 };
  }

  const list = (key: string) => (Array.isArray(data[key]) ? (data[key] as unknown[]) : []);

  const oldSubs = localSubscriptions();
  const seenSub = new Set(oldSubs.map((s) => `${s.category ?? ""}|${s.campus ?? ""}|${s.keyword ?? ""}`));
  const newSubs = list("subscriptions")
    .filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object")
    .filter((row) => {
      const key = `${String(row.category ?? "")}|${String(row.campus ?? "")}|${String(row.keyword ?? "")}`;
      if (seenSub.has(key)) return false;
      seenSub.add(key);
      return true;
    })
    .map((row) => ({
      id: typeof row.id === "string" ? row.id : `sub-${clientId()}-${Math.random().toString(36).slice(2, 8)}`,
      category: (row.category ?? null) as SubscriptionView["category"],
      campus: (row.campus ?? null) as SubscriptionView["campus"],
      keyword: typeof row.keyword === "string" ? row.keyword : null,
      frequency: (row.frequency === "weekly" ? "weekly" : "daily") as Frequency,
      title: typeof row.title === "string" ? row.title : "订阅",
      createdAt: typeof row.createdAt === "string" ? row.createdAt : new Date().toISOString(),
    }));
  writeLocal(SUB_KEY, [...oldSubs, ...newSubs]);

  const oldGuides = loadGuideFavorites();
  const seenGuide = new Set(oldGuides.map((g) => g.slug));
  const newGuides = list("guideFavorites")
    .filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object")
    .filter((row) => {
      const slug = String(row.slug ?? "");
      if (!slug || seenGuide.has(slug)) return false;
      seenGuide.add(slug);
      return true;
    })
    .map((row) => ({
      slug: String(row.slug),
      title: String(row.title ?? row.slug),
      dept: typeof row.dept === "string" ? row.dept : "",
      duration: typeof row.duration === "string" ? row.duration : "",
      favoritedAt: typeof row.favoritedAt === "string" ? row.favoritedAt : new Date().toISOString(),
    }));
  writeLocal(GUIDE_FAV_KEY, [...oldGuides, ...newGuides].slice(0, guideFavoriteLimit()));

  const oldReports = localReports();
  const seenReport = new Set(oldReports.map((r) => r.id));
  const newReports = list("reports")
    .filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object")
    .filter((row) => {
      const id = String(row.id ?? "");
      if (!id || seenReport.has(id)) return false;
      seenReport.add(id);
      return true;
    }) as unknown as ReportView[];
  writeLocal(REPORT_KEY, [...oldReports, ...newReports]);

  const oldAppeals = localAppeals();
  const seenAppeal = new Set(oldAppeals.map((a) => a.id));
  const newAppeals = list("appeals")
    .filter((row): row is Record<string, unknown> => Boolean(row) && typeof row === "object")
    .filter((row) => {
      const id = String(row.id ?? "");
      if (!id || seenAppeal.has(id)) return false;
      seenAppeal.add(id);
      return true;
    }) as unknown as AppealView[];
  writeLocal(APPEAL_KEY, [...oldAppeals, ...newAppeals]);

  return {
    ok: true,
    imported: {
      subscriptions: newSubs.length,
      guideFavorites: newGuides.length,
      reports: newReports.length,
      appeals: newAppeals.length,
    },
    skippedFavorites: list("favorites").length,
  };
}
