import type { ReactNode } from "react";

/** 转义正则元字符，避免用户输入破坏高亮 */
function escapeRe(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** 命中词高亮：按查询串切分，命中片段包 <mark>；空查询原样返回 */
export function highlight(text: string, query?: string): ReactNode {
  const q = query?.trim();
  if (!q) return text;

  const parts = q.split(/\s+/).filter(Boolean).map(escapeRe);
  if (parts.length === 0) return text;

  const re = new RegExp(`(${parts.join("|")})`, "gi");
  const pieces = text.split(re);

  return pieces.map((piece, i) =>
    i % 2 === 1 ? (
      <mark className="hl" key={i}>
        {piece}
      </mark>
    ) : (
      <span key={i}>{piece}</span>
    ),
  );
}
