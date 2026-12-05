"use client";

import Link from "next/link";
import { useEffect } from "react";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // 生产环境交给采集端；这里只保证控制台有迹可循
    console.error("[nicheknow] page error", error);
  }, [error]);

  return (
    <div className="container page">
      <div className="notfound">
        <p className="notfound-code">500</p>
        <h1 className="notfound-title">页面没加载出来</h1>
        <p className="notfound-lede">
          多半是后端一时不可用（没配数据库时本应自动回落演示数据，这里说明连兜底也失败了）。
          可以重试，或者直接去搜索。
        </p>

        <div className="notfound-actions">
          <button type="button" className="btn" onClick={() => reset()}>
            重试
          </button>
          <Link className="btn btn-ghost" href="/">
            回首页
          </Link>
          <Link className="btn btn-ghost" href="/search">
            直接搜
          </Link>
        </div>

        {error.digest && <p className="notfound-foot">错误编号：{error.digest}</p>}
      </div>
    </div>
  );
}
