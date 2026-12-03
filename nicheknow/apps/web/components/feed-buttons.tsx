"use client";

import { useState } from "react";

import { API_BASE } from "@/lib/api";
import { downloadFeedIcs } from "@/lib/me";

/** 日历页的两个出口：公开日历（全部活动）与个人订阅日历（按 X-Client-Id 合并） */
export function FeedButtons() {
  const [hint, setHint] = useState("");

  const exportMine = async () => {
    setHint((await downloadFeedIcs()) ? "日历已开始下载" : "还没有可导出的订阅");
    window.setTimeout(() => setHint(""), 2600);
  };

  return (
    <div className="filters" style={{ marginTop: 16 }}>
      <a className="btn btn-ghost" href={`${API_BASE}/v1/calendar.ics`}>
        订阅全部活动（.ics）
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
