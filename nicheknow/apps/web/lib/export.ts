import type { FavoriteView, GuideFavoriteView } from "./me";
import { campusName, categoryBySlug } from "@nicheknow/shared";

function when(item: FavoriteView["item"]): string {
  const raw = item.startsAt ?? item.publishedAt;
  if (!raw) return "";
  return raw.slice(0, 16).replace("T", " ");
}

/** 收藏清单导出成 Markdown：按分类分组，便于粘进备忘录或发给同学。 */
export function favoritesToMarkdown(
  favorites: FavoriteView[],
  guides: GuideFavoriteView[] = [],
  now: Date = new Date(),
): string {
  const stamp = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(
    now.getDate(),
  ).padStart(2, "0")}`;
  const lines: string[] = [`# 泥车知道 · 我的收藏`, "", `导出时间：${stamp}`, ""];

  const groups = new Map<string, { name: string; rows: FavoriteView[] }>();
  for (const fav of favorites) {
    const slug = fav.item.category || "other";
    const group = groups.get(slug) ?? {
      name: categoryBySlug(slug)?.name ?? "其他",
      rows: [],
    };
    group.rows.push(fav);
    groups.set(slug, group);
  }

  if (groups.size > 0) {
    lines.push("## 信息", "");
    for (const [, group] of groups) {
      lines.push(`### ${group.name}`, "");
      for (const fav of group.rows) {
        const item = fav.item;
        const bits = [when(item), campusName(item.campus)].filter(Boolean).join(" · ");
        const href = `https://nicheknow.cn/item/${item.id}`;
        lines.push(`- [${item.title}](${href})${bits ? ` — ${bits}` : ""}`);
      }
      lines.push("");
    }
  }

  if (guides.length > 0) {
    lines.push("## 办事指南", "");
    for (const g of guides) {
      const bits = [g.dept, g.duration].filter(Boolean).join(" · ");
      lines.push(`- [${g.title}](https://nicheknow.cn/guides/${g.slug})${bits ? ` — ${bits}` : ""}`);
    }
    lines.push("");
  }

  if (groups.size === 0 && guides.length === 0) {
    lines.push("还没有收藏。", "");
  }

  lines.push("---", "", "由泥车知道导出；内容版权归原发布单位。", "");
  return lines.join("\n");
}

export function downloadText(filename: string, text: string, mime = "text/markdown;charset=utf-8"): void {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function exportFilename(prefix: string, now: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${prefix}-${now.getFullYear()}${p(now.getMonth() + 1)}${p(now.getDate())}.md`;
}
