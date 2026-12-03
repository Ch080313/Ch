"use client";

import { useState } from "react";

/**
 * 校徽位（VI 硬约束：右上「泥车知道」、左上校徽 + 校名，颜色黄绿）。
 *
 * 合规：**不得自行重绘校徽**。这里的圆形字母标只是占位，正式上线时把学校
 * VI 授权文件放到 `apps/web/public/vi/seu-mark.svg`，并在 `.env` 里设置
 * `NEXT_PUBLIC_SEU_MARK=/vi/seu-mark.svg` 即可整站替换；加载失败自动退回占位，
 * 不会出现破图。（PRD §6.14 / §8.4）
 */
const MARK_SRC = process.env.NEXT_PUBLIC_SEU_MARK ?? "";

interface Props {
  size?: number;
  className?: string;
}

export function SchoolMark({ size = 38, className }: Props) {
  const [broken, setBroken] = useState(false);

  if (MARK_SRC && !broken) {
    return (
      // 校徽是装饰性图片：链接内已有「东南大学 · 信息聚合」文本，alt 留空避免重复朗读
      // eslint-disable-next-line @next/next/no-img-element
      <img
        className={className ? `seal-img ${className}` : "seal-img"}
        src={MARK_SRC}
        alt=""
        width={size}
        height={size}
        onError={() => setBroken(true)}
      />
    );
  }

  return (
    <span className={className ? `seal ${className}` : "seal"} aria-hidden="true" style={{ width: size, height: size }}>
      SEU
      <small>1902</small>
    </span>
  );
}
