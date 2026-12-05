import type { Metadata } from "next";
import Link from "next/link";
import { GuideChecklist } from "@/components/guide-checklist";
import { GuideFavoriteButton } from "@/components/guide-favorite";
import { notFound } from "next/navigation";
import { categoryBySlug, formatDate, SITE_DOMAIN } from "@nicheknow/shared";
import { getGuide, getGuides, getRelatedItemsForGuide, getSiblings } from "@/lib/guides";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const guide = await getGuide(slug);
  if (!guide) return { title: "办事指南" };
  return {
    title: `${guide.title} · 办事指南`,
    description: guide.summary || `${guide.dept}｜${guide.venue}`,
    alternates: { canonical: `/guides/${guide.slug}` },
    openGraph: {
      type: "article",
      siteName: "泥车知道",
      title: guide.title,
      description: guide.summary,
      url: `https://${SITE_DOMAIN}/guides/${guide.slug}`,
    },
  };
}

export default async function GuidePage({ params }: Props) {
  const { slug } = await params;
  const guide = await getGuide(slug);
  if (!guide) notFound();

  // 办这件事之前，通常还要看一眼相关的通知与活动（如选课、缴费截止日）
  // 同一校区还有哪些事能顺手办掉（跨校区跑一趟的成本很高）
  const [related, siblings, campusGuides] = await Promise.all([
    getRelatedItemsForGuide(guide.slug, 4),
    getSiblings(guide.slug, 3),
    getGuides({ campus: guide.campus, pageSize: 6 }),
  ]);
  const sameCampus = campusGuides.items.filter((g) => g.slug !== guide.slug).slice(0, 3);
  const faq = guide.faq ?? [];

  const facts: Array<[string, string]> = [
    ["办理单位", guide.dept],
    ["地点", guide.venue],
    ["时间", guide.hours],
    ["电话", guide.phone],
    ["时长", guide.duration],
    ["费用", guide.fee],
  ].filter(([, value]) => Boolean(value)) as Array<[string, string]>;

  return (
    <div className="container">
      <div className="page-head">
        <p className="crumb">
          <Link href="/guides">办事指南</Link>
          <span aria-hidden="true"> / </span>
          <span>{guide.categoryName}</span>
        </p>
        <h1 className="page-title">{guide.title}</h1>
        <p className="page-lede">{guide.summary}</p>
      </div>

      <div className="guide-body">
        <section className="guide-facts" aria-label="办理信息">
          {facts.map(([label, value]) => (
            <div key={label} className="guide-fact">
              <span className="guide-fact-label">{label}</span>
              <span className="guide-fact-value">{value}</span>
            </div>
          ))}
        </section>

      <nav className="guide-toc" aria-label="本页导航">
        {guide.materials.length > 0 && (
          <a href="#materials">带什么</a>
        )}
        {guide.steps.length > 0 && <a href="#steps">怎么办</a>}
        {guide.faq && guide.faq.length > 0 && <a href="#faq">常见问题</a>}
        <a href="#fallback">办不成</a>
      </nav>

        <section className="guide-section" id="materials" aria-label="需要带什么">
          <h2>需要带什么</h2>
          {guide.materials.length > 0 ? (
            <GuideChecklist slug={guide.slug} materials={guide.materials} />
          ) : (
            <p className="guide-muted">没有特别要求，带上校园卡即可。</p>
          )}
        </section>

        <section className="guide-section" id="steps" aria-label="办理步骤">
          <h2>怎么办</h2>
          <ol className="guide-steps">
            {guide.steps.map((step, index) => (
              <li key={`${index}-${step}`}>
                <span className="guide-step-index">{index + 1}</span>
                <span className="guide-step-text">{step}</span>
              </li>
            ))}
          </ol>
        </section>

        {faq.length > 0 && (
          <section className="guide-section" id="faq" aria-label="常见问题">
            <h2>常见问题</h2>
            <div className="faq-list">
              {faq.map((item) => (
                <details className="faq-item" key={item.q}>
                  <summary className="faq-q">{item.q}</summary>
                  <p className="faq-a">{item.a}</p>
                </details>
              ))}
            </div>
          </section>
        )}
        {siblings.length ? (
          <section className="guide-section" aria-label="同一部门的其他指南">
            <h2>同一部门的其他指南</h2>
            <ul className="sibling-list">
              {siblings.map((item) => (
                <li key={item.slug}>
                  <Link href={`/guides/${item.slug}`}>{item.title}</Link>
                  <span className="sibling-meta">
                    {item.reason ?? ""}
                    {item.duration ? ` · ${item.duration}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        {sameCampus.length > 0 && (
          <section className="guide-section" aria-label="同校区还能办">
            <h2>同校区还能办</h2>
            <ul className="guide-links">
              {sameCampus.map((g) => (
                <li key={g.slug}>
                  <Link href={`/guides/${g.slug}`}>{g.title}</Link>
                  <span className="guide-link-meta">
                    {g.dept}
                    {g.duration ? ` · ${g.duration}` : ""}
                  </span>
                </li>
              ))}
            </ul>
            <p className="guide-note">
              都在{guide.campusName || guide.campus}，可以一趟办完。
              <Link href={`/guides?campus=${guide.campus}`}>看全部</Link>
            </p>
          </section>
        )}

        <section className="guide-section guide-fallback" id="fallback" aria-label="办不成怎么办">
          <h2>办不成怎么办</h2>
          <p className="fallback-lead">
            白跑一趟很常见：材料差一样、窗口临时没人、系统在升级。先别急着再跑一次——
          </p>
          <ul className="fallback-list">
            {guide.phone ? (
              <li>
                <strong>先打电话确认。</strong>
                <a href={`tel:${guide.phone.replace(/\s|-/g, "")}`}>{guide.phone}</a>
                （{guide.dept}），问清材料和窗口时间再出发。
              </li>
            ) : (
              <li>
                <strong>先查官方通知。</strong>本页电话待补，出发前请到{guide.dept}官网确认窗口时间。
              </li>
            )}
            <li>
              <strong>把情况告诉我们。</strong>
              <Link href={`/report?guide=${guide.slug}`}>反馈这条指南不准</Link>
              ，我们会尽快核对并更新。
            </li>
            {siblings.length ? (
              <li>
                <strong>看看同部门的其他指南。</strong>有些材料在办另一项时能一起开。
              </li>
            ) : null}
          </ul>
        </section>

        <section className="guide-section" aria-label="提醒">
          <h2>提醒</h2>
          <ul className="guide-tips">
            <li>节假日前后的办理时间可能调整，出发前建议先打上面的电话确认。</li>
            <li>材料以窗口要求为准；如果白跑一趟，欢迎回来告诉我们，我们会更新这条指南。</li>
            <li>
              本页是志愿者整理的示例，<strong>以官方最新公告为准</strong>。
              {guide.url ? (
                <>
                  {" "}
                  <a href={guide.url} rel="noreferrer noopener" target="_blank">
                    查看原文
                  </a>
                </>
              ) : null}
            </li>
          </ul>
        </section>
      </div>


      {faq.length > 0 && (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify({
              "@context": "https://schema.org",
              "@type": "FAQPage",
              mainEntity: faq.map((item) => ({
                "@type": "Question",
                name: item.q,
                acceptedAnswer: { "@type": "Answer", text: item.a },
              })),
            }).replace(/</g, "\\u003c"),
          }}
        />
      )}
      {related.length > 0 && (
        <section className="related" aria-label="相关通知与活动">
          <div className="section-head">
            <h2 className="section-title">相关通知与活动</h2>
            <Link className="more" href={`/search?q=${encodeURIComponent(guide.title.slice(0, 6))}`}>
              搜同类信息 →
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

      <div className="guide-actions">
        <GuideFavoriteButton
          guide={{ slug: guide.slug, title: guide.title, dept: guide.dept, duration: guide.duration }}
        />
        <Link className="btn btn-ghost" href="/guides">
          返回指南列表
        </Link>
        <Link className="btn btn-primary" href={`/report?guide=${guide.slug}`}>
          这条指南有问题
        </Link>
      </div>

      {guide.updatedAt ? (
        <p className="guide-muted guide-updated">最后更新：{guide.updatedAt}</p>
      ) : null}
    </div>
  );
}
