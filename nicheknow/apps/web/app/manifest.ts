import type { MetadataRoute } from "next";

/**
 * PWA 清单：只声明站点身份与主题色，方便添加到桌面；
 * 不注册 Service Worker（MVP 不做离线缓存，避免内容过期误导）。
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "泥车知道 · 东南大学信息聚合",
    short_name: "泥车知道",
    description: "东南大学讲座、社团、文体、就业、教务、奖学金等 12 类校园信息聚合，支持关键词、简称、拼音与错别字搜索。",
    start_url: "/",
    display: "standalone",
    background_color: "#FAFBF7",
    theme_color: "#0B5D3B",
    lang: "zh-CN",
    icons: [
      { src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
    ],
  };
}
