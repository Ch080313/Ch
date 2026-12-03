"use client";

import { useEffect, useState } from "react";

import { CAMPUSES, CATEGORIES } from "@nicheknow/shared";
import type { CampusSlug, CategorySlug } from "@nicheknow/shared";

import { addSubscription, localSubscriptions, removeSubscription } from "@/lib/me";

interface Props {
  category?: CategorySlug | null;
  campus?: CampusSlug | null;
  keyword?: string | null;
  /** 按钮文案，默认「订阅更新」 */
  label?: string;
}

function titleOf(category?: CategorySlug | null, campus?: CampusSlug | null, keyword?: string | null) {
  const categoryName = category ? (CATEGORIES.find((c) => c.slug === category)?.name ?? category) : "";
  const campusName = campus ? (CAMPUSES.find((c) => c.slug === campus)?.name ?? campus) : "";
  return [categoryName, campusName, keyword].filter(Boolean).join(" · ") || "全部更新";
}

/** 订阅按钮：按「分类 / 校区 / 关键词」任意组合订阅，重复订阅幂等。 */
export function SubscribeButton({ category = null, campus = null, keyword = null, label = "订阅更新" }: Props) {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState("");

  const title = titleOf(category, campus, keyword);

  useEffect(() => {
    setOn(localSubscriptions().some((s) => s.title === title));
  }, [title]);

  const toggle = async () => {
    setBusy(true);
    try {
      if (on) {
        const existing = localSubscriptions().find((s) => s.title === title);
        if (existing) await removeSubscription(existing.id);
        setOn(false);
        setHint("已取消订阅");
      } else {
        await addSubscription({ category, campus, keyword, frequency: "daily" });
        setOn(true);
        setHint("订阅成功，有新信息时通知你");
      }
      window.setTimeout(() => setHint(""), 2200);
    } finally {
      setBusy(false);
    }
  };

  return (
    <span className="sub-wrap">
      <button type="button" className="btn btn-ghost" data-on={on} onClick={toggle} disabled={busy}>
        <span aria-hidden>{on ? "🔔" : "🔕"}</span>
        {on ? "已订阅" : label}
      </button>
      {hint && (
        <span className="sub-hint" role="status">
          {hint}
        </span>
      )}
    </span>
  );
}
