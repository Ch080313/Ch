import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CATEGORIES, categoryBySlug } from "@nicheknow/shared";
import { ItemCard } from "@/components/item-card";
import { SubscribeButton } from "@/components/subscribe-button";
import { getCategoryCards, getItems } from "@/lib/api";

type Props = {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ page?: string }>;
};

export async function generateStaticParams() {
  return CATEGORIES.map((c) => ({ slug: c.slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const cat = categoryBySlug(slug);
  if (!cat) return { title: "分类不存在" };
  return { title: cat.name, description: `${cat.name}：${cat.desc}。东南大学校园信息聚合。` };
}

export default async function CategoryPage({ params, searchParams }: Props) {
  const { slug } = await params;
  const { page: pageRaw } = await searchParams;
  const cat = categoryBySlug(slug);
  if (!cat) notFound();

  const page = Math.max(1, Number(pageRaw ?? "1") || 1);
  const [result, cards] = await Promise.all([
    getItems({ category: cat.slug, page, pageSize: 10 }),
    getCategoryCards(),
  ]);
  const fresh = cards.find((card) => card.slug === cat.slug)?.newThisWeek ?? 0;
  const totalPages = Math.max(1, Math.ceil(result.total / result.pageSize));

  return (
    <div className="container">
      <div className="page-head">
        <p style={{ color: "var(--green-700)", fontSize: 13, margin: "0 0 8px" }}>
          {cat.kind === "event" ? "活动" : "通知"} / {cat.name}
        </p>
        <h1 className="page-title">
          {cat.name}
          {fresh > 0 && (
            <span className="cat-fresh" title="最近 7 天新发布的条目数">
              本周 +{fresh}
            </span>
          )}
        </h1>
        <p className="page-lede">{cat.desc}</p>
      </div>

      <div className="result-head">
        <span>共 {result.total} 条</span>
        <span className="result-actions">
          <SubscribeButton category={cat.slug} />
          <span>
            第 {page} / {totalPages} 页
          </span>
        </span>
      </div>

      {result.items.length > 0 ? (
        <ul className="item-list">
          {result.items.map((item) => (
            <ItemCard key={item.id} item={item} />
          ))}
        </ul>
      ) : (
        <div className="empty">
          <strong>这个分类还没有内容</strong>
          采集器接入后会在这里出现最新条目。
        </div>
      )}

      {totalPages > 1 && (
        <div className="filters" style={{ marginTop: 24 }}>
          {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
            <Link
              key={p}
              className="chip"
              data-on={p === page}
              href={`/category/${cat.slug}?page=${p}`}
            >
              {p}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
