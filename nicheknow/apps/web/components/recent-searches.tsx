"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

const RECENT_KEY = "nk:recent";
const MAX_SHOWN = 6;

/**
 * 最近搜过的词。只在客户端读 localStorage——服务端渲染时没有这个值，
 * 直接读会 hydration 前后不一致，所以先渲染空占位再补。
 */
export function RecentSearches() {
  const [words, setWords] = useState<string[]>([]);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(RECENT_KEY);
      const parsed = raw ? (JSON.parse(raw) as unknown) : [];
      if (Array.isArray(parsed)) {
        setWords(parsed.filter((w): w is string => typeof w === "string" && w.trim() !== "").slice(0, MAX_SHOWN));
      }
    } catch {
      /* 隐私模式或坏数据：当作没有历史 */
    }
  }, []);

  if (words.length === 0) return null;

  return (
    <div className="search-home-block">
      <span className="search-home-title">你最近搜过</span>
      <div className="search-home-chips">
        {words.map((word) => (
          <Link key={word} className="home-chip" href={`/search?q=${encodeURIComponent(word)}`}>
            {word}
          </Link>
        ))}
      </div>
    </div>
  );
}
