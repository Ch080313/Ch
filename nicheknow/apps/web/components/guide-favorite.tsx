"use client";

import { useEffect, useState } from "react";

import {
  MAX_GUIDE_FAVORITES,
  loadGuideFavorites,
  syncGuideFavorite,
  toggleGuideFavorite,
  type GuideFavoriteView,
} from "@/lib/me";

/**
 * 收藏一条办事指南。
 *
 * 本地立即生效（演示模式也能用），接口可用时再同步；按钮状态只反映
 * 「我有没有收藏过」，不承担任何服务端状态推导。
 */
export function GuideFavoriteButton({ guide }: { guide: GuideFavoriteView }) {
  const [on, setOn] = useState(false);
  const [ready, setReady] = useState(false);
  const [full, setFull] = useState(false);

  useEffect(() => {
    const list = loadGuideFavorites();
    setOn(list.some((g) => g.slug === guide.slug));
    setFull(list.length >= MAX_GUIDE_FAVORITES);
    setReady(true);
  }, [guide.slug]);

  function toggle() {
    const next = toggleGuideFavorite(guide);
    setOn(next);
    void syncGuideFavorite(guide.slug, guide, next);
  }

  return (
    <button
      type="button"
      className="fav-btn"
      data-on={on ? "true" : "false"}
      aria-pressed={on}
      aria-label={on ? "取消收藏这条指南" : full ? `收藏已满（${MAX_GUIDE_FAVORITES} 条），先取消一条` : "收藏这条指南"}
      title={!on && full ? `最多 ${MAX_GUIDE_FAVORITES} 条，先取消一条再收藏` : undefined}
      disabled={!ready}
      onClick={toggle}
    >
      {on ? "★ 已收藏" : "☆ 收藏这条"}
    </button>
  );
}
