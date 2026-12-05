import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "关于",
  description: "泥车知道是什么、能用它做什么、数据从哪来、如何更正与下架、隐私说明。",
  alternates: { canonical: "/about" },
};

const FEATURES = [
  { href: "/search", title: "搜索", note: "支持简称、拼音、错别字与校区/时间/来源组合" },
  { href: "/updates", title: "最近更新", note: "按天看新发布的内容" },
  { href: "/calendar", title: "活动日历", note: "按月翻，导出 .ics 进手机日历" },
  { href: "/guides", title: "办事指南", note: "去哪办、带什么、几步、多久、多少钱" },
  { href: "/campus", title: "按校区", note: "四个校区各自有什么能办、能去" },
  { href: "/sources", title: "来源", note: "每个来源收录了多少、多久没更新" },
  { href: "/stats", title: "看板", note: "收录量、本周新增、分类与校区分布" },
  { href: "/mine", title: "我的", note: "收藏、订阅提醒、反馈与申诉（无需登录）" },
];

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

        <h2 style={{ fontSize: 18, color: "var(--green-900)" }}>可以做什么</h2>
        <ul className="about-links">
          {FEATURES.map((f) => (
            <li key={f.href}>
              <Link href={f.href}>{f.title}</Link>
              <span>{f.note}</span>
            </li>
          ))}
        </ul>

        <h2 style={{ fontSize: 18, color: "var(--green-900)" }}>数据来源</h2>
        <ul style={{ color: "var(--muted)", fontSize: 14, paddingLeft: 20 }}>
          <li>学校与院系官网的公开栏目（教务处、图书馆、建筑学院、土木学院、信息学院、计算机学院、物理学院等）；</li>
          <li>
            学校、学院、部处、学生组织等<strong>机构认证公众号</strong>的公开文章；
          </li>
          <li>人工录入与用户报料（经审核后发布）。</li>
        </ul>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          本站<strong>不采集个人公众号、个人号文章、朋友圈与群聊内容</strong>；每条内容都保留来源名称与原文链接，
          便于核对。每个来源最近一次采集的时间与结果，可以在{" "}
          <Link href="/sources">来源页</Link>看到。
        </p>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          想把自己部门的公告接进来？在{" "}
          <Link href="/report">反馈页</Link>写下来源名称与网址即可，我们优先接官方与机构号。
        </p>

        <h2 id="takedown" style={{ fontSize: 18, color: "var(--green-900)" }}>
          内容更正与下架
        </h2>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          若你是权利人，认为某条信息侵犯权益或不宜展示，请通过站点页脚的邮箱联系，注明条目链接与理由。
          我们承诺在 <strong>48 小时内</strong>处理：更正、补充来源或直接下架；紧急情况可先下架后核实。
          被下架的条目如果认为处理有误，可以在 <Link href="/mine">我的 · 申诉</Link> 里提交申诉。
        </p>

        <h2 id="privacy" style={{ fontSize: 18, color: "var(--green-900)" }}>
          隐私：不需要账号
        </h2>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          搜索与浏览不需要登录；本站
          <strong>没有注册与登录</strong>，收藏、订阅与反馈都绑在一个只存在你浏览器里的随机编号上——
          它不包含你的身份信息，服务端也无法反推出你是谁。清理浏览器数据即等于注销；
          换设备则看不到旧设备的收藏。
        </p>
        <p style={{ color: "var(--muted)", fontSize: 14 }}>
          搜索关键词会被匿名统计（用来发现有内容缺口），只保存关键词本身与结果条数，不保存 IP、设备或账号。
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
