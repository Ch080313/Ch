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

const ICS_TZ = "Asia/Shanghai";

function icsEscape(value: string): string {
  return value.replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
}

function icsFold(line: string): string {
  const bytes = new TextEncoder().encode(line);
  if (bytes.length <= 75) return line;
  const out: string[] = [];
  let chunk: string[] = [];
  let size = 0;
  for (const ch of line) {
    const len = new TextEncoder().encode(ch).length;
    if (size + len > 74) {
      out.push(chunk.join(""));
      chunk = [];
      size = 0;
    }
    chunk.push(ch);
    size += len;
  }
  if (chunk.length) out.push(chunk.join(""));
  return out.join("\r\n ");
}

function icsStamp(date: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return (
    `${date.getUTCFullYear()}${p(date.getUTCMonth() + 1)}${p(date.getUTCDate())}` +
    `T${p(date.getUTCHours())}${p(date.getUTCMinutes())}${p(date.getUTCSeconds())}Z`
  );
}

function icsLocal(value: string): string {
  return value.slice(0, 19).replace(/[-:]/g, "").replace("T", "T");
}

/** 收藏里“有开始时间”的活动导出成 .ics；通知类没有时间，跳过。 */
export function favoritesToIcs(favorites: FavoriteView[], now: Date = new Date()): string {
  const stamp = icsStamp(now);
  const lines: string[] = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//nicheknow//泥车知道//CN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
    `X-WR-CALNAME:${icsEscape("泥车知道 · 我的收藏")}`,
    `X-WR-TIMEZONE:${ICS_TZ}`,
  ];

  let count = 0;
  for (const fav of favorites) {
    const item = fav.item;
    if (!item.startsAt) continue;
    const start = item.startsAt.length === 16 ? `${item.startsAt}:00` : item.startsAt;
    const startDate = new Date(start.includes("T") ? start : `${start}T00:00:00+08:00`);
    if (Number.isNaN(startDate.getTime())) continue;
    const endDate = new Date(startDate.getTime() + 2 * 60 * 60 * 1000);
    const place = [item.campusName, item.venue].filter(Boolean).join(" · ");
    const desc = [item.summary, item.needSignup ? "需要报名" : "", `原文：https://nicheknow.cn/item/${item.id}`]
      .filter(Boolean)
      .join("\n");

    lines.push(
      "BEGIN:VEVENT",
      icsFold(`UID:${item.id}@nicheknow.cn`),
      `DTSTAMP:${stamp}`,
      `DTSTART;TZID=${ICS_TZ}:${icsLocal(start)}`,
      `DTEND;TZID=${ICS_TZ}:${icsLocal(endDate.toISOString().slice(0, 19))}`,
      icsFold(`SUMMARY:${icsEscape(item.title)}`),
      ...(place ? [icsFold(`LOCATION:${icsEscape(place)}`)] : []),
      icsFold(`DESCRIPTION:${icsEscape(desc)}`),
      icsFold(`URL:https://nicheknow.cn/item/${item.id}`),
      "END:VEVENT",
    );
    count += 1;
  }

  lines.push("END:VCALENDAR");
  return count > 0 ? lines.join("\r\n") + "\r\n" : "";
}

export function icsFilename(now: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `nicheknow-favorites-${now.getFullYear()}${p(now.getMonth() + 1)}${p(now.getDate())}.ics`;
}
