import { API_BASE } from "./api";

/** 管理口令只存 localStorage，不写 cookie、不进 URL。 */
const TOKEN_KEY = "nk:admin";

export function loadToken(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(TOKEN_KEY) ?? "";
}

export function saveToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export type AdminReport = {
  id: string;
  item_id: string;
  item_title: string;
  item_status: string;
  category: string;
  reason: string;
  detail: string;
  contact: string | null;
  status: string;
  created_at: string | null;
  age_hours: number;
  sla_level: "none" | "warn" | "overdue" | "escalated";
};

export type AuditLog = {
  id: string;
  actor: string;
  action: string;
  target_type: string;
  target_id: string;
  from_status: string | null;
  to_status: string | null;
  note: string;
  created_at: string;
};

/** 导出搜索词 CSV：直接取文本（不解析 JSON），返回带 BOM 的内容 */
export async function exportSearches(token: string, days = 7): Promise<string> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const res = await fetch(`${API_BASE}/v1/admin/searches.csv?days=${days}`, {
      headers: { "X-Admin-Token": token },
      signal: controller.signal,
      cache: "no-store",
    });
    if (!res.ok) throw new Error(`导出失败（HTTP ${res.status}）`);
    return await res.text();
  } finally {
    clearTimeout(timer);
  }
}

async function call<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}/v1${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Admin-Token": token,
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
    signal: AbortSignal.timeout(4000),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* 非 JSON 响应保持状态码 */
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function fetchReports(token: string, status?: string): Promise<{ items: AdminReport[]; total: number }> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return call(`/admin/reports${query}`, token);
}

export function fetchStats(token: string): Promise<Record<string, number>> {
  return call("/admin/stats", token);
}

export function fetchAudit(token: string): Promise<{ items: AuditLog[]; total: number }> {
  return call("/admin/audit?limit=20", token);
}

export function resolveReport(
  token: string,
  reportId: string,
  action: "remove" | "hide" | "reject",
  note: string,
): Promise<{ item_status: string; audit_ids: string[] }> {
  return call(`/admin/reports/${encodeURIComponent(reportId)}/resolve`, token, {
    method: "POST",
    body: JSON.stringify({ action, note }),
  });
}

export type AdminAppeal = {
  id: string;
  item_id: string;
  item_title: string;
  item_status: string;
  reason: string;
  evidence: string;
  status: string;
  created_at: string | null;
  handled_at: string | null;
  handled_by: string | null;
  resolution_note: string;
};

export function fetchAppeals(token: string, status?: string): Promise<{ items: AdminAppeal[]; total: number }> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return call(`/admin/appeals${query}`, token);
}

export function resolveAppeal(
  token: string,
  appealId: string,
  action: "accept" | "reject",
  note: string,
): Promise<{ item_status: string; audit_ids: string[] }> {
  return call(`/admin/appeals/${encodeURIComponent(appealId)}/resolve`, token, {
    method: "POST",
    body: JSON.stringify({ action, note }),
  });
}

export type EscalateResult = {
  scanned: number;
  escalated: number;
  written: number;
  dry_run: boolean;
  summary: string;
  sla_hours: number;
  escalate_hours: number;
};

export function runEscalation(token: string, dryRun = false): Promise<EscalateResult> {
  return call(`/admin/appeals/escalate?dry_run=${dryRun ? "true" : "false"}`, token, {
    method: "POST",
  });
}

export type SourceHealth = {
  id: string;
  name: string;
  tier: string;
  platform: string;
  url: string;
  is_active: boolean;
  status: "healthy" | "stale" | "failing" | "paused" | "unknown";
  label: string;
  age_days: number | null;
  score: number;
  failures: number;
  last_ok_at: string | null;
  last_error: string;
  item_count: number;
  advice: string;
};

export type SourceHealthList = {
  items: SourceHealth[];
  total: number;
  counts: Record<string, number>;
  healthy_ratio: number;
};

export function fetchSources(token: string, status?: string): Promise<SourceHealthList> {
  const query = status ? `?status=${encodeURIComponent(status)}` : "";
  return call(`/admin/sources${query}`, token);
}

export function setSourceActive(token: string, sourceId: string, active: boolean): Promise<SourceHealth> {
  return call(`/admin/sources/${encodeURIComponent(sourceId)}/active`, token, {
    method: "POST",
    body: JSON.stringify({ active }),
  });
}

export type AdminRun = {
  id: string;
  source_id: string;
  trigger: string;
  started_at: string;
  finished_at: string;
  duration_ms: number;
  fetched: number;
  inserted: number;
  duplicates: number;
  rejected: number;
  status: "ok" | "empty" | "failed";
  error: string;
};

export type AdminRunList = {
  items: AdminRun[];
  total: number;
  stats: {
    total: number;
    last_24h: number;
    failed_24h: number;
    avg_ms: number;
    last_run_at: string;
    last_status: string;
  };
};

export function fetchRuns(token: string, limit = 10): Promise<AdminRunList> {
  return call(`/admin/runs?limit=${limit}`, token);
}


export interface SearchTerm {
  q: string;
  count: number;
  zero: number;
  last_at: string;
}

export interface SearchTermList {
  days: number;
  total: number;
  zero: number;
  zero_rate: number;
  unique: number;
  terms: SearchTerm[];
}

/** 最近 N 天的搜索词与零结果率 */
export async function fetchSearches(token: string, days = 7): Promise<SearchTermList> {
  return call<SearchTermList>(`/admin/searches?days=${days}`, token);
}


export interface ContentTodo {
  id: string;
  term: string;
  kind: "missing" | "thin";
  note: string;
  status: "open" | "done" | "ignored";
  hits: number;
  createdAt: string;
  resolvedAt: string;
  statusLabel: string;
}

export interface ContentTodoList {
  items: ContentTodo[];
  total: number;
  counts: Record<string, number>;
}

export interface TodoCreateResult {
  todo: ContentTodo;
  created: boolean;
}

function todoOf(raw: Record<string, unknown>): ContentTodo {
  return {
    id: String(raw.id ?? ""),
    term: String(raw.term ?? ""),
    kind: raw.kind === "thin" ? "thin" : "missing",
    note: String(raw.note ?? ""),
    status: raw.status === "done" ? "done" : raw.status === "ignored" ? "ignored" : "open",
    hits: Number(raw.hits ?? 0),
    createdAt: String(raw.created_at ?? ""),
    resolvedAt: String(raw.resolved_at ?? ""),
    statusLabel: String(raw.status_label ?? ""),
  };
}

/** 批量处理待办：只动 open 的，返回实际改动条数 */
export async function bulkResolveTodos(
  token: string,
  ids: string[],
  status: "done" | "ignored",
): Promise<number> {
  const data = await call<{ changed: number }>("/admin/todos/bulk", token, {
    method: "POST",
    body: JSON.stringify({ ids, status }),
  });
  return Number(data.changed ?? 0);
}

export async function fetchTodos(token: string, status?: string): Promise<ContentTodoList> {
  const qs = status ? `?status=${status}` : "";
  const raw = await call<{ items?: Record<string, unknown>[]; total?: number; counts?: Record<string, number> }>(
    `/admin/todos${qs}`,
    token,
  );
  return {
    items: (raw.items ?? []).map(todoOf),
    total: Number(raw.total ?? 0),
    counts: raw.counts ?? {},
  };
}

export async function createTodo(token: string, term: string, note = ""): Promise<TodoCreateResult> {
  const raw = await call<{ todo: Record<string, unknown>; created?: boolean }>("/admin/todos", token, {
    method: "POST",
    body: JSON.stringify({ term, note }),
  });
  return { todo: todoOf(raw.todo ?? {}), created: Boolean(raw.created) };
}

export async function resolveTodo(token: string, id: string, status: "done" | "ignored"): Promise<ContentTodo> {
  const raw = await call<Record<string, unknown>>(`/admin/todos/${id}/resolve`, token, {
    method: "POST",
    body: JSON.stringify({ status }),
  });
  return todoOf(raw);
}
