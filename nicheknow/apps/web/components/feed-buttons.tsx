"use client";

import { useState } from "react";

import { API_BASE } from "@/lib/api";
import { downloadFeedIcs } from "@/lib/me";

/** 日历页的出口：公开日历（可带月份范围）与个人订阅日历（按 X-Client-Id 合并） */
export function FeedButtons({ start, end, label }: { start?: string; end?: string; label?: string } = {}) {
  const scoped = Boolean(start && end);
  const publicHref = scoped
    ? `${API_BASE}/v1/calendar.ics?start=${start}&end=${end}`
    : `${API_BASE}/v1/calendar.ics`;
  const [hint, setHint] = useState("");

  const exportMine = async () => {
    setHint((await downloadFeedIcs()) ? "日历已开始下载" : "还没有可导出的订阅");
    window.setTimeout(() => setHint(""), 2600);
  };

  return (
    <div className="filters" style={{ marginTop: 16 }}>
      <a className="btn btn-ghost" href={publicHref}>
        {scoped ? `导出${label ?? "本月"}活动（.ics）` : "订阅全部活动（.ics）"}
      </a>
      <button type="button" className="btn btn-ghost" onClick={() => void exportMine()}>
        导出我的订阅日历
      </button>
      {hint && (
        <span className="sub-hint" role="status">
          {hint}
        </span>
      )}
    </div>
  );
}
