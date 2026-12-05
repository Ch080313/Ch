import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CAMPUSES, categoryBySlug, formatDate, type CampusSlug } from "@nicheknow/shared";
import { getItems } from "@/lib/api";
import { getGuides } from "@/lib/guides";

type Props = { params: Promise<{ slug: string }> };

function campusOf(slug: string) {
  return CAMPUSES.find((item) => item.slug === slug);
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const campus = campusOf(slug);
  if (!campus) return { title: "校区" };
  return {
    title: `${campus.name}校区 · 活动与通知`,
    description: `${campus.name}校区的近期活动、通知与办事指南，来自东南大学官方与院系渠道。`,
    alternates: { canonical: `/campus/${campus.slug}` },
  };
}

export default async function CampusDetailPage({ params }: Props) {
  const { slug } = await params;
  const campus = campusOf(slug);
  if (!campus) notFound();

  const [items, guides] = await Promise.all([
    getItems({ campus: campus.slug as CampusSlug, pageSize: 12 }),
    getGuides({ campus: campus.slug, pageSize: 6 }),
  ]);

  return (
    <div className="container">
      <div className="page-head">
        <p className="crumb">
          <Link href="/campus">按校区</Link> / {campus.name}
        </p>
        <h1 className="page-title">{campus.name}校区</h1>
        <p className="page-sub">
          {items.length} 条近期内容
          {guides.length ? `，${guides.length} 条办事指南` : ""}
        </p>
      </div>

      {guides.length ? (
        <section className="section" aria-label="本校区办事指南">
          <div className="section-head">
            <h2>在本校区能办的事</h2>
            <Link className="more" href={`/guides?campus=${campus.slug}`}>
              全部指南
            </Link>
          </div>
          <ul className="guide-grid">
            {guides.map((guide) => (
              <li key={guide.slug}>
                <Link className="guide-card" href={`/guides/${guide.slug}`}>
                  <span className="guide-title">{guide.title}</span>
                  <span className="guide-dept">{guide.dept}</span>
                  {guide.summary ? <span className="guide-summary">{guide.summary}</span> : null}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="section" aria-label="本校区近期内容">
        <div className="section-head">
          <h2>近期活动与通知</h2>
          <Link className="more" href={`/search?campus=${campus.slug}&sort=latest`}>
            在搜索里继续筛
          </Link>
        </div>
        {items.length ? (
          <ul className="item-list">
            {items.map((item) => (
              <li key={item.id} className="item-card">
                <div className="item-main">
                  <Link className="item-title" href={`/item/${item.id}`}>
                    {item.title}
                  </Link>
                  <p className="item-meta">
                    {categoryBySlug(item.category)?.name ?? item.category}
                    {item.venue ? ` · ${item.venue}` : ""}
                    {item.startsAt ? ` · ${formatDate(item.startsAt)}` : ""}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">这个校区暂时没有新的内容。</p>
        )}
      </section>
    </div>
  );
}
