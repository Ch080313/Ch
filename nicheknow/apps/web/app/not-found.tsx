import Link from "next/link";

import { CATEGORIES } from "@nicheknow/shared";

export default function NotFound() {
  return (
    <div className="container page">
      <div className="notfound">
        <p className="notfound-code">404</p>
        <h1 className="notfound-title">这一页不在校园里</h1>
        <p className="notfound-lede">
          链接可能过期了，或者条目已经被官方撤下（按约定，撤下的内容 48 小时内会从站内移除）。
        </p>

        <div className="notfound-actions">
          <Link className="btn" href="/">
            回首页
          </Link>
          <Link className="btn btn-ghost" href="/search">
            直接搜
          </Link>
          <Link className="btn btn-ghost" href="/updates">
            看最近更新
          </Link>
        </div>

        <div className="notfound-cats">
          <span className="notfound-label">按分类找</span>
          {CATEGORIES.slice(0, 8).map((c) => (
            <Link key={c.slug} className="chip" href={`/category/${c.slug}`}>
              {c.name}
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
