import type { Metadata } from "next";
import Link from "next/link";
import { formatOkAt, getSources } from "@/lib/sources";

export const metadata: Metadata = {
  title: "数据来源",
  description:
    "泥车知道的数据从哪来：只接入东南大学官方站点与机构认证账号，逐条标注来源与原文链接，不采集个人公众号与群聊内容。",
};

const TIER_LABEL: Record<string, string> = {
  A: "A 级 · 官方主渠道",
  B: "B 级 · 院系/部门官网",
  C: "C 级 · 学生组织",
};

const TIER_HINT: Record<string, string> = {
  A: "学校或核心部门官网，信息最权威，3 天未更新即视为异常",
  B: "院系与部处官网，7 天窗口",
  C: "学生组织与社团的机构号，14 天窗口，仅收录公开内容",
};

const TYPE_LABEL: Record<string, string> = {
  university: "校级",
  department: "院系与部处",
  student_org: "学生组织",
};

const TYPE_HINT = "按机构类型分组：同一类机构的采集与更新节奏接近";

export default async function SourcesPage({
  searchParams,
}: {
  searchParams: Promise<{ only?: string; by?: string }>;
}) {
  const sp = await searchParams;
  const only = sp.only === "attention";
  const byType = sp.by === "type";
  const { items: all, stats } = await getSources();
  const items = only ? all.filter((source) => source.status !== "healthy") : all;
  const tiers = ["A", "B", "C"] as const;
  const types = ["university", "department", "student_org"] as const;

  const groups = byType
    ? types
        .map((type) => ({
          key: type as string,
          label: TYPE_LABEL[type],
          hint: TYPE_HINT,
          items: items.filter((source) => source.orgType === type),
        }))
        .filter((g) => g.items.length > 0)
    : tiers
        .map((tier) => ({
          key: tier as string,
          label: TIER_LABEL[tier],
          hint: TIER_HINT[tier],
          items: items.filter((source) => source.tier === tier),
        }))
        .filter((g) => g.items.length > 0);

  const base = only ? "/sources?only=attention" : "/sources";

  return (
    <div className="container">
      <div className="page-head">
        <h1 className="page-title">数据来源</h1>
        <p className="page-sub">
          共 {stats.total} 个来源，已收录 {stats.items} 条内容。每条内容都带来源与原文链接，
          可以看到它从哪来、什么时候更新的。
        </p>
      </div>

      <div className="filters">
        <span className="label">查看</span>
        <Link className="chip" data-on={!only} href="/sources">
          全部 {stats.total}
        </Link>
        <Link className="chip" data-on={only} href="/sources?only=attention">
          只看异常 {stats.attention + stats.pending}
        </Link>
        <span className="label">分组</span>
        <Link className="chip" data-on={!byType} href={base}>
          按等级
        </Link>
        <Link
          className="chip"
          data-on={byType}
          href={only ? "/sources?by=type&only=attention" : "/sources?by=type"}
        >
          按机构类型
        </Link>
      </div>

      <div className="source-stats">
        <div className="source-stat">
          <strong>{stats.active}</strong>
          <span>在采来源</span>
        </div>
        <div className="source-stat">
          <strong>{stats.healthy}</strong>
          <span>正常更新</span>
        </div>
        <div className="source-stat">
          <strong>{stats.pending}</strong>
          <span>待首次抓取</span>
        </div>
        <div className="source-stat">
          <strong>{stats.attention}</strong>
          <span>需要关注</span>
        </div>
      </div>

      <section className="notice-block">
        <h2 className="block-title">我们的采集原则</h2>
        <ul className="principle-list">
          <li>
            <strong>只接机构来源。</strong>学校与院系官网、经认证的机构公众号；不采集个人公众号、
            朋友圈与群聊内容。
          </li>
          <li>
            <strong>只存标题、摘要与链接。</strong>不复制全文、不搬运图片；想看完整内容请点「原文」。
          </li>
          <li>
            <strong>可追溯、可下架。</strong>每条内容都能查到来源与抓取时间；权利人提出异议后
            48 小时内处理。
          </li>
          <li>
            <strong>不是官方平台。</strong>本站由学生维护，信息以学校官方发布为准；发现错误请
            <Link href="/report"> 反馈</Link>。
          </li>
        </ul>
      </section>

      {items.length === 0 ? (
        <p className="empty">
          <strong>现在没有需要关注的来源。</strong>所有已接入来源都在正常窗口内更新。
        </p>
      ) : null}

      {groups.map((groupRow) => (
        <details
          key={groupRow.key}
          className="source-group"
          open={groupRow.items.some((s) => s.status !== "healthy")}
        >
          <summary className="source-group-head">
            <span className="block-title">{groupRow.label}</span>
            <span className="source-group-count">
              {groupRow.items.length} 个来源 ·{" "}
              {groupRow.items.filter((s) => s.status === "healthy").length} 个正常更新
            </span>
          </summary>
          <p className="block-hint">{groupRow.hint}</p>
          <ul className="source-list">
            {groupRow.items.map((source) => (
              <li key={source.id} className="source-row">
                <div className="source-main">
                  <a
                    className="source-name"
                    href={source.url || "#"}
                    target="_blank"
                    rel="noreferrer noopener"
                  >
                    {source.name}
                  </a>
                  <span className="source-meta">
                    {source.orgTypeLabel} · {source.platformLabel}
                  </span>
                </div>
                <Link className="source-count" href={`/sources/${source.id}`}>
                  {source.itemCount} 条
                </Link>
                <span className={`source-status status-${source.status}`} title={source.statusHint}>
                  {source.statusLabel}
                </span>
                <span className="source-time">最近成功：{formatOkAt(source.lastOkAt)}</span>
                {source.lastRunLabel ? (
                  <span className="source-time">最近采集：{source.lastRunLabel}</span>
                ) : null}
              </li>
            ))}
          </ul>
        </details>
      ))}

      <section className="notice-block">
        <h2 className="block-title">还没接的来源</h2>
        <p className="block-hint">
          研究生院（<code>yjs.seu.edu.cn</code>）与就业中心（<code>career.seu.edu.cn</code>）
          已确认存在，但页面由前端脚本渲染，需要浏览器环境才能取到列表，暂时标记为「待接入」。
          学校官网清单里的其余院系，会按信息密度逐家补。
        </p>
      </section>
    </div>
  );
}
