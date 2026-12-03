import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import {
  campusName,
  categoryBySlug,
  formatDateTime,
  type Item,
} from "@nicheknow/shared";
import { FavoriteButton } from "@/components/favorite-button";
import { API_BASE, getItem } from "@/lib/api";

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const item = await getItem(id);
  if (!item) return { title: "内容不存在" };
  return {
    title: item.title,
    description: item.summary.slice(0, 80),
  };
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

export default async function ItemPage({ params }: Props) {
  const { id } = await params;
  const item: Item | undefined = await getItem(id);
  if (!item) notFound();

  const cat = categoryBySlug(item.category);

  return (
    <div className="container">
      <div className="filters" style={{ margin: "22px 0 0" }}>
        <Link className="chip" href={`/category/${item.category}`}>
          ← {cat?.name ?? "返回分类"}
        </Link>
      </div>

      <article className="detail">
        <div className="badges">
          <span className="badge badge-cat">{cat?.name}</span>
          {item.needSignup && <span className="badge badge-signup">需报名</span>}
          {item.isOfficial && <span className="badge badge-official">官方来源</span>}
          <span className="badge badge-campus">{campusName(item.campus)}</span>
        </div>

        <h1>{item.title}</h1>
        <p className="lede">{item.summary}</p>

        <dl className="detail-grid">
          <Row label={item.kind === "event" ? "活动时间" : "发布时间"}>
            {item.startsAt ? formatDateTime(item.startsAt) : formatDateTime(item.publishedAt)}
            {item.endsAt ? ` — ${formatDateTime(item.endsAt)}` : ""}
          </Row>
          <Row label="地点">{item.venue}</Row>
          <Row label="主办 / 发布单位">{item.organizer}</Row>
          <Row label="校区">{campusName(item.campus)}</Row>
          <Row label="来源">{item.sourceName}</Row>
          <Row label="标签">{item.tags.join(" · ")}</Row>
        </dl>

        <div className="actions">
          {item.needSignup && item.signupUrl && (
            <a className="btn btn-primary" href={item.signupUrl} target="_blank" rel="noreferrer">
              前往报名
            </a>
          )}
          <a className="btn btn-ghost" href={item.sourceUrl} target="_blank" rel="noreferrer">
            阅读原文
          </a>
          <FavoriteButton item={item} />
          {item.kind === "event" && item.startsAt && (
            <a className="btn btn-ghost" href={`${API_BASE}/v1/items/${encodeURIComponent(item.id)}.ics`}>
              加入日历
            </a>
          )}
          <Link className="btn btn-ghost" href={`/report?item=${encodeURIComponent(item.id)}`}>
            反馈
          </Link>
          <Link className="btn btn-ghost" href={`/search?q=${encodeURIComponent(item.title.slice(0, 8))}`}>
            找相似内容
          </Link>
        </div>

        <p className="notice-strip">
          本站只保留标题、摘要与原文链接，完整信息以发布单位原文为准。若信息有误或需下架，请见
          <Link href="/about#takedown" style={{ color: "var(--green-700)" }}>
            内容更正与下架
          </Link>
          。
        </p>
      </article>
    </div>
  );
}
