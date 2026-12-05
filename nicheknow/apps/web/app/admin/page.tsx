"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  clearToken,
  createTodo,
  fetchAppeals,
  fetchAudit,
  fetchReports,
  fetchSources,
  fetchRuns,
  type AdminRunList,
  fetchStats,
  exportSearches,
  fetchSearches,
  bulkResolveTodos,
  fetchTodos,
  loadToken,
  resolveAppeal,
  resolveTodo,
  runEscalation,
  resolveReport,
  saveToken,
  setSourceActive,
  type AdminAppeal,
  type AdminReport,
  type ContentTodoList,
  type SearchTermList,
  type AuditLog,
  type SourceHealth,
  type SourceHealthList,
} from "@/lib/admin";

const REASONS: Record<string, string> = {
  wrong: "信息有误",
  expired: "已过期",
  duplicate: "重复发布",
  copyright: "版权问题",
  other: "其他",
};

const STATUS_LABEL: Record<string, string> = {
  open: "待处理",
  handled: "已处理",
  rejected: "已驳回",
};

const ITEM_STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  published: "已发布",
  hidden: "已隐藏",
  removed: "已下架",
};

const TABS = [
  { key: "open", label: "待处理" },
  { key: "handled", label: "已处理" },
  { key: "rejected", label: "已驳回" },
  { key: "", label: "全部" },
];

const HEALTH_LABEL: Record<string, string> = {
  healthy: "正常",
  stale: "长期未更新",
  failing: "连续失败",
  paused: "已暂停",
  unknown: "从未成功",
};

/** 三个动作都要写备注：审计日志里没有备注就等于没解释为什么下架。 */
const ACTIONS: { key: "hide" | "remove" | "reject"; label: string; hint: string }[] = [
  { key: "hide", label: "隐藏条目", hint: "搜索结果与列表不再出现，直链仍可访问" },
  { key: "remove", label: "下线条目", hint: "直链也返回 404，不可逆" },
  { key: "reject", label: "驳回反馈", hint: "条目保持不变，仅关闭该反馈" },
];

const RUN_STATUS_LABEL: Record<string, string> = { ok: "成功", empty: "无新内容", failed: "失败" };

export default function AdminPage() {
  const [token, setToken] = useState("");
  const [authed, setAuthed] = useState(false);
  const [tab, setTab] = useState("open");
  const [reports, setReports] = useState<AdminReport[]>([]);
  const [stats, setStats] = useState<Record<string, number>>({});
  const [audit, setAudit] = useState<AuditLog[]>([]);
  const [appeals, setAppeals] = useState<AdminAppeal[]>([]);
  const [sources, setSources] = useState<SourceHealthList | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [toast, setToast] = useState("");
  const [escalationNote, setEscalationNote] = useState("");
  const [runs, setRuns] = useState<AdminRunList | null>(null);
  const [searches, setSearches] = useState<SearchTermList | null>(null);
  const [todos, setTodos] = useState<ContentTodoList | null>(null);
  const [todoNote, setTodoNote] = useState("");


  const [picked, setPicked] = useState<string[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);

  async function handleBulk(status: "done" | "ignored") {
    if (!picked.length) return;
    setBulkBusy(true);
    try {
      const changed = await bulkResolveTodos(token, picked, status);
      setEscalationNote(
        status === "done" ? `已把 ${changed} 条标为补齐` : `已忽略 ${changed} 条`,
      );
      setPicked([]);
      await reload(tab);
    } catch (err) {
      setEscalationNote(err instanceof Error ? err.message : "批量处理失败");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleExport() {
    try {
      const csv = await exportSearches(token, searches?.days ?? 7);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `searches-${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setEscalationNote("已导出搜索词 CSV");
    } catch (err) {
      setEscalationNote(err instanceof Error ? err.message : "导出失败");
    }
  }

  useEffect(() => {
    const saved = loadToken();
    if (saved) {
      setToken(saved);
      setAuthed(true);
    }
  }, []);

  const reload = useCallback(
    async (status: string) => {
      setError("");
      try {
        const [list, s, a, pendingAppeals, sourceList, runList, termList, todoList] = await Promise.all([
          fetchReports(token, status),
          fetchStats(token),
          fetchAudit(token),
          fetchAppeals(token, "pending"),
          fetchSources(token),
          fetchRuns(token),
          fetchSearches(token),
          fetchTodos(token),
        ]);
        setReports(list.items);
        setStats(s);
        setAudit(a.items);
        setAppeals(pendingAppeals.items);
        setSources(sourceList);
        setRuns(runList);
        setSearches(termList);
        setTodos(todoList);
        setAuthed(true);
      } catch (err) {
        setAuthed(false);
        setError(err instanceof Error ? err.message : "加载失败");
      }
    },
    [token],
  );

  useEffect(() => {
    if (authed) void reload(tab);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed, tab]);

  async function handleAction(report: AdminReport, action: "hide" | "remove" | "reject") {
    const note = window.prompt("处理备注（会写进审计日志）", "");
    if (note === null) return;
    setBusy(report.id);
    setError("");
    try {
      const res = await resolveReport(token, report.id, action, note.trim());
      setToast(`已处理：条目状态 → ${ITEM_STATUS_LABEL[res.item_status] ?? res.item_status}`);
      await reload(tab);
    } catch (err) {
      setError(err instanceof Error ? err.message : "处理失败");
    } finally {
      setBusy("");
    }
  }

  async function handleEscalate() {
    setBusy("escalate");
    setEscalationNote("");
    try {
      const result = await runEscalation(token, false);
      setEscalationNote(
        `扫描 ${result.scanned} 条：${result.summary}；本次写入 ${result.written} 条升级记录（时限 ${result.sla_hours}h，${result.escalate_hours}h 升级）`,
      );
      await reload(tab);
    } catch (err) {
      setEscalationNote(err instanceof Error ? err.message : "扫描失败");
    } finally {
      setBusy("");
    }
  }


  async function markTodo(term: string) {
    try {
      const result = await createTodo(token, term);
      setError(result.created ? "" : "这个词已经在待办里了");
      await reload(tab);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建待办失败");
    }
  }

  async function addTodo(raw: string) {
    const term = raw.trim();
    if (!term) return;
    try {
      await createTodo(token, term, "手动添加");
      setTodoNote("");
      await reload(tab);
    } catch (err) {
      setError(err instanceof Error ? err.message : "创建待办失败");
    }
  }

  async function settleTodo(id: string, status: "done" | "ignored") {
    try {
      await resolveTodo(token, id, status);
      await reload(tab);
    } catch (err) {
      setError(err instanceof Error ? err.message : "处理待办失败");
    }
  }

  async function handleAppeal(appeal: AdminAppeal, action: "accept" | "reject") {
    const note = window.prompt(
      action === "accept" ? "受理理由（写进审计日志）" : "驳回理由（写进审计日志）",
      "",
    );
    if (note === null) return;
    setBusy(appeal.id);
    setError("");
    try {
      const res = await resolveAppeal(token, appeal.id, action, note.trim());
      setToast(
        action === "accept"
          ? `已受理：条目状态 → ${ITEM_STATUS_LABEL[res.item_status] ?? res.item_status}`
          : "已驳回申诉",
      );
      await reload(tab);
    } catch (err) {
      setError(err instanceof Error ? err.message : "处理失败");
    } finally {
      setBusy("");
    }
  }

  async function handleSourceToggle(source: SourceHealth) {
    setBusy(source.id);
    setError("");
    try {
      const updated = await setSourceActive(token, source.id, !source.is_active);
      setToast(updated.is_active ? `已恢复采集：${updated.name}` : `已暂停采集：${updated.name}`);
      const list = await fetchSources(token);
      setSources(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
    } finally {
      setBusy("");
    }
  }

  function submitToken(event: FormEvent) {
    event.preventDefault();
    saveToken(token.trim());
    setAuthed(true);
  }

  if (!authed) {
    return (
      <div className="container">
        <h1 className="admin-title">管理后台</h1>
        <form className="admin-gate" onSubmit={submitToken}>
          <label htmlFor="admin-token">管理口令</label>
          <input
            id="admin-token"
            type="password"
            autoComplete="current-password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="由运维在服务端 ADMIN_TOKEN 中配置"
          />
          <button className="btn btn-primary" type="submit">
            进入
          </button>
          {error && <p className="admin-error">口令错误：{error}</p>}
        </form>
      </div>
    );
  }

  return (
    <div className="container">
      <div className="admin-head">
        <h1 className="admin-title">管理后台</h1>
        <button
          className="btn btn-ghost"
          onClick={() => {
            clearToken();
            setAuthed(false);
            setToken("");
          }}
        >
          退出
        </button>
      </div>

      <div className="admin-stats">
        <div>
          <strong>{stats.open_reports ?? 0}</strong>
          <span>待处理</span>
        </div>
        <div>
          <strong>{stats.handled_reports ?? 0}</strong>
          <span>已处理</span>
        </div>
        <div>
          <strong>{stats.hidden_items ?? 0}</strong>
          <span>已隐藏条目</span>
        </div>
        <div>
          <strong>{stats.removed_items ?? 0}</strong>
          <span>已下架条目</span>
        </div>
      </div>

      <div className="filters">
        {TABS.map((item) => (
          <button
            key={item.key || "all"}
            className="chip"
            data-on={tab === item.key ? "true" : "false"}
            onClick={() => setTab(item.key)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {error && <p className="admin-error">{error}</p>}
      {toast && <p className="admin-toast">{toast}</p>}

      <ul className="admin-list">
        {reports.length === 0 && <li className="empty-state">这个分类下没有反馈</li>}
        {reports.map((report) => (
          <li key={report.id} className="admin-row">
            <div className="admin-row-main">
              <div className="admin-row-title">
                <span className="badge badge-cat">{REASONS[report.reason] ?? report.reason}</span>
                <Link href={`/item/${report.item_id}`} target="_blank">
                  {report.item_title || report.item_id}
                </Link>
                <span className="admin-meta">
                  {STATUS_LABEL[report.status] ?? report.status} · 条目
                  {ITEM_STATUS_LABEL[report.item_status] ?? report.item_status}
                </span>
              </div>
              {report.detail && <p className="admin-detail">{report.detail}</p>}
              <p className="admin-meta">
                {report.created_at} · {report.id}
                {report.contact ? ` · 联系：${report.contact}` : ""}
              </p>
            </div>
            {report.status === "open" && (
              <div className="admin-actions">
                {ACTIONS.map((action) => (
                  <button
                    key={action.key}
                    className={`btn ${action.key === "remove" ? "btn-danger" : "btn-ghost"}`}
                    title={action.hint}
                    disabled={busy === report.id}
                    onClick={() => void handleAction(report, action.key)}
                  >
                    {action.label}
                  </button>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>

      <div className="admin-head-row">
        <h2 className="admin-subtitle">
        搜索词（近 {searches?.days ?? 7} 天 · 共 {searches?.total ?? 0} 次 · 零结果{" "}
        {Math.round((searches?.zero_rate ?? 0) * 100)}%）
      </h2>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={!searches || searches.terms.length === 0}
          onClick={() => void handleExport()}
        >
          导出 CSV
        </button>
      {searches && searches.terms.length > 0 ? (
        <table className="admin-table">
          <thead>
            <tr>
              <th>关键词</th>
              <th>次数</th>
              <th>零结果</th>
              <th>最后搜索</th>
              <th>待办</th>
            </tr>
          </thead>
          <tbody>
            {searches.terms.map((term) => (
              <tr key={term.q}>
                <td>{term.q}</td>
                <td>{term.count}</td>
                <td>
                  {term.zero > 0 ? (
                    <span className="sla-tag sla-overdue">{term.zero}</span>
                  ) : (
                    "0"
                  )}
                </td>
                <td>{term.last_at}</td>
                <td>
                  {term.zero > 0 ? (
                    <button className="btn-sm" type="button" onClick={() => markTodo(term.q)}>
                      记为待补
                    </button>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="admin-empty">还没有搜索记录。</p>
      )}


      <div className="admin-head-row">
        <h2 className="admin-subtitle">
        内容待办（待补 {todos?.counts?.open ?? 0} 条 · 已补齐 {todos?.counts?.done ?? 0} 条）
        </h2>
        <span className="admin-actions">
          <button
            type="button"
            className="btn-sm"
            disabled={!picked.length || bulkBusy}
            onClick={() => void handleBulk("done")}
          >
            已选 {picked.length} 条 · 标为补齐
          </button>
          <button
            type="button"
            className="btn-sm btn-danger"
            disabled={!picked.length || bulkBusy}
            onClick={() => void handleBulk("ignored")}
          >
            不打算做
          </button>
        </span>
        <input
          className="admin-input"
          placeholder="手动加一条：想让人补的内容，如「校车时刻表」"
          value={todoNote}
          onChange={(e) => setTodoNote(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void addTodo(todoNote);
          }}
        />
      </div>
      {todos && todos.items.length > 0 ? (
        <table className="admin-table">
          <thead>
            <tr>
              <th aria-label="选择" />
              <th>想补的内容</th>
              <th>来源</th>
              <th>状态</th>
              <th>备注</th>
              <th>创建</th>
              <th>处理</th>
            </tr>
          </thead>
          <tbody>
            {todos.items.map((row) => (
              <tr key={row.id}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`选择 ${row.term}`}
                    disabled={row.status !== "open"}
                    checked={picked.includes(row.id)}
                    onChange={(e) =>
                      setPicked((prev) =>
                        e.target.checked ? [...prev, row.id] : prev.filter((id) => id !== row.id),
                      )
                    }
                  />
                </td>
                <td>{row.term}</td>
                <td>{row.hits > 0 ? `${row.hits} 次搜索` : "手动"}</td>
                <td>
                  <span className={`sla-tag ${row.status === "open" ? "sla-warn" : "sla-escalated"}`}>
                    {row.statusLabel || row.status}
                  </span>
                </td>
                <td>{row.note || "—"}</td>
                <td>{row.createdAt.slice(0, 16).replace("T", " ")}</td>
                <td>
                  {row.status === "open" ? (
                    <span className="admin-actions">
                      <button className="btn-sm" type="button" onClick={() => settleTodo(row.id, "done")}>
                        已补齐
                      </button>
                      <button className="btn-sm btn-danger" type="button" onClick={() => settleTodo(row.id, "ignored")}>
                        不做
                      </button>
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="admin-empty">还没有待办。零结果词那行点「记为待补」即可。</p>
      )}

      <h2 className="admin-subtitle">申诉复核（待处理 {appeals.length} 条）</h2>
        <button className="btn btn-ghost btn-sm" disabled={busy === "escalate"} onClick={() => void handleEscalate()}>
          {busy === "escalate" ? "扫描中…" : "扫描超时申诉"}
        </button>
      </div>
      {escalationNote && <p className="admin-meta">{escalationNote}</p>}
      <ul className="admin-list">
        {appeals.length === 0 && <li className="empty-state">没有待处理的申诉</li>}
        {appeals.map((appeal) => (
          <li key={appeal.id} className="admin-row">
            <div className="admin-row-main">
              <div className="admin-row-title">
                <span className="badge badge-cat">申诉</span>
                <Link href={`/item/${appeal.item_id}`} target="_blank">
                  {appeal.item_title || appeal.item_id}
                </Link>
                <span className="admin-meta">
                  条目{ITEM_STATUS_LABEL[appeal.item_status] ?? appeal.item_status} · 待复核
                </span>
              </div>
              <p className="admin-detail">{appeal.reason}</p>
              {appeal.evidence && (
                <p className="admin-meta">
                  证据：
                  <a href={appeal.evidence} target="_blank" rel="noreferrer noopener">
                    {appeal.evidence}
                  </a>
                </p>
              )}
              <p className="admin-meta">
                {appeal.created_at} · 已等待 {Math.round(appeal.age_hours ?? 0)} 小时 · {appeal.id}
                {(appeal.sla_level === "overdue" || appeal.sla_level === "escalated") && (
                  <span className={`sla-tag sla-${appeal.sla_level}`}>
                    {appeal.sla_level === "escalated" ? "已超 72 小时" : "已超 48 小时"}
                  </span>
                )}
                {appeal.sla_level === "warn" && <span className="sla-tag sla-warn">临近超时</span>}
              </p>
            </div>
            <div className="admin-actions">
              <button
                className="btn btn-ghost"
                disabled={busy === appeal.id}
                onClick={() => void handleAppeal(appeal, "accept")}
              >
                受理恢复
              </button>
              <button
                className="btn btn-danger"
                disabled={busy === appeal.id}
                onClick={() => void handleAppeal(appeal, "reject")}
              >
                驳回
              </button>
            </div>
          </li>
        ))}
      </ul>

      <h2 className="admin-subtitle">
        来源健康度（{sources?.total ?? 0} 个来源 · 正常率{" "}
        {Math.round((sources?.healthy_ratio ?? 0) * 100)}%）
      </h2>
      <div className="admin-stats">
        {Object.entries(HEALTH_LABEL).map(([key, label]) => (
          <div key={key}>
            <strong>{sources?.counts[key] ?? 0}</strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <table className="admin-table">
        <thead>
          <tr>
            <th>来源</th>
            <th>等级</th>
            <th>状态</th>
            <th>上次成功</th>
            <th>连续失败</th>
            <th>条目</th>
            <th>建议</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          {(sources?.items ?? []).length === 0 && (
            <tr>
              <td colSpan={8} className="empty-state">
                还没有登记来源
              </td>
            </tr>
          )}
          {(sources?.items ?? []).map((source) => (
            <tr key={source.id}>
              <td>
                {source.name}
                <div className="admin-meta">{source.id}</div>
              </td>
              <td>{source.tier}</td>
              <td>
                <span className="badge badge-cat" data-health={source.status}>
                  {source.label}
                </span>
              </td>
              <td>
                {source.age_days === null ? "从未成功" : `${source.age_days} 天前`}
                {source.last_error && <div className="admin-meta">最近错误：{source.last_error}</div>}
              </td>
              <td>{source.failures}</td>
              <td>{source.item_count}</td>
              <td className="admin-meta">{source.advice}</td>
              <td>
                <button
                  className={source.is_active ? "btn btn-ghost" : "btn btn-primary"}
                  disabled={busy === source.id}
                  onClick={() => void handleSourceToggle(source)}
                >
                  {source.is_active ? "暂停" : "恢复"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2 className="admin-subtitle">
        最近采集（24 小时 {runs?.stats.last_24h ?? 0} 次 · 失败{" "}
        {runs?.stats.failed_24h ?? 0} 次 · 平均耗时 {runs?.stats.avg_ms ?? 0} ms）
      </h2>
      <table className="admin-table">
        <thead>
          <tr>
            <th>开始时间</th>
            <th>来源</th>
            <th>触发</th>
            <th>抓取</th>
            <th>入库</th>
            <th>重复</th>
            <th>拒绝</th>
            <th>耗时</th>
            <th>状态</th>
          </tr>
        </thead>
        <tbody>
          {(runs?.items ?? []).length === 0 && (
            <tr>
              <td colSpan={9} className="empty-state">
                还没有采集记录，跑一次 <code>python -m app.ingest.run --source seu_jwc</code>
              </td>
            </tr>
          )}
          {(runs?.items ?? []).map((run) => (
            <tr key={run.id}>
              <td>{run.started_at.replace("T", " ").slice(0, 16)}</td>
              <td>
                {run.source_id || "—"}
                <div className="admin-meta">{run.id}</div>
              </td>
              <td>{run.trigger}</td>
              <td>{run.fetched}</td>
              <td>{run.inserted}</td>
              <td>{run.duplicates}</td>
              <td>{run.rejected}</td>
              <td>{run.duration_ms} ms</td>
              <td>
                <span className="badge badge-cat" data-health={run.status}>
                  {RUN_STATUS_LABEL[run.status] ?? run.status}
                </span>
                {run.error && <div className="admin-meta">{run.error}</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2 className="admin-subtitle">审计日志（最近 20 条）</h2>
      <table className="admin-table">
        <thead>
          <tr>
            <th>时间</th>
            <th>操作人</th>
            <th>动作</th>
            <th>对象</th>
            <th>状态变化</th>
            <th>备注</th>
          </tr>
        </thead>
        <tbody>
          {audit.length === 0 && (
            <tr>
              <td colSpan={6} className="empty-state">
                还没有操作记录
              </td>
            </tr>
          )}
          {audit.map((row) => (
            <tr key={row.id}>
              <td>{row.created_at.slice(0, 16).replace("T", " ")}</td>
              <td>{row.actor}</td>
              <td>{row.action}</td>
              <td>
                {row.target_type === "item" ? "条目" : row.target_type === "appeal" ? "申诉" : "反馈"}{" "}
                {row.target_id}
              </td>
              <td>
                {row.from_status ?? "—"} → {row.to_status ?? "—"}
              </td>
              <td>{row.note || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
