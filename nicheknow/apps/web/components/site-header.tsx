"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { CATEGORIES } from "@nicheknow/shared";

import { SchoolMark } from "@/components/school-mark";

const NAV = [
  { href: "/", label: "首页", key: "home" },
  { href: "/category/arts", label: "活动", key: "activity" },
  { href: "/category/campus", label: "通知", key: "notice" },
  { href: "/updates", label: "更新", key: "updates" },
  { href: "/campus", label: "校区", key: "campus" },
  { href: "/calendar", label: "日历", key: "calendar" },
  { href: "/guides", label: "指南", key: "guides" },
  { href: "/sources", label: "来源", key: "sources" },
  { href: "/stats", label: "看板", key: "stats" },
  { href: "/mine", label: "我的", key: "mine" },
  { href: "/about", label: "关于", key: "about" },
];

/** 12 个分类合并成「活动 / 通知」两个入口，所以要先知道 slug 属于哪一类 */
const CATEGORY_KIND = new Map(CATEGORIES.map((category) => [category.slug, category.kind]));

/**
 * 当前路径属于哪个导航项。
 * 不能只用 `pathname === item.href`：分类页有 12 个 slug，详情页、搜索页更深，
 * 那样会导致「点进去以后谁都不亮」。
 */
export function activeKeyOf(pathname: string): string {
  if (pathname === "/") return "home";
  if (pathname.startsWith("/category/")) {
    const slug = pathname.split("/")[2] ?? "";
    return CATEGORY_KIND.get(slug) === "notice" ? "notice" : "activity";
  }
  if (pathname.startsWith("/updates")) return "updates";
  if (pathname.startsWith("/campus")) return "campus";
  if (pathname.startsWith("/calendar")) return "calendar";
  if (pathname.startsWith("/guides")) return "guides";
  if (pathname.startsWith("/sources")) return "sources";
  if (pathname.startsWith("/stats")) return "stats";
  if (pathname.startsWith("/mine")) return "mine";
  if (pathname.startsWith("/about")) return "about";
  // 详情页按来源条目的分类判断，前端拿不到；退化成「通知」，至少不是首页亮着
  if (pathname.startsWith("/item/")) return "notice";
  return "";
}

export function SiteHeader() {
  const pathname = usePathname();

  // 手机上 11 个入口横着挤不下，收进抽屉里；换页自动收起
  const [open, setOpen] = useState(false);
  useEffect(() => {
    setOpen(false);
  }, [pathname]);
  const activeKey = activeKeyOf(pathname);

  return (
    <header className="site-header" data-open={open ? "true" : "false"}>
      <div className="container header-inner">
        {/* 校徽：设置 NEXT_PUBLIC_SEU_MARK 即换成学校 VI 授权文件，未设置时用字母占位 */}
        <Link className="brand" href="/" aria-label="东南大学 · 信息聚合，返回首页">
          <SchoolMark />
          <span className="brand-text">
            <span className="brand-uni">东南大学 · 信息聚合</span>
            <span className="brand-sub">Southeast University</span>
          </span>
        </Link>

        <button
          type="button"
          className="nav-toggle"
          aria-expanded={open}
          aria-controls="main-nav"
          aria-label={open ? "收起导航" : "展开导航"}
          onClick={() => setOpen((value) => !value)}
        >
          <span aria-hidden="true">{open ? "✕" : "☰"}</span>
        </button>

        <nav className="main-nav" id="main-nav" aria-label="主导航">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={activeKey === item.key ? "page" : undefined}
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
