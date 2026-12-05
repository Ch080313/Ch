import type { Metadata } from "next";
import Link from "next/link";
import { CAMPUSES, CATEGORIES } from "@nicheknow/shared";
import { getDepts, getGuides } from "@/lib/guides";

export const metadata: Metadata = {
  title: "办事指南",
  description: "学生证补办、宿舍报修、成绩单打印、医保报销……东南大学常见办事流程：去哪办、带什么、几步、多久。",
};

type Params = {
  q?: string;
  category?: string;
  campus?: string;
  dept?: string;
  sort?: string;
  page?: string;
};

const SORTS = [
  { key: "recent", label: "最近更新" },
  { key: "fast", label: "最快办结" },
] as const;

const CATEGORY_NAME = new Map(CATEGORIES.map((c) => [c.slug, c.name]));
const CAMPUS_NAME = new Map(CAMPUSES.map((c) => [c.slug, c.name]));

function chipHref(params: Params, patch: Partial<Params>): string {
  const next = { ...params, ...patch, page: undefined };
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(next)) {
    if (v) qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `/guides?${s}` : "/guides";
}

function formatMinutes(total: number): string {
  if (total <= 1) return "当场办完";
  if (total < 60) return `${total} 分钟`;
  if (total < 480) return `${Math.round(total / 60)} 小时`;
  return `${Math.round(total / 480)} 个工作日`;
}

export default async function GuidesPage({
  searchParams,
}: {
  searchParams: Promise<Params>;
}) {
  const sp = await searchParams;
  const q = (sp.q ?? "").trim();
  const category = CATEGORIES.some((c) => c.slug === sp.category) ? sp.category : undefined;
  const campus = CAMPUSES.some((c) => c.slug === sp.campus) ? sp.campus : undefined;
  const sort = SORTS.some((s) => s.key === sp.sort) ? (sp.sort as "recent" | "fast") : "recent";
  const deptParam = (sp.dept ?? "").trim();
  const [result, depts] = await Promise.all([
    getGuides({ q, category, campus, dept: deptParam || undefined, sort, page, pageSize: 10 }),
    getDepts(),
  ]);
  const dept = depts.some((d) => d.dept === deptParam) ? deptParam : undefined;
  const page = Math.max(1, Number(sp.page ?? "1") || 1);

  const totalPages = Math.max(1, Math.ceil(result.total / result.pageSize));

  // 没有关键词、没有指定部门、且在第一页时，按部门分组——服务大厅按窗口办事，
  // 用户找的是「学生工作部管什么」，而不是第 3 条指南是谁发的。
  const grouped =
    !q && !dept && page === 1
      ? Array.from(
          result.items.reduce((map, guide) => {
            const key = guide.dept || "其他";
            const bucket = map.get(key) ?? [];
            bucket.push(guide);
            map.set(key, bucket);
            return map;
          }, new Map<string, typeof result.items>()),
        )
          .map(([key, items]) => ({ dept: key, items }))
          .sort((a, b) => b.items.length - a.items.length || a.dept.localeCompare(b.dept))
      : null;

  return (
    <div className="container">
      <div className="page-head">
        <h1 className="page-title">办事指南</h1>
        <p className="page-lede">
          去哪办、带什么、几步能办完、要花多少钱——把学校通知里没写清楚的那部分补上。
        </p>
        <form className="guide-search" action="/guides" method="get">
          <input
            type="search"
            name="q"
            defaultValue={q}
            placeholder="搜「补办学生证」「成绩单」…"
            aria-label="搜索办事指南"
          />
          <button type="submit">搜索</button>
        </form>
      </div>

      <div className="filters">
        <span className="label">分类</span>
        <Link className="chip" data-on={!category} href={chipHref(sp, { category: undefined })}>
          全部
        </Link>
        {CATEGORIES.map((c) => (
          <Link
            key={c.slug}
            className="chip"
            data-on={category === c.slug}
            href={chipHref(sp, { category: category === c.slug ? undefined : c.slug })}
          >
            {c.name}
          </Link>
        ))}
      </div>

      <div className="filters">
        <span className="label">校区</span>
        <Link className="chip" data-on={!campus} href={chipHref(sp, { campus: undefined })}>
          全部
        </Link>
        {CAMPUSES.map((c) => (
          <Link
            key={c.slug}
            className="chip"
            data-on={campus === c.slug}
            href={chipHref(sp, { campus: campus === c.slug ? undefined : c.slug })}
          >
            {c.name}
          </Link>
        ))}
      </div>

      <div className="filters">
        <span className="label">排序</span>
        {SORTS.map((s) => (
          <Link
            key={s.key}
            className="chip"
            data-on={sort === s.key}
            href={chipHref(sp, { sort: s.key === "recent" ? undefined : s.key })}
          >
            {s.label}
          </Link>
        ))}
        <span className="hint">按「多久能办完」估的；同一句里有多个时限时取最短</span>
      </div>

      {depts.length > 1 ? (
        <div className="filters">
          <span className="label">部门</span>
          <Link className="chip" data-on={!dept} href={chipHref(sp, { dept: undefined })}>
            全部
          </Link>
          {depts.slice(0, 8).map((row) => (
            <Link
              key={row.dept}
              className="chip"
              data-on={dept === row.dept}
              href={chipHref(sp, { dept: row.dept })}
            >
              {row.dept}
              <span className="chip-count">{row.count}</span>
            </Link>
          ))}
        </div>
      ) : null}

      <div className="result-head">
        <span>
          共 {result.total} 条{q ? ` · 关键词「${q}」` : ""}{dept ? ` · ${dept}` : ""}{sort === "fast" ? " · 按办理时长" : ""}
        </span>
        <span>
          第 {page} / {totalPages} 页
        </span>
      </div>

      {result.items.length > 0 ? (
        <div className="guide-groups">
          {(grouped ?? [{ dept: "", items: result.items }]).map((group) => (
            <section className="guide-group" key={group.dept || "all"}>
              {group.dept ? (
                <h2 className="guide-group-head">
                  {group.dept}
                  <span className="guide-group-count">{group.items.length} 条</span>
                </h2>
              ) : null}
              <ul className="guide-list">
                {group.items.map((guide) => (
                  <li key={guide.id}>
                    <Link className="guide-card" href={`/guides/${guide.slug}`}>
                      <span className="guide-card-head">
                        <strong>{guide.title}</strong>
                        <span className="badge badge-kind">
                          {CATEGORY_NAME.get(guide.category) ?? ""}
                        </span>
                      </span>
                      <span className="guide-card-summary">
                        {guide.duration ? (
                          <span
                            className="duration-badge"
                            title={
                              guide.durationMinutes
                                ? `约 ${formatMinutes(guide.durationMinutes)}`
                                : "办理时长"
                            }
                          >
                            {guide.duration}
                          </span>
                        ) : null}
                        {guide.summary}
                      </span>
                      <span className="guide-card-foot">
                        <span>{guide.dept}</span>
                        <span>
                          {CAMPUS_NAME.get(guide.campus) ?? ""}
                          {guide.venue ? ` · ${guide.venue}` : ""}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      ) : (
        <div className="empty">
          <strong>{q ? `还没有「${q}」相关的办事指南` : "这个条件下还没有办事指南"}</strong>

          {dept || campus || category ? (
            <p className="relax-line">
              当前筛选可能太窄：
              {dept ? (
                <Link className="chip chip-ghost" href={chipHref(sp, { dept: undefined, page: undefined })}>
                  去掉「{dept}」
                </Link>
              ) : null}
              {campus ? (
                <Link className="chip chip-ghost" href={chipHref(sp, { campus: undefined, page: undefined })}>
                  去掉校区筛选
                </Link>
              ) : null}
              {category ? (
                <Link className="chip chip-ghost" href={chipHref(sp, { category: undefined, page: undefined })}>
                  去掉分类
                </Link>
              ) : null}
            </p>
          ) : null}

          <p>
            常见入口：
            <Link href="/guides?dept=%E5%AD%A6%E7%94%9F%E5%B7%A5%E4%BD%9C%E9%83%A8">学生工作部</Link>
            {" · "}
            <Link href="/guides?sort=fast">办得最快的</Link>
            {" · "}
            <Link href="/guides">全部指南</Link>
          </p>
          <p>
            指南来自学校公开的办事流程。没找到你要办的事？欢迎
            <Link href="/report" style={{ color: "var(--green-700)" }}>
              提交你遇到的流程
            </Link>
            ，我们会补上。
          </p>
        </div>
      )}

      {totalPages > 1 && (
        <div className="filters" style={{ marginTop: 24 }}>
          {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
            <Link
              key={p}
              className="chip"
              data-on={p === page}
              href={chipHref(sp, { page: String(p) })}
            >
              {p}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
