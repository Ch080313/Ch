"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";

import { ItemCard } from "@/components/item-card";
import { downloadText, exportFilename, favoritesToIcs, favoritesToMarkdown, icsFilename } from "@/lib/export";
import { getGuides, type Guide } from "@/lib/guides";
import { CATEGORIES, campusName, categoryBySlug, relativeTime } from "@nicheknow/shared";
import { exportAllData, importAllData, probeServer, type ServerState } from "@/lib/me";
import {
  downloadFeedIcs,
  loadAppeals,
  fetchGuideFavorites,
  flushGuideFavorites,
  loadFavorites,
  loadGuideFavorites,
  guideFavoriteLimit,
  pendingGuideFavorites,
  loadNotifications,
  loadSubscriptions,
  localReports,
  markNotificationRead,
  removeSubscription,
  runReminders,
  submitAppeal,
  type AppealView,
  type FavoriteView,
  type NotificationView,
  type ReportView,
  type SubscriptionView,
} from "@/lib/me";

type Tab = "favorites" | "guides" | "reminders" | "subscriptions" | "reports" | "appeals";

// 订阅空态里给几个“真有人订”的分类，而不是 12 个全铺出来
const SUGGESTED_CATEGORIES = CATEGORIES.filter((c) =>
  ["lectures", "academics", "careers", "life", "campus", "scholarships"].includes(c.slug),
);

const TABS: { key: Tab; label: string }[] = [
  { key: "favorites", label: "我的收藏" },
  { key: "guides", label: "收藏的指南" },
  { key: "reminders", label: "提醒" },
  { key: "subscriptions", label: "我的订阅" },
  { key: "reports", label: "反馈记录" },
  { key: "appeals", label: "申诉" },
];

const REASON_LABEL: Record<string, string> = {
  wrong: "信息有误",
  expired: "已过期",
  duplicate: "重复",
  copyright: "版权/隐私",
  other: "其他",
};

export default function MinePage() {
  const [tab, setTab] = useState<Tab>("favorites");
  const [suggestedGuides, setSuggestedGuides] = useState<Guide[]>([]);
  const [guideFavs, setGuideFavs] = useState<ReturnType<typeof loadGuideFavorites>>([]);
  const [pending, setPending] = useState(0);
  const [favorites, setFavorites] = useState<FavoriteView[]>([]);
  const [subscriptions, setSubscriptions] = useState<SubscriptionView[]>([]);
  const [reports, setReports] = useState<ReportView[]>([]);
  const [notifications, setNotifications] = useState<NotificationView[]>([]);
  const [appeals, setAppeals] = useState<AppealView[]>([]);
  const [appealItem, setAppealItem] = useState("");
  const [appealReason, setAppealReason] = useState("");
  const [appealEvidence, setAppealEvidence] = useState("");
  const [appealHint, setAppealHint] = useState("");
  const [ready, setReady] = useState(false);
  const [hint, setHint] = useState("");

  const refresh = async () => {
    const [fav, subs, notes, appealRows] = await Promise.all([
      loadFavorites(),
      loadSubscriptions(),
      loadNotifications(),
      loadAppeals(),
    ]);
    setFavorites(fav);
    setSubscriptions(subs);
    setReports(localReports());
    setNotifications(notes);
    setAppeals(appealRows);
    setReady(true);
  };

  useEffect(() => {
    let alive = true;
    void probeServer().then((state) => {
      if (alive) setServer(state);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    let alive = true;
    void getGuides({ pageSize: 3 }).then((list) => {
      if (alive) setSuggestedGuides(list.items);
    });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    setGuideFavs(loadGuideFavorites());
    setPending(pendingGuideFavorites());
    let alive = true;
    void fetchGuideFavorites().then((rows) => {
      if (alive && rows) setGuideFavs(rows);
    });
  return () => {
    alive = false;
    };
  }, []);

  useEffect(() => {
    void refresh();
  }, []);

  const dropSubscription = async (id: string) => {
    await removeSubscription(id);
    setSubscriptions((prev) => prev.filter((s) => s.id !== id));
  };

  const [cancellingAll, setCancellingAll] = useState(false);
  // 收藏多起来以后靠肉眼找条目太慢，给一个本地过滤（不打接口）
  const [favKeyword, setFavKeyword] = useState("");
  const [server, setServer] = useState<ServerState | null>(null);
  const [favCampus, setFavCampus] = useState<string>("");
  const [favSort, setFavSort] = useState<"favorited" | "starts">("favorited");
  const [subKeyword, setSubKeyword] = useState("");
  const favNeedle = favKeyword.trim().toLowerCase();
  const subNeedle = subKeyword.trim().toLowerCase();
  const matchText = (needle: string, ...parts: (string | null | undefined)[]) =>
    !needle || parts.filter(Boolean).join(" ").toLowerCase().includes(needle);
  const highlightKeyword = (text: string, kw: string | null | undefined) => {
    const needle = (kw ?? "").trim();
    if (!needle) return text;
    const lower = text.toLowerCase();
    const idx = lower.indexOf(needle.toLowerCase());
    if (idx < 0) return text;
    return (
      <>
        {text.slice(0, idx)}
        <mark className="kw-hit">{text.slice(idx, idx + needle.length)}</mark>
        {text.slice(idx + needle.length)}
      </>
    );
  };

  const cancelAllSubscriptions = async () => {
    if (subscriptions.length === 0) return;
    const ok = window.confirm(`确定取消全部 ${subscriptions.length} 个订阅？`);
    if (!ok) return;
    setCancellingAll(true);
    const ids = subscriptions.map((s) => s.id);
    for (const id of ids) {
      await removeSubscription(id);
    }
    setSubscriptions([]);
    setCancellingAll(false);
  };

  const generateReminders = async () => {
    const result = await runReminders();
    if (!result) {
      setHint("后端未启动，提醒任务不可用");
    } else {
      setHint(result.created > 0 ? `新生成 ${result.created} 条提醒` : "近期没有新提醒");
      setNotifications(await loadNotifications());
    }
    window.setTimeout(() => setHint(""), 2600);
  };

  const exportCalendar = async () => {
    setHint((await downloadFeedIcs()) ? "日历已开始下载" : "还没有可导出的订阅");
    window.setTimeout(() => setHint(""), 2600);
  };

  const readNotification = async (id: string) => {
    await markNotificationRead(id);
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, status: "read" } : n)));
  };

  const sendAppeal = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!appealItem.trim() || !appealReason.trim()) {
      setAppealHint("请填写条目编号与申诉理由");
      return;
    }
    const result = await submitAppeal(appealItem.trim(), appealReason.trim(), appealEvidence.trim());
    setAppealHint(result.ok ? "已提交，等待复核" : (result.detail ?? "提交失败"));
    if (result.ok) {
      setAppealItem("");
      setAppealReason("");
      setAppealEvidence("");
      setAppeals(await loadAppeals());
    }
  };

  const favCampusOptions = Array.from(
    new Set(favorites.map((fav) => fav.item.campusName).filter(Boolean)),
  ).sort((a, b) => a.localeCompare(b));

  const visibleFavorites = favorites
    .filter((fav) => {
      if (favCampus && fav.item.campusName !== favCampus) return false;
      if (!favNeedle) return true;
      return matchText(favNeedle, fav.item.title, fav.item.categoryName, fav.item.campusName);
    })
    .sort((a, b) => {
      if (favSort === "starts") {
        // 没有开始时间的排在后面，其余按开始时间正序（最近要去的在前）
        const x = a.item.startsAt ?? "";
        const y = b.item.startsAt ?? "";
        if (!x && !y) return 0;
        if (!x) return 1;
        if (!y) return -1;
        return x.localeCompare(y);
      }
      return String(b.favoritedAt ?? "").localeCompare(String(a.favoritedAt ?? ""));
    });
  const favoriteEventCount = visibleFavorites.filter((fav) => Boolean(fav.item.startsAt)).length;

  const favoriteGroups = (() => {
    const weekAgo = Date.now() - 7 * 24 * 60 * 60 * 1000;
    const buckets = new Map<string, { slug: string; name: string; items: typeof favorites }>();
    for (const fav of visibleFavorites) {
      // 没有收藏时间的（旧本地数据）归「更早」，不猜
      const at = fav.favoritedAt ? Date.parse(fav.favoritedAt) : NaN;
      const key = Number.isFinite(at) && at >= weekAgo ? "week" : "earlier";
      const bucket = buckets.get(key) ?? {
        slug: key,
        name: key === "week" ? "本周收藏" : "更早收藏",
        items: [] as typeof favorites,
      };
      bucket.items.push(fav);
      buckets.set(key, bucket);
    }
    return Array.from(buckets.values()).sort((a, b) => (a.slug === "week" ? -1 : 1));
  })();

  const visibleSubscriptions = subNeedle
    ? subscriptions.filter((sub) =>
        matchText(
          subNeedle,
          sub.title,
          sub.category ? categoryBySlug(sub.category)?.name : "",
          sub.campus ? campusName(sub.campus) : "",
          sub.keyword,
        ),
      )
    : subscriptions;

  const subscriptionGroups = (() => {
    const buckets = new Map<string, { key: string; name: string; items: typeof subscriptions }>();
    for (const sub of visibleSubscriptions) {
      const key = sub.category ?? "all";
      const bucket = buckets.get(key) ?? {
        key,
        name: sub.category ? (categoryBySlug(sub.category)?.name ?? "其他") : "全部内容",
        items: [] as typeof subscriptions,
      };
      bucket.items.push(sub);
      buckets.set(key, bucket);
    }
    return Array.from(buckets.values()).sort(
      (a, b) => b.items.length - a.items.length || a.name.localeCompare(b.name),
    );
  })();

  return (
    <div className="container page">
      <header className="page-head">
        <h1>我的</h1>
        <p className="muted">
          收藏、订阅与反馈都记在这台设备的浏览器里（匿名标识，不需要登录，也不采集设备指纹）。
        </p>
        {server && (
          <p className={server === "ok" ? "sync-pill sync-ok" : "sync-pill"}>
            {server === "ok" ? "已连接服务端：收藏与订阅会同步" : "仅本机保存：后端未连接，数据只在这台设备"}
          </p>
        )}
      </header>

      <p className="mine-export">
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() =>
            downloadText(
              exportFilename("nicheknow-my-data", "json"),
              JSON.stringify(exportAllData(), null, 2),
            )
          }
        >
          导出我的全部数据（.json）
        </button>
        <span className="muted">本机备份，换设备时给开发看也方便。</span>
      </p>

      <p className="mine-export">
        <label className="btn btn-ghost btn-sm" htmlFor="import-file">
          从备份恢复（.json）
        </label>
        <input
          id="import-file"
          type="file"
          accept="application/json,.json"
          className="visually-hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            const MAX_IMPORT_BYTES = 10 * 1024 * 1024;
            if (file.size > MAX_IMPORT_BYTES) {
              window.alert(
                `这个文件有 ${(file.size / 1024 / 1024).toFixed(1)} MB，超过 10 MB 上限；请确认选的是备份文件。`,
              );
              e.target.value = "";
              return;
            }
            void file.text().then((text) => {
              const result = importAllData(text);
              if (!result.ok) {
                window.alert(result.error ?? "恢复失败");
                return;
              }
              const { subscriptions, guideFavorites, reports, appeals } = result.imported;
              window.alert(
                `已恢复：订阅 ${subscriptions} · 收藏指南 ${guideFavorites} · 反馈 ${reports} · 申诉 ${appeals}` +
                  (result.skippedFavorites
                    ? `\n收藏的 ${result.skippedFavorites} 条内容没有恢复：备份里只有摘要，请用文件里的原文链接重新收藏。`
                    : ""),
              );
              window.location.reload();
            });
            e.target.value = "";
          }}
        />
        <span className="muted">换设备或清缓存后用得上。</span>
      </p>

      <div className="tabs" role="tablist" aria-label="我的内容">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={tab === item.key}
            className="tab"
            data-active={tab === item.key}
            onClick={() => setTab(item.key)}
          >
            {item.label}
            <span className="tab-count">
              {item.key === "favorites"
                ? favorites.length
                : item.key === "reminders"
                  ? notifications.filter((n) => n.status !== "read").length
                  : item.key === "subscriptions"
                    ? subscriptions.length
                    : item.key === "appeals"
                      ? appeals.length
                      : reports.length}
            </span>
          </button>
        ))}
      </div>

      {tab === "guides" && (
        <section>
          <p className="page-sub">
            最多收藏 {guideFavoriteLimit()} 条，超出时自动丢最旧的一条。
          </p>
          {pending > 0 ? (
            <p className="sync-hint">
              {pending} 条收藏还没同步到服务端，
              <button
                type="button"
                className="link-btn"
                onClick={async () => {
                  const left = await flushGuideFavorites();
                  setPending(left);
                }}
              >
                重试
              </button>
            </p>
          ) : null}
          {guideFavs.length === 0 ? (
            <p className="empty-sub">
              还没有收藏指南。去 <Link href="/guides">办事指南</Link> 挑一条，点「☆ 收藏这条」。
            </p>
          ) : (
            <ul className="sub-list">
              {guideFavs.map((g) => (
                <li key={g.slug} className="sub-row">
                  <Link href={`/guides/${g.slug}`} className="sub-title">
                    {g.title}
                  </Link>
                  <span className="sub-meta">
                    {g.dept}
                    {g.duration ? ` · ${g.duration}` : ""}
                    {g.favoritedAt ? ` · ${relativeTime(g.favoritedAt)}收藏` : ""}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {tab === "reminders" && (
        <section aria-label="提醒">
          <div className="filters" style={{ marginBottom: 14 }}>
            <button type="button" className="btn btn-ghost" onClick={() => void generateReminders()}>
              生成提醒
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => void exportCalendar()}>
              导出日历（.ics）
            </button>
            {hint && (
              <span className="sub-hint" role="status">
                {hint}
              </span>
            )}
          </div>

          {notifications.length === 0 ? (
            <div className="empty-state">
              <p>还没有提醒。</p>
              <p className="muted">
                提醒来自你的订阅：未来 24 小时内有符合条件的活动时，这里会出现一条消息，也可以一键加进手机日历。
              </p>
              <Link className="btn btn-primary" href="/calendar">
                看看日历
              </Link>
            </div>
          ) : (
            <ul className="sub-list">
              {notifications.map((note) => (
                <li key={note.id} className="sub-row" data-unread={note.status !== "read"}>
                  <div>
                    <p className="sub-title">
                      {note.title}
                      {note.status !== "read" && <span className="badge badge-status">未读</span>}
                    </p>
                    <p className="muted small">{note.body}</p>
                  </div>
                  {note.status !== "read" && (
                    <button type="button" className="btn btn-ghost" onClick={() => void readNotification(note.id)}>
                      标为已读
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {tab === "favorites" && (
        <div className="mine-search">
          <input
            type="search"
            className="mine-search-input"
            placeholder="在收藏里找标题、分类、校区"
            aria-label="搜索收藏"
            value={favKeyword}
            onChange={(e) => setFavKeyword(e.target.value)}
          />
          {(favNeedle || favCampus) && (
            <span className="mine-search-count">
              {visibleFavorites.length} / {favorites.length}
            </span>
          )}
        </div>
                {favCampusOptions.length > 1 && (
          <div className="filters" role="group" aria-label="按校区筛选收藏">
            <span className="filter-label">校区</span>
            <button
              type="button"
              className={favCampus ? "chip" : "chip chip-on"}
              aria-pressed={!favCampus}
              onClick={() => setFavCampus("")}
            >
              全部
            </button>
            {favCampusOptions.map((name) => (
              <button
                key={name}
                type="button"
                className={favCampus === name ? "chip chip-on" : "chip"}
                aria-pressed={favCampus === name}
                onClick={() => setFavCampus(favCampus === name ? "" : name)}
              >
                {name}
              </button>
            ))}
          </div>
        )}
<div className="mine-head">
          <p className="page-sub">
            条目收藏最多 100 条（超出时丢最旧的一条）；办事指南另算，见「收藏的指南」。
          </p>
          <div className="mine-head-actions">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() =>
                downloadText(
                  exportFilename("nicheknow-favorites"),
                  favoritesToMarkdown(favorites, guideFavorites, new Date()),
                )
              }
            >
              导出清单（.md）
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={favoriteEventCount === 0}
              title={
                favoriteEventCount === 0
                  ? "收藏里还没有带时间的活动"
                  : `把 ${favoriteEventCount} 场活动导出成日历`
              }
              onClick={() =>
                downloadText(
                  icsFilename(),
                  favoritesToIcs(favorites),
                  "text/calendar;charset=utf-8",
                )
              }
            >
              导出日程（.ics）
            </button>
          </div>
        </div>
        <section aria-label="我的收藏">
          {visibleFavorites.length === 0 ? (
            needle ? (
              <div className="empty-state">
                <p>收藏里没有包含「{keyword}」的条目。</p>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setFavKeyword("")}>
                  清空搜索
                </button>
              </div>
            ) : (
            <div className="empty-state">
              <p>还没有收藏。</p>
              <p className="muted">在任意信息卡片或详情页点右下角的 ☆ 就能收进来。</p>
              <div className="suggest">
                <p className="suggest-title">先看看这些</p>
                {suggestedGuides.length > 0 && (
                  <ul className="suggest-list">
                    {suggestedGuides.map((g) => (
                      <li key={g.slug}>
                        <Link href={`/guides/${g.slug}`}>{g.title}</Link>
                        <span className="muted small"> · {g.dept}</span>
                      </li>
                    ))}
                  </ul>
                )}
                <div className="suggest-links">
                  <Link className="btn btn-primary btn-sm" href="/guides">
                    办事指南
                  </Link>
                  <Link className="btn btn-ghost btn-sm" href="/updates">
                    最近更新
                  </Link>
                </div>
              </div>
            </div>
          )
          ) : (
            <div className="fav-groups">
              {favoriteGroups.map((group) => (
                <section key={group.slug} className="fav-group">
                  <h2 className="fav-group-head">
                    {group.name}
                    <span className="fav-group-count">{group.items.length} 条</span>
                  </h2>
                  <ul className="item-list">
                    {group.items.map((fav) => (
                      <ItemCard key={fav.item.id} item={fav.item} />
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "subscriptions" && (
        <section aria-label="我的订阅">
          <div className="mine-search">
            <input
              type="search"
              className="mine-search-input"
              placeholder="在订阅里找分类、校区、关键词"
              aria-label="搜索订阅"
              value={subKeyword}
              onChange={(e) => setSubKeyword(e.target.value)}
            />
            {subNeedle && (
              <span className="mine-search-count">
                {visibleSubscriptions.length} / {subscriptions.length}
              </span>
            )}
          </div>
          {subscriptions.length > 0 && (
            <div className="filters" role="group" aria-label="收藏排序">
          <span className="filter-label">排序</span>
          <button
            type="button"
            className={favSort === "favorited" ? "chip chip-on" : "chip"}
            aria-pressed={favSort === "favorited"}
            onClick={() => setFavSort("favorited")}
          >
            最近收藏
          </button>
          <button
            type="button"
            className={favSort === "starts" ? "chip chip-on" : "chip"}
            aria-pressed={favSort === "starts"}
            onClick={() => setFavSort("starts")}
          >
            最近活动
          </button>
        </div>
        <div className="mine-head">
              <p className="page-sub">
                共 {subscriptions.length} 个订阅；取消后不再收到提醒，已收藏的内容不受影响。
              </p>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={cancellingAll}
                onClick={() => void cancelAllSubscriptions()}
              >
                {cancellingAll ? "正在取消…" : "全部取消"}
              </button>
            </div>
          )}
          {visibleSubscriptions.length === 0 && subscriptions.length > 0 && subNeedle ? (
            <div className="empty-state">
              <p>订阅里没有包含「{subKeyword}」的条目。</p>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setSubKeyword("")}>
                清空搜索
              </button>
            </div>
          ) : subscriptions.length === 0 ? (
            <div className="empty-state">
              <p>还没有订阅。</p>
              <p className="muted">在分类页点「订阅更新」，有新信息时就能收到提醒。</p>
              <div className="suggest">
                <p className="suggest-title">常被订阅的分类</p>
                <div className="suggest-links">
                  {SUGGESTED_CATEGORIES.map((cat) => (
                    <Link key={cat.slug} className="chip" href={`/category/${cat.slug}`}>
                      {cat.name}
                    </Link>
                  ))}
                </div>
                <p className="suggest-title">或者先看看</p>
                <div className="suggest-links">
                  <Link className="btn btn-primary btn-sm" href="/updates">
                    最近更新
                  </Link>
                  <Link className="btn btn-ghost btn-sm" href="/calendar">
                    活动日历
                  </Link>
                </div>
              </div>
            </div>
          ) : (
            <div className="fav-groups">
              {subscriptionGroups.map((group) => (
                <section key={group.key} className="fav-group">
                  <h2 className="fav-group-head">
                    {group.name}
                    <span className="fav-group-count">{group.items.length} 个</span>
                  </h2>
                  <ul className="sub-list">
                    {group.items.map((sub) => (
                      <li key={sub.id} className="sub-row">
                        <div>
                          <p className="sub-title">{highlightKeyword(sub.title, sub.keyword)}</p>
                          <p className="muted small">
                            {sub.frequency === "instant"
                              ? "即时"
                              : sub.frequency === "weekly"
                                ? "每周汇总"
                                : "每日汇总"}
                            {sub.createdAt ? ` · 订阅于 ${sub.createdAt.slice(0, 10)}` : ""}
                          </p>
                        </div>
                        <button
                          type="button"
                          className="btn btn-ghost"
                          onClick={() => void dropSubscription(sub.id)}
                        >
                          取消订阅
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "reports" && (
        <section aria-label="反馈记录">
          {reports.length === 0 ? (
            <div className="empty-state">
              <p>还没有提交过反馈。</p>
              <p className="muted">在详情页点「反馈」可以报告信息有误或已过期。</p>
            </div>
          ) : (
            <ul className="sub-list">
              {reports.map((report) => (
                <li key={report.id} className="sub-row">
                  <div>
                    <p className="sub-title">
                      {REASON_LABEL[report.reason] ?? report.reason}
                      <span className="badge badge-status">{report.status === "open" ? "处理中" : report.status}</span>
                    </p>
                    {report.detail && <p className="muted small">{report.detail}</p>}
                    <p className="muted small">
                      受理编号 {report.id}
                      {report.createdAt ? ` · ${report.createdAt.slice(0, 16).replace("T", " ")}` : ""}
                    </p>
                  </div>
                  <Link className="btn btn-ghost" href={`/item/${report.itemId}`}>
                    查看条目
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {tab === "appeals" && (
        <section aria-label="我的申诉">
          <form className="report-form" onSubmit={sendAppeal} style={{ marginBottom: 18 }}>
            <p className="muted small">
              条目被隐藏或下线后，可以在 7 天内提交一次申诉。请说明为什么应当恢复，附上能自证的链接更好。
            </p>
            <label className="field">
              <span>条目编号</span>
              <input
                value={appealItem}
                onChange={(event) => setAppealItem(event.target.value)}
                placeholder="例如 evt-1004"
                required
              />
            </label>
            <label className="field">
              <span>申诉理由（10–500 字）</span>
              <textarea
                rows={4}
                value={appealReason}
                onChange={(event) => setAppealReason(event.target.value)}
                placeholder="这条信息由学院官方发布，时间地点经核实无误……"
                required
              />
            </label>
            <label className="field">
              <span>证据链接（可选）</span>
              <input
                value={appealEvidence}
                onChange={(event) => setAppealEvidence(event.target.value)}
                placeholder="https://…"
              />
            </label>
            <button type="submit" className="btn btn-primary">
              提交申诉
            </button>
            {appealHint && (
              <span className="sub-hint" role="status">
                {appealHint}
              </span>
            )}
          </form>

          {appeals.length === 0 ? (
            <div className="empty-state">
              <p>还没有申诉记录。</p>
              <p className="muted">只有被隐藏或下线的条目才能申诉，处理结果会在这里显示。</p>
            </div>
          ) : (
            <ul className="sub-list">
              {appeals.map((appeal) => (
                <li key={appeal.id} className="sub-row" data-unread={appeal.status === "pending"}>
                  <div>
                    <p className="sub-title">
                      {appeal.itemTitle || appeal.itemId}
                      <span className="badge badge-status">
                        {appeal.status === "pending" ? "待复核" : appeal.status === "accepted" ? "已受理" : "已驳回"}
                      </span>
                    </p>
                    <p className="muted small">{appeal.reason}</p>
                    {appeal.resolutionNote && (
                      <p className="muted small">处理说明：{appeal.resolutionNote}</p>
                    )}
                    <p className="muted small">
                      申诉编号 {appeal.id}
                      {appeal.createdAt ? ` · ${appeal.createdAt.slice(0, 16).replace("T", " ")}` : ""}
                    </p>
                  </div>
                  <Link className="btn btn-ghost" href={`/item/${appeal.itemId}`}>
                    查看条目
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {!ready && <p className="muted small">加载中…</p>}    </div>
  );
}
