import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import {
  campusName,
  categoryBySlug,
  formatDate,
  distanceToStart,
  formatDateTime,
  isPast,
  SITE_DOMAIN,
  SITE_NAME,
  type Item,
} from "@nicheknow/shared";
import { FavoriteButton } from "@/components/favorite-button";
import { API_BASE, getItem, getNearbyItems, getRelatedGuides, getRelatedItems } from "@/lib/api";

type Props = { params: Promise<{ id: string }> };

const SITE_URL = `https://${SITE_DOMAIN}`;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const item = await getItem(id);
  if (!item) return { title: "内容不存在" };
  const description = item.summary.slice(0, 80);
  return {
    title: item.title,
    description,
    // 同一条目可能有多个入口（搜索参数、分享链接），统一指向规范地址
    alternates: { canonical: `/item/${item.id}` },
    openGraph: {
      type: item.kind === "event" ? "article" : "website",
      title: item.title,
      description,
      url: `${SITE_URL}/item/${item.id}`,
      siteName: SITE_NAME,
    },
  };
}

/** JSON-LD：让搜索结果带上时间、地点、主办方（富摘要）。 */
function structuredData(item: Item): string {
  const data: Record<string, unknown> = {
    "@context": "https://schema.org",
    "@type": item.kind === "event" ? "Event" : "Article",
    name: item.title,
    headline: item.title,
    description: item.summary,
    url: `${SITE_URL}/item/${item.id}`,
    inLanguage: "zh-CN",
  };
  if (item.kind === "event") {
    if (item.startsAt) data.startDate = item.startsAt;
    if (item.endsAt) data.endDate = item.endsAt;
    if (item.venue) data.location = { "@type": "Place", name: item.venue, address: item.venue };
    data.eventAttendanceMode = "https://schema.org/OfflineEventAttendanceMode";
  } else if (item.publishedAt) {
    data.datePublished = item.publishedAt;
  }
  if (item.organizer) data.organizer = { "@type": "Organization", name: item.organizer };
  if (item.sourceUrl) data.isBasedOn = item.sourceUrl;
  if (item.tags.length) data.keywords = item.tags.join(",");
  // 防 XSS：JSON-LD 里出现 `</script>` 会提前闭合标签
  return JSON.stringify(data).replace(/</g, "\\u003c");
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

  // 相关推荐与正文并行取，避免详情页串行等待两个接口
  const [related, guides, nearby] = await Promise.all([
    getRelatedItems(item.id, 4),
    getRelatedGuides(item.id, 3),
    getNearbyItems(item.id, 3),
  ]);

  const cat = categoryBySlug(item.category);

  return (
    <div className="container">
      <div className="filters" style={{ margin: "22px 0 0" }}>
        <Link className="chip" href={`/category/${item.category}`}>
          ← {cat?.name ?? "返回分类"}
        </Link>
      </div>

      <article className="detail">
        <script
          type="application/ld+json"
          // JSON.stringify 已转义 `<`，不会提前闭合 script
          dangerouslySetInnerHTML={{ __html: structuredData(item) }}
        />
        <div className="badges">
          <span className="badge badge-cat">{cat?.name}</span>
          {item.needSignup && <span className="badge badge-signup">需报名</span>}
          {item.isOfficial && <span className="badge badge-official">官方来源</span>}
          <span className="badge badge-campus">{campusName(item.campus)}</span>
        </div>

        <h1>{item.title}</h1>
        {isPast(item.startsAt) && <span className="badge badge-ended detail-ended">已结束</span>}
        <p className="lede">{item.summary}</p>

        <dl className="detail-grid">
          <Row label={item.kind === "event" ? "活动时间" : "发布时间"}>
            {item.startsAt ? formatDateTime(item.startsAt) : formatDateTime(item.publishedAt)}
            {distanceToStart(item.startsAt) ? (
              <span className="countdown"> · {distanceToStart(item.startsAt)}</span>
            ) : null}
            {item.endsAt ? ` — ${formatDateTime(item.endsAt)}` : ""}
          </Row>
          <Row label="地点">{item.venue}</Row>
          <Row label="主办 / 发布单位">{item.organizer}</Row>
          <Row label="校区">{campusName(item.campus)}</Row>
          <Row label="来源">
            {item.sourceId ? (
              <Link className="source-link" href={`/sources/${item.sourceId}`}>
                {item.sourceName}
                <span aria-hidden="true"> →</span>
              </Link>
            ) : (
              item.sourceName
            )}
          </Row>
          <Row label="标签">{item.tags.join(" · ")}</Row>
        </dl>

        <div className="actions">
          {item.needSignup && item.signupUrl && (
            <a className="btn btn-primary" href={item.signupUrl} target="_blank" rel="noreferrer">
              前往报名
            </a>
          )}
          <a className="btn btn-ghost" href={item.sourceUrl} target="_blank" rel="noopener noreferrer nofollow">
            阅读原文
          </a>
          <FavoriteButton item={item} />
          {item.kind === "event" && item.startsAt && (
            <a className="btn btn-ghost" href={`${API_BASE}/v1/items/${encodeURIComponent(item.id)}.ics`}>
              加入日历
            </a>
          )}
          <Link className="btn btn-ghost" href={`/report?item=${encodeURIComponent(item.id)}&reason=wrong`}>
            信息有误？
          </Link>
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

      {related.length > 0 && (
        <section className="related" aria-label="相关条目">
          <div className="section-head">
            <h2 className="section-title">相关条目</h2>
            <Link className="more" href={`/category/${item.category}`}>
              查看更多 {cat?.name ?? ""} →
            </Link>
          </div>
          <ul className="related-list">
            {related.map((entry) => (
              <li key={entry.id}>
                <Link className="related-title" href={`/item/${entry.id}`}>
                  {entry.title}
                </Link>
                <span className="related-meta">
                  {entry.reason ? `${entry.reason} · ` : ""}
                  {categoryBySlug(entry.category)?.name ?? ""} ·{" "}
                  {formatDate(entry.startsAt ?? entry.publishedAt)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {nearby.length > 0 && (
        <section className="related" aria-label="同校区还有什么">
          <div className="section-head">
            <h2 className="related-heading">同校区还有什么</h2>
            <Link className="more" href={`/search?campus=${item.campus}`}>
              {campusName(item.campus)}全部
            </Link>
          </div>
          <ul className="related-list">
            {nearby.map((entry) => (
              <li key={entry.id}>
                <Link className="related-title" href={`/item/${entry.id}`}>
                  {entry.title}
                </Link>
                <span className="related-meta">
                  {entry.reason}
                  {entry.startsAt ? ` · ${formatDate(entry.startsAt)}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {guides.length > 0 && (
        <section className="related" aria-label="相关办事指南">
          <div className="section-head">
            <h2 className="section-title">相关办事指南</h2>
            <Link className="more" href="/guides">
              全部指南 →
            </Link>
          </div>
          <ul className="related-list">
            {guides.map((entry) => (
              <li key={entry.slug}>
                <Link className="related-title" href={`/guides/${entry.slug}`}>
                  {entry.title}
                </Link>
                <span className="related-meta">
                  {entry.reason ? `${entry.reason} · ` : ""}
                  {entry.summary || entry.categoryName}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
