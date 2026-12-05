import type { Metadata } from "next";
import Link from "next/link";

import { ReportForm } from "@/components/report-form";
import { getItem } from "@/lib/api";

export const metadata: Metadata = {
  title: "反馈与纠错 · 泥车知道",
  description: "发现信息有误、过期或侵权？在这里反馈，我们 48 小时内核实处理。",
  robots: { index: false },
};

export default async function ReportPage({
  searchParams,
}: {
  searchParams: Promise<{ item?: string; reason?: string }>;
}) {
  const { item: itemId, reason } = await searchParams;
  const item = itemId ? await getItem(itemId) : null;

  return (
    <div className="container page">
      <nav className="breadcrumb" aria-label="当前位置">
        <Link href="/">首页</Link>
        <span aria-hidden>›</span>
        <span>反馈与纠错</span>
      </nav>

      <header className="page-head">
        <h1>反馈与纠错</h1>
        <p className="muted">
          校园信息聚合难免有偏差。发现时间、地点、主办方写错，或内容已过期、涉及版权，都可以告诉我们。
        </p>
      </header>

      {item ? (
        <ReportForm itemId={item.id} itemTitle={item.title} initialReason={reason} />
      ) : (
        <div className="empty-state">
          <p>没有指定要反馈的信息。</p>
          <p className="muted">请先打开某条信息的详情页，再点「反馈」；也可以直接搜索你想更正的内容。</p>
          <p>
            <Link className="btn btn-primary" href="/">
              去搜索
            </Link>
          </p>
        </div>
      )}
    </div>
  );
}
