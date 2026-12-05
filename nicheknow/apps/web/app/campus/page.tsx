import type { Metadata } from "next";
import Link from "next/link";
import { CAMPUSES } from "@nicheknow/shared";
import { getStats } from "@/lib/stats";

export const metadata: Metadata = {
  title: "按校区浏览",
  description:
    "东南大学四牌楼、九龙湖、丁家桥、无锡、苏州各校区的活动、通知与办事指南。",
};

export default async function CampusPage() {
  const stats = await getStats();
  const counts = new Map(stats.campus.map((row) => [row.slug, row.count]));
  const total = stats.campus.reduce((sum, row) => sum + row.count, 0);

  return (
    <div className="container">
      <div className="page-head">
        <h1 className="page-title">按校区浏览</h1>
        <p className="page-sub">
          同一个活动在哪个校区、办事要去哪栋楼，往往比“什么类别”更先决定。这里按校区
          汇总，共 {total} 条内容。
          {stats.demo ? "（演示数据）" : ""}
        </p>
      </div>

      <ul className="campus-grid">
        {CAMPUSES.map((campus) => {
          const count = counts.get(campus.slug) ?? 0;
          return (
            <li key={campus.slug}>
              <Link className="campus-card" href={`/campus/${campus.slug}`}>
                <strong>{campus.name}</strong>
                <span className="campus-count">{count} 条</span>
              </Link>
            </li>
          );
        })}
      </ul>

      <p className="campus-hint">
        「线上」指线上办理或线上活动；「其他」用于尚未归到具体校区的通知。
      </p>
    </div>
  );
}
