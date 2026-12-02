import Link from "next/link";
import { CATEGORIES } from "@nicheknow/shared";
import { SearchBox } from "@/components/search-box";
import { ItemCard } from "@/components/item-card";
import { getCategoryCounts, getItems } from "@/lib/api";

const HOT = ["讲座", "奖学金", "选课", "校车", "社团招新", "简历"];

export default async function HomePage() {
  const [counts, all] = await Promise.all([
    getCategoryCounts(),
    getItems({ pageSize: 60 }),
  ]);

  const events = all.items.filter((i) => i.kind === "event").slice(0, 4);
  const notices = all.items.filter((i) => i.kind === "notice").slice(0, 4);

  return (
    <>
      <section className="hero">
        <div className="container">
          <span className="hero-kicker">止于至善 · 信息也该如此</span>
          <h1>
            东大的活动与通知，<em>搜一次就够</em>
          </h1>
          <p>
            讲座、社团、文体、就业、教务、奖学金、办事指南——12 类信息来自机构公众号与学校官网，
            按校区、时间、是否需报名筛选，关键词、简称、错别字都能找到。
          </p>

          <SearchBox />

          <div className="hot">
            <span>大家在搜：</span>
            {HOT.map((k) => (
              <Link key={k} href={`/search?q=${encodeURIComponent(k)}`}>
                {k}
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>按分类浏览</h2>
            <Link className="more" href="/category/lectures">
              12 个分类
            </Link>
          </div>
          <div className="cat-grid">
            {CATEGORIES.map((c) => (
              <Link
                key={c.slug}
                className="cat-card"
                href={`/category/${c.slug}`}
                style={{ borderTopColor: c.color }}
              >
                <span className="cat-name">{c.name}</span>
                <span className="cat-desc">{c.desc}</span>
                <span className="cat-count">{counts[c.slug] ?? 0} 条</span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>近期活动</h2>
            <Link className="more" href="/category/arts">
              查看全部活动
            </Link>
          </div>
          <ul className="item-list">
            {events.map((item) => (
              <ItemCard key={item.id} item={item} />
            ))}
          </ul>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <h2>最新通知</h2>
            <Link className="more" href="/category/campus">
              查看全部通知
            </Link>
          </div>
          <ul className="item-list">
            {notices.map((item) => (
              <ItemCard key={item.id} item={item} />
            ))}
          </ul>
        </div>
      </section>
    </>
  );
}
