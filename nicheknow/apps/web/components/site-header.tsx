"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { SchoolMark } from "@/components/school-mark";

const NAV = [
  { href: "/", label: "首页" },
  { href: "/category/arts", label: "活动" },
  { href: "/category/campus", label: "通知" },
  { href: "/calendar", label: "日历" },
  { href: "/guides", label: "指南" },
  { href: "/sources", label: "来源" },
  { href: "/mine", label: "我的" },
  { href: "/about", label: "关于" },
];

export function SiteHeader() {
  const pathname = usePathname();

  return (
    <header className="site-header">
      <div className="container header-inner">
        {/* 校徽：设置 NEXT_PUBLIC_SEU_MARK 即换成学校 VI 授权文件，未设置时用字母占位 */}
        <Link className="brand" href="/" aria-label="东南大学 · 信息聚合，返回首页">
          <SchoolMark />
          <span className="brand-text">
            <span className="brand-uni">东南大学 · 信息聚合</span>
            <span className="brand-sub">Southeast University</span>
          </span>
        </Link>

        <nav className="main-nav" aria-label="主导航">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={pathname === item.href ? "page" : undefined}
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <Link className="wordmark" href="/" aria-label="泥车知道 首页">
          泥车知道<span className="dot" aria-hidden="true" />
        </Link>
      </div>
    </header>
  );
}
