import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "关于",
  description: "泥车知道是什么、数据从哪来、如何更正与下架、隐私说明。",
};

export default function AboutPage() {
  return (
    <div className="container" style={{ maxWidth: 820 }}>
      <div className="page-head">
        <h1 className="page-title">关于泥车知道</h1>
        <p className="page-lede">一个由学生维护的东南大学校园信息聚合站，非官方项目。</p>
      </div>

      <article className="detail" style={{ marginTop: 0 }}>
        <h2 style={{ fontSize: 18, color: "var(--green-900)", marginTop: 0 }}>为什么做这个站</h2>
        <p>
          东大的活动与通知散落在几十个机构公众号、教务处、研究生院、学院官网和各类系统里。
          想找一场讲座、一份选课通知，往往要在微信里翻半天。泥车知道把这些信息收拢到一处，
          用一套“懂东大”的搜索（支持简称、错别字、拼音、校区与时间组合）让你尽快找到。
        </p>

        <h2 style={{ fontSize: 18, color: "var(--green-900)" }}>数据来源</h2>
        <ul style={{ color: "var(--muted)", fontSize: 14, paddingLeft: 20 }}>
          <li>学校与院系官网的公开栏目、教务处与学工系统公告；</li>
          <li>
            学校、学院、部处、学生组织等<strong>机构认证公众号</strong>的公开文章；
          </li>
          <li>人工录入与用户报料（经审核后发布）。</li>
        </ul>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          本站<strong>不采集个人公众号、个人号文章、朋友圈与群聊内容</strong>；每条内容都保留来源名称与原文链接，
          便于核对。
        </p>

        <h2 id="takedown" style={{ fontSize: 18, color: "var(--green-900)" }}>
          内容更正与下架
        </h2>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          若你是权利人，认为某条信息侵犯权益或不宜展示，请通过站点页脚的邮箱联系，注明条目链接与理由。
          我们承诺在 <strong>48 小时内</strong>处理：更正、补充来源或直接下架；紧急情况可先下架后核实。
        </p>

        <h2 id="privacy" style={{ fontSize: 18, color: "var(--green-900)" }}>
          隐私与 Cookie
        </h2>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          搜索与浏览不需要登录；我们不收集与身份关联的浏览记录。登录仅用于订阅与收藏，数据最小化保存，
          可随时在账户页删除。统计使用匿名化的事件埋点，不含查询原文以外的个人信息。
        </p>

        <h2 style={{ fontSize: 18, color: "var(--green-900)" }}>品牌与致谢</h2>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          “泥车”取自东大昵称“车大”的谐音，“泥车知道”意为“东大的事，这里知道”。
          校徽与校名仅用于标识信息来源，版权归东南大学所有；本站与学校无隶属关系。
        </p>

        <div className="actions">
          <Link className="btn btn-primary" href="/">
            回到首页
          </Link>
          <Link className="btn btn-ghost" href="/search">
            去搜索
          </Link>
        </div>
      </article>
    </div>
  );
}
