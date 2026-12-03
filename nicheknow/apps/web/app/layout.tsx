import type { Metadata } from "next";
import "./globals.css";
import { SiteHeader } from "@/components/site-header";
import { SiteFooter } from "@/components/site-footer";
import { SITE_DOMAIN, SITE_NAME, SITE_TAGLINE } from "@nicheknow/shared";

export const metadata: Metadata = {
  metadataBase: new URL(`https://${SITE_DOMAIN}`),
  title: {
    default: `${SITE_NAME} · ${SITE_TAGLINE}`,
    template: `%s · ${SITE_NAME}`,
  },
  description:
    "泥车知道是东南大学校园信息聚合站：讲座、社团、文体、就业、教务、奖学金等 12 类活动与通知，一次搜索全部找到。",
  keywords: ["东南大学", "校园信息", "讲座", "活动", "通知", "泥车知道"],
  // 让浏览器/阅读器自动发现订阅源（零成本的「推送」入口）
  alternates: {
    types: {
      "application/rss+xml": "/v1/feeds/rss.xml",
      "application/atom+xml": "/v1/feeds/atom.xml",
    },
  },
  openGraph: {
    title: `${SITE_NAME} · ${SITE_TAGLINE}`,
    description: "把散落在公众号与官网的东大信息收拢到一处，用一套懂东大的搜索找到它。",
    type: "website",
    locale: "zh_CN",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <SiteHeader />
        <main>{children}</main>
        <SiteFooter />
      </body>
    </html>
  );
}
