"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { ItemCard } from "@/components/item-card";
import {
  localReports,
  loadFavorites,
  loadSubscriptions,
  removeSubscription,
  type FavoriteView,
  type ReportView,
  type SubscriptionView,
} from "@/lib/me";

type Tab = "favorites" | "subscriptions" | "reports";

const TABS: { key: Tab; label: string }[] = [
  { key: "favorites", label: "我的收藏" },
  { key: "subscriptions", label: "我的订阅" },
  { key: "reports", label: "反馈记录" },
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
  const [favorites, setFavorites] = useState<FavoriteView[]>([]);
  const [subscriptions, setSubscriptions] = useState<SubscriptionView[]>([]);
  const [reports, setReports] = useState<ReportView[]>([]);
  const [ready, setReady] = useState(false);

  const refresh = async () => {
    const [fav, subs] = await Promise.all([loadFavorites(), loadSubscriptions()]);
    setFavorites(fav);
    setSubscriptions(subs);
    setReports(localReports());
    setReady(true);
  };

  useEffect(() => {
    void refresh();
  }, []);

  const dropSubscription = async (id: string) => {
    await removeSubscription(id);
    setSubscriptions((prev) => prev.filter((s) => s.id !== id));
  };

  return (
    <div className="container page">
      <header className="page-head">
        <h1>我的</h1>
        <p className="muted">
          收藏、订阅与反馈都记在这台设备的浏览器里（匿名标识，不需要登录，也不采集设备指纹）。
        </p>
      </header>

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
                : item.key === "subscriptions"
                  ? subscriptions.length
                  : reports.length}
            </span>
          </button>
        ))}
      </div>

      {tab === "favorites" && (
        <section aria-label="我的收藏">
          {favorites.length === 0 ? (
            <div className="empty-state">
              <p>还没有收藏。</p>
              <p className="muted">在任意信息卡片或详情页点右下角的 ☆ 就能收进来。</p>
              <Link className="btn btn-primary" href="/">
                去逛逛
              </Link>
            </div>
          ) : (
            <ul className="item-list">
              {favorites.map((fav) => (
                <ItemCard key={fav.item.id} item={fav.item} />
              ))}
            </ul>
          )}
        </section>
      )}

      {tab === "subscriptions" && (
        <section aria-label="我的订阅">
          {subscriptions.length === 0 ? (
            <div className="empty-state">
              <p>还没有订阅。</p>
              <p className="muted">在分类页点「订阅更新」，有新信息时就能收到提醒。</p>
              <Link className="btn btn-primary" href="/">
                去挑一个分类
              </Link>
            </div>
          ) : (
            <ul className="sub-list">
              {subscriptions.map((sub) => (
                <li key={sub.id} className="sub-row">
                  <div>
                    <p className="sub-title">{sub.title}</p>
                    <p className="muted small">
                      {sub.frequency === "instant" ? "即时" : sub.frequency === "weekly" ? "每周汇总" : "每日汇总"}
                      {sub.createdAt ? ` · 订阅于 ${sub.createdAt.slice(0, 10)}` : ""}
                    </p>
                  </div>
                  <button type="button" className="btn btn-ghost" onClick={() => void dropSubscription(sub.id)}>
                    取消订阅
                  </button>
                </li>
              ))}
            </ul>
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

      {!ready && <p className="muted small">加载中…</p>}
    </div>
  );
}
