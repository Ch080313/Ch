import { API_BASE } from "./api";

/** 一张来源卡片；字段与后端 /v1/sources 对齐（后端 snake_case）。 */
export interface SourceCard {
  id: string;
  name: string;
  orgTypeLabel: string;
  tier: string;
  platformLabel: string;
  url: string;
  itemCount: number;
  status: "healthy" | "stale" | "failing" | "paused" | "unknown";
  statusLabel: string;
  statusHint: string;
  lastOkAt: string;
  lastRunLabel: string;
  score: number;
}

export interface SourceStats {
  total: number;
  active: number;
  healthy: number;
  attention: number;
  pending: number;
  items: number;
}

export interface SourcePageData {
  items: SourceCard[];
  stats: SourceStats;
}

type Raw = Record<string, unknown>;

const str = (value: unknown, fallback = ""): string =>
  typeof value === "string" ? value : fallback;
const num = (value: unknown, fallback = 0): number =>
  typeof value === "number" && Number.isFinite(value) ? value : fallback;

/** 后端不可用时的演示清单：只用于让页面不空，不伪造抓取状态 */
const FALLBACK: SourceCard[] = [
  {
    id: "seu_jwc",
    name: "东南大学教务处",
    orgTypeLabel: "院系/部处",
    tier: "A",
    platformLabel: "官网",
    url: "https://jwc.seu.edu.cn/",
    itemCount: 0,
    status: "unknown",
    statusLabel: "待首次抓取",
    statusHint: "还需要在本机跑一次采集",
    lastOkAt: "",
    lastRunLabel: "",
    score: 0,
  },
  {
    id: "seu_lib",
    name: "东南大学图书馆",
    orgTypeLabel: "院系/部处",
    tier: "B",
    platformLabel: "机构公众号",
    url: "https://lib.seu.edu.cn/",
    itemCount: 0,
    status: "unknown",
    statusLabel: "待首次抓取",
    statusHint: "还需要在本机跑一次采集",
    lastOkAt: "",
    lastRunLabel: "",
    score: 0,
  },
  {
    id: "seu_arch",
    name: "东南大学建筑学院",
    orgTypeLabel: "院系/部处",
    tier: "A",
    platformLabel: "官网",
    url: "https://arch.seu.edu.cn/",
    itemCount: 0,
    status: "unknown",
    statusLabel: "待首次抓取",
    statusHint: "还需要在本机跑一次采集",
    lastOkAt: "",
    lastRunLabel: "",
    score: 0,
  },
];

const normalize = (raw: Raw): SourceCard => ({
  id: str(raw.id),
  name: str(raw.name),
  orgTypeLabel: str(raw.org_type_label, "其他"),
  tier: str(raw.tier, "C"),
  platformLabel: str(raw.platform_label, "其他"),
  url: str(raw.url),
  itemCount: num(raw.item_count),
  status: (str(raw.status, "unknown") as SourceCard["status"]) ?? "unknown",
  statusLabel: str(raw.status_label, "待首次抓取"),
  statusHint: str(raw.status_hint),
  lastOkAt: str(raw.last_ok_at),
  lastRunLabel: str(raw.last_run_label),
  score: num(raw.score),
});

export async function getSources(): Promise<SourcePageData> {
  try {
    const res = await fetch(`${API_BASE}/v1/sources`, {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
      headers: { accept: "application/json" },
    });
    if (!res.ok) throw new Error(String(res.status));
    const data = (await res.json()) as Raw;
    const items = Array.isArray(data.items) ? (data.items as Raw[]).map(normalize) : [];
    if (items.length === 0) throw new Error("empty");
    const stats = (data.stats ?? {}) as Raw;
    return {
      items,
      stats: {
        total: num(stats.total, items.length),
        active: num(stats.active),
        healthy: num(stats.healthy),
        attention: num(stats.attention),
        pending: num(stats.pending),
        items: num(stats.items),
      },
    };
  } catch {
    return {
      items: FALLBACK,
      stats: {
        total: FALLBACK.length,
        active: FALLBACK.length,
        healthy: 0,
        attention: 0,
        pending: FALLBACK.length,
        items: 0,
      },
    };
  }
}

/** 展示用：把 ISO 时间裁成 YYYY-MM-DD；空值给「尚未」 */
export function formatOkAt(value: string): string {
  if (!value) return "尚未";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[1]}-${match[2]}-${match[3]}` : value;
}

export interface SourceRun {
  id: string;
  startedAt: string;
  startedLabel: string;
  status: "ok" | "empty" | "failed";
  statusLabel: string;
  fetched: number;
  inserted: number;
  duplicates: number;
  rejected: number;
  durationMs: number;
}

const normalizeRun = (raw: Raw): SourceRun => ({
  id: str(raw.id),
  startedAt: str(raw.started_at),
  startedLabel: str(raw.started_label),
  status: (str(raw.status, "empty") as SourceRun["status"]) ?? "empty",
  statusLabel: str(raw.status_label),
  fetched: num(raw.fetched),
  inserted: num(raw.inserted),
  duplicates: num(raw.duplicates),
  rejected: num(raw.rejected),
  durationMs: num(raw.duration_ms),
});

/** 某个来源最近的采集记录；接口不可用时返回空数组（不编造运行历史）。 */
export async function getSourceRuns(sourceId: string, limit = 5): Promise<SourceRun[]> {
  try {
    const res = await fetch(`${API_BASE}/v1/sources/${sourceId}/runs?limit=${limit}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
      headers: { accept: "application/json" },
    });
    if (!res.ok) throw new Error(String(res.status));
    const data = (await res.json()) as Raw;
    return Array.isArray(data.items) ? (data.items as Raw[]).map(normalizeRun) : [];
  } catch {
    return [];
  }
}
