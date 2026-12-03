"use client";

import { useEffect, useState } from "react";

import type { Item } from "@nicheknow/shared";

import { isFavorite, toggleFavorite } from "@/lib/me";

interface Props {
  item: Item;
  /** 紧凑模式：只显示图标与短文案，用于列表卡片 */
  compact?: boolean;
}

/** 收藏按钮：本地立即生效，后端可用时同步落库（幂等 PUT/DELETE）。 */
export function FavoriteButton({ item, compact = false }: Props) {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState("");

  useEffect(() => {
    setOn(isFavorite(item.id));
  }, [item.id]);

  const toggle = async () => {
    const next = !on;
    setBusy(true);
    setOn(next); // 乐观更新
    try {
      await toggleFavorite(item, next);
      setHint(next ? "已加入「我的收藏」" : "已取消收藏");
      window.setTimeout(() => setHint(""), 1800);
    } finally {
      setBusy(false);
    }
  };

  return (
    <span className="fav-wrap">
      <button
        type="button"
        className="fav-btn"
        data-on={on}
        onClick={toggle}
        disabled={busy}
        aria-pressed={on}
        title={on ? "取消收藏" : "收藏这条信息"}
      >
        <span aria-hidden>{on ? "★" : "☆"}</span>
        {!compact && <span>{on ? "已收藏" : "收藏"}</span>}
      </button>
      {hint && (
        <span className="fav-hint" role="status">
          {hint}
        </span>
      )}
    </span>
  );
}
