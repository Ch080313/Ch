import Link from "next/link";
import { CATEGORIES, SITE_NAME } from "@nicheknow/shared";

export function SiteFooter() {
  const year = new Date().getFullYear();
  // 站内接口与页面同源部署时用相对路径；本地开发/分离部署时走 NEXT_PUBLIC_API_BASE
  const apiBase = process.env.NEXT_PUBLIC_API_BASE ?? "";

  return (
    <footer className="site-footer">
      <div className="container">
        <div className="footer-inner">
          <div>
            <div className="footer-brand">
              泥车知道<span className="dot" aria-hidden="true" />
            </div>
            <p style={{ marginTop: 10 }}>
              东南大学校园信息聚合。把讲座、社团、文体、就业、教务、奖学金等 12 类信息收拢到一处，
              用一套懂东大的搜索让你三秒内找到。
            </p>
            <p style={{ marginTop: 8 }}>本站为非官方公益项目，与东南大学无隶属关系。</p>
          </div>

          <div>
            <h3>浏览</h3>
            <ul>
              {CATEGORIES.slice(0, 6).map((c) => (
                <li key={c.slug}>
                  <Link href={`/category/${c.slug}`}>{c.name}</Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3>说明</h3>
            <ul>
              <li>
                <Link href="/about">关于本站与数据来源</Link>
              </li>
              <li>
                <Link href="/about#takedown">内容更正与下架</Link>
              </li>
              <li>
                <Link href="/about#privacy">隐私与 Cookie</Link>
              </li>
              <li>
                {/* 零成本的「推送」：用户丢进任意 RSS 阅读器即可收更新 */}
                <a href={`${apiBase}/v1/feeds/rss.xml`} type="application/rss+xml">
                  RSS 订阅
                </a>
              </li>
              <li>
                <a href={`${apiBase}/v1/feeds/atom.xml`} type="application/atom+xml">
                  Atom 订阅
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="footer-bottom">
          <span>© {year} {SITE_NAME} · nicheknow.cn</span>
          <span>内容版权归原作者与发布单位所有，本站仅保留标题、摘要与原文链接</span>
        </div>
      </div>
    </footer>
  );
}
