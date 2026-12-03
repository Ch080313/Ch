import type { NextConfig } from "next";

/**
 * 站点地图与爬虫规则由 API 生成（`/v1/sitemap.xml`、`/v1/robots.txt`），
 * 这里把它们映射到域名根路径：爬虫只认 `/sitemap.xml` 与 `/robots.txt`。
 *
 * 为什么不放 `app/sitemap.ts`：条目数据在 API 侧，两处生成会出现「sitemap 里有、
 * 页面 404」的错位；转发一份，URL 集合永远与可访问页面一致。
 */
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // 共享包直接以 TS 源码被消费，交由 Next 编译
  transpilePackages: ["@nicheknow/shared"],
  images: {
    remotePatterns: [{ protocol: "https", hostname: "**" }],
  },
  async rewrites() {
    return [
      { source: "/sitemap.xml", destination: `${API_ORIGIN}/v1/sitemap.xml` },
      { source: "/robots.txt", destination: `${API_ORIGIN}/v1/robots.txt` },
    ];
  },
};

export default nextConfig;
