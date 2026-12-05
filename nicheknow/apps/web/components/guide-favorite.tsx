"use client";

import { useEffect, useState } from "react";

import {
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

  useEffect(() => {
    setOn(loadGuideFavorites().some((g) => g.slug === guide.slug));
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
      aria-label={on ? "取消收藏这条指南" : "收藏这条指南"}
      disabled={!ready}
      onClick={toggle}
    >
      {on ? "★ 已收藏" : "☆ 收藏这条"}
    </button>
  );
}
