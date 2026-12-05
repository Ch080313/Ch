import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ItemCard } from "@/components/item-card";
import { getItems } from "@/lib/api";
import { getSourceRuns, getSources } from "@/lib/sources";

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ page?: string }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  const { items } = await getSources();
  const source = items.find((s) => s.id === id);
  if (!source) return { title: "来源不存在" };
  return {
    title: `${source.name} · 收录内容`,
    description: `${source.name}（${source.orgTypeLabel}）已收录 ${source.itemCount} 条校园信息，逐条保留原文链接。`,
  };
}

export default async function SourceDetailPage({ params, searchParams }: Props) {
  const { id } = await params;
  const { page: pageRaw } = await searchParams;
  const { items: sources } = await getSources();
  const source = sources.find((s) => s.id === id);
  if (!source) notFound();

  const page = Math.max(1, Number(pageRaw ?? "1") || 1);
  const [result, runs] = await Promise.all([
    getItems({ source: id, page, pageSize: 10 }),
    getSourceRuns(id, 5),
  ]);
  const totalPages = Math.max(1, Math.ceil(result.total / result.pageSize));

  return (
    <div className="container">
      <div className="page-head">
        <p className="page-sub">
          <Link href="/sources">← 数据来源</Link>
        </p>
        <h1 className="page-title">{source.name}</h1>
        <p className="page-sub">
          {source.orgTypeLabel} · {source.platformLabel} ｜ 状态：{source.statusLabel} ｜
          已收录 {result.total} 条 ｜{" "}
          <Link href={`/search?source=${id}`}>在搜索中查看</Link>
        </p>
        <p className="page-sub">
          最近成功：{source.lastOkAt ? source.lastOkAt.slice(0, 10) : "尚未"}
          {source.lastRunLabel ? ` ｜ 最近采集：${source.lastRunLabel}` : ""}
        </p>
      </div>

      {runs.length > 0 && (
        <section className="run-block" aria-label="最近采集">
          <h2 className="board-title">最近采集</h2>
          <table className="run-table">
            <thead>
              <tr>
                <th>时间</th>
                <th>结果</th>
                <th>抓取</th>
                <th>入库</th>
                <th>重复</th>
                <th>耗时</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td>{run.startedLabel || run.startedAt.slice(0, 16)}</td>
                  <td>
                    <span className="run-status" data-status={run.status}>
                      {run.statusLabel}
                    </span>
                  </td>
                  <td>{run.fetched}</td>
                  <td>{run.inserted}</td>
                  <td>{run.duplicates}</td>
                  <td>{(run.durationMs / 1000).toFixed(1)}s</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="block-hint">
            记录由定时任务写入；失败的具体原因只在后台可见，公开页只显示结果。
          </p>
        </section>
      )}

      {result.items.length === 0 ? (
        <div className="empty-state">
          <p className="empty-title">这个来源还没有已发布的内容</p>
          {runs.length === 0 ? (
            <p className="block-hint">它刚登记，采集任务还没跑过；下一次定时采集后会出现在这里。</p>
          ) : runs[0].status === "failed" ? (
            <p className="block-hint">
              最近一次采集（{runs[0].startedLabel || runs[0].startedAt.slice(0, 16)}）失败了，
              可能是站点改版或临时不可达；恢复后会自动补齐。
            </p>
          ) : (
            <p className="block-hint">
              采集是正常的（{runs[0].statusLabel}），但抓到的内容还在草稿或已在其他来源收录。
            </p>
          )}
          <p className="block-hint">
            新来源会先进入草稿，人工抽查后才公开。可以去
            <Link href={`/search?source=${id}`}> 按这个来源搜</Link>、看
            <Link href="/sources"> 其他来源</Link>，或回<Link href="/">首页</Link>。
          </p>
        </div>
      ) : (
        <ul className="item-list">
          {result.items.map((item) => (
            <ItemCard key={item.id} item={item} query="" />
          ))}
        </ul>
      )}

      {totalPages > 1 && (
        <nav className="pager" aria-label="分页">
          {page > 1 && (
            <Link className="page-btn" href={`/sources/${id}?page=${page - 1}`}>
              上一页
            </Link>
          )}
          <span className="page-now">
            第 {page} / {totalPages} 页
          </span>
          {page < totalPages && (
            <Link className="page-btn" href={`/sources/${id}?page=${page + 1}`}>
              下一页
            </Link>
          )}
        </nav>
      )}
    </div>
  );
}
