# 泥车知道 · nicheknow

东南大学校园信息聚合站的**基础框架**（骨架阶段）。目标是把散落在机构公众号与学校官网里的讲座、社团、文体、就业、教务、奖学金等 **12 类**信息收拢到一处，用**可用的搜索**作为核心差异点；视觉上使用东大校徽绿 + 金色，右上角固定品牌名「泥车知道」。

- 需求文档：[`../泥车知道-PRD-v1.0.md`](../泥车知道-PRD-v1.0.md) / `.docx`
- 技术方案：[`../TECH_DESIGN.md`](../TECH_DESIGN.md)
- AI 协作约束：[`../AGENT.md`](../AGENT.md)

> 本站为非官方公益项目，与东南大学无隶属关系。内容版权归原作者与发布单位所有，本站仅保留标题、摘要与原文链接。

## 1. 目录结构

```
nicheknow/
├─ apps/
│  ├─ web/                  Next.js 15 App Router 前端
│  │  ├─ app/               layout / page / search / category/[slug] / item/[id] / calendar / mine / about
│  │  ├─ components/        site-header、school-mark、site-footer、search-box、item-card、highlight
│  │  ├─ lib/api.ts         统一取数：优先真实 API，1.2s 超时后回落 mock
│  │  └─ app/globals.css    设计系统（色板、排版、组件、响应式）
│  └─ api/                  FastAPI 后端
│     ├─ app/routers/       /v1/categories、/v1/items、/v1/search、/v1/suggest、/v1/recent、/v1/calendar（+ .ics）、/v1/feeds（RSS/Atom）、/v1/me、/v1/sitemap.xml、/v1/robots.txt
│     ├─ app/db/            schema.sql、参数化 SQL、仓库层、种子数据、Alembic 迁移
│     ├─ app/ingest/        采集：合规策略 → 解析 → 分类 → 去重 → 入库
│     ├─ app/worker.py      采集 worker（run_once / run_forever）
│     ├─ app/notify.py      提醒任务 CLI（--once / --dry-run / --json）
│     ├─ app/search/        查询理解、拼音、BM25 + 向量混合检索、建议词、黄金集
│     ├─ app/services/      检索打分（骨架期）+ ics 日历 + reminder 提醒 + RSS/Atom + sitemap/robots
│     ├─ tools/             verify_db / verify_ingest / verify_search / verify_user / verify_calendar / verify_vi / verify_rss / verify_seo
│     ├─ migrations/        Alembic：0002_init 复用 schema.sql，0003 匿名访客，0004 提醒表
│     └─ app/mock.py        14 条演示数据，与前端共用同一套字段
├─ packages/shared/         类型、分类枚举、演示数据（前后端单一事实源）
├─ assets/vi/               校徽与品牌素材放置说明（授权文件、色板、替换方法）
├─ infra/docker-compose.yml postgres / redis / meilisearch / api / web
└─ preview/index.html       零依赖静态预览，双击即可看视觉稿
```

## 2. 最快看到效果（无需安装任何依赖）

```powershell
start .\preview\index.html
```

`preview/index.html` 直接引用 `apps/web/app/globals.css`，因此样式与真实页面同源；内含 12 条演示数据和前端筛选/高亮逻辑，可以点分类、输关键词，用于确认视觉与交互方向。

## 3. 本地开发

前置：Node 22 + pnpm 9、Python 3.12。当前机器未安装 pnpm 且 npm registry 不可达，以下命令需在有网络的环境执行。

```bash
# 前端
corepack enable
pnpm install
pnpm --filter @nicheknow/web dev        # http://localhost:3000

# 后端
cd apps/api
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000   # http://localhost:8000/docs
```

前端默认请求 `http://localhost:8000`；**后端没起也能跑**——`lib/api.ts` 会回落到 `packages/shared/src/mock.ts` 的演示数据。

## 4. 用 Docker 一次起全栈

```bash
cd infra
docker compose up --build
# web  http://localhost:3000
# api  http://localhost:8000/docs
# meili http://localhost:7700
```

骨架阶段 api 容器只提供 mock 接口，尚未接入 Postgres/Meilisearch；`DATABASE_URL`、`MEILISEARCH_*` 等变量已预留（见 `.env.example`）。

## 5. API 一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查 |
| GET | `/v1/categories` | 12 类及各类条目数 |
| GET | `/v1/items?category=&campus=&need_signup=&page=&page_size=` | 列表、筛选、分页 |
| GET | `/v1/items/{id}` | 详情，未找到返回 404 |
| GET | `/v1/search?q=&category=&campus=&need_signup=&sort=&page=` | 关键词检索，返回 `highlight.title/summary`、`terms`（高亮词）与 `suggestion`（零结果兜底）；`sort` 取 `relevance`（默认）/ `latest` / `upcoming` |
| GET | `/v1/suggest?q=&limit=` | 搜索下拉建议，返回 `suggestions[{text,kind,count}]`；`q` 为空时给热词 |
| GET | `/v1/me` | 当前访客的收藏 / 订阅 / 反馈条数（需 `X-Client-Id` 头） |
| GET / PUT / DELETE | `/v1/me/favorites[/{item_id}]` | 收藏列表、收藏（幂等）、取消收藏 |
| GET / POST | `/v1/me/subscriptions` | 订阅列表、新建订阅（分类 / 校区 / 关键词至少填一个） |
| DELETE | `/v1/me/subscriptions/{sub_id}` | 取消订阅，成功 204 |
| GET / POST | `/v1/me/reports` | 反馈记录、提交反馈（信息有误 / 过期 / 重复 / 版权 / 其他） |
| GET | `/v1/calendar.ics?start=&end=&category=&campus=&q=` | 活动日历导出（RFC 5545，默认今天起 60 天，上限 366 天） |
| GET | `/v1/items/{item_id}.ics` | 单场活动加入日历 |
| GET | `/v1/me/feed.ics?days=` | 「我的订阅」合并日历（需 `X-Client-Id` 头） |
| GET / POST | `/v1/me/notifications[/{id}/read][/run]` | 提醒列表、标记已读、手动跑一次提醒任务 |
| GET | `/v1/feeds/rss.xml?category=&campus=&q=&limit=` | RSS 2.0 订阅源（零成本替代邮件推送，默认 20 条、上限 50） |
| GET | `/v1/feeds/atom.xml?category=&campus=&q=&limit=` | Atom 1.0 订阅源（字段同上） |
| GET | `/v1/sitemap.xml` | 站点地图（静态页 + 12 分类 + 已发布条目，`lastmod` 到天） |
| GET | `/v1/robots.txt` | 爬虫规则（屏蔽 `/v1/me`、`/mine`、`/report`、`/admin`，声明 sitemap） |
| GET | `/v1/admin/reports?status=&page=` | 管理后台：反馈列表（需 `X-Admin-Token` 头；未配 `ADMIN_TOKEN` 时整组 503） |
| POST | `/v1/admin/reports/{id}/resolve` | 处理反馈：`hide` / `remove` / `reject` + 备注，同时写审计日志 |
| GET | `/v1/admin/audit?target_type=&target_id=` | 审计日志（谁、对谁、从什么状态到什么状态） |
| GET | `/v1/admin/stats` | 待办概览（待处理 / 已处理 / 已驳回 / 已隐藏 / 已下架） |
| GET | `/v1/guides?q=&category=&campus=&page=&page_size=` | 办事指南列表（关键词 + 分类 + 校区，只出已发布） |
| GET | `/v1/guides/{slug}` | 办事指南详情（步骤 / 材料 / 时间 / 费用），未找到 404 |
| GET | `/v1/items/{id}/related?limit=` | 相关条目（同类目 / 同标签 / 同校区，带推荐理由），未找到 404 |
| GET | `/v1/items/{id}/guides?limit=` | 相关办事指南（同类目 / 关键词命中），未找到 404 |
| GET | `/v1/guides/{slug}/related?limit=` | 相关通知与活动（同类目 / 关键词命中），未找到 404 |
| POST | `/v1/admin/appeals/escalate?dry_run=` | 扫描超时申诉并写升级审计（幂等，可重复执行） |
| POST | `/v1/me/appeals` | 提交申诉（仅 hidden / removed 条目，理由 10–500 字） |
| GET | `/v1/me/appeals` | 我的申诉（匿名标识下的全部记录） |
| GET | `/v1/admin/appeals?status=` | 后台申诉列表（待处理置顶） |
| POST | `/v1/admin/appeals/{id}/resolve` | 受理（恢复条目）/ 驳回，写审计 |

个人向接口用**匿名访客标识**：浏览器首次访问生成 UUID 存 `localStorage["nk:client"]`，之后每个请求带
`X-Client-Id` 头；服务端用 `sha1(client_id)` 派生不可反推的 `user_id`，不写 cookie、不采集设备指纹（PRD §8.4）。
没有数据库时这部分自动回落到进程内内存实现，演示模式下同样可点、可刷新。

字段命名：后端 snake_case（`page_size`、`need_signup`、`published_at`），前端在 `packages/shared` 中映射为 camelCase，两边共用同一份 `Item` 类型。

测试（需先装依赖）：`cd apps/api && python -m pytest -q`。

## 6. 数据层与采集（已实现，可离线自检）

这一层刻意不依赖 ORM：表结构写在 `apps/api/app/db/schema.sql`，查询用参数化 SQL（`app/db/sql.py`），
因此**没有 SQLAlchemy / 数据库 / 网络也能用标准库 sqlite3 真跑一遍**。

```powershell
cd apps/api
$env:PYTHONIOENCODING = 'utf-8'
python tools\verify_db.py          # 建表 + 种子 + 外键 + 浏览/搜索/分页/日历，30 项断言
python tools\verify_ingest.py      # 合规拒绝 + 解析 + 分类 + 去重 + CLI 与 worker 端到端，41 项断言
python tools\verify_search.py      # 黄金集 + 同义词/错别字 + 拼音 + 下拉建议，96 项断言
python tools\verify_user.py        # 匿名身份 + 收藏/订阅/举报 + 内存回落，31 项断言
python tools\verify_calendar.py    # ICS 转义/折叠/时区 + 日历 SQL + 提醒去重 + notifications 表，94 项断言
python tools\verify_vi.py          # 校徽组件 / 图标 / PWA 清单 / 品牌色，30 项断言
python tools\verify_rss.py         # RSS 2.0 / Atom 1.0 结构与转义，34 项断言
```

真实数据库（本地 sqlite 起步，生产换 Postgres）：

```bash
pip install -r requirements.txt
set DATABASE_URL=sqlite+aiosqlite:///./dev.db      # PowerShell: $env:DATABASE_URL="..."
python -m app.db.seed                              # 建表 + 灌 12 类 / 13 来源 / 14 条演示数据
uvicorn app.main:app --reload --port 8000
# 生产：$env:DATABASE_URL="postgresql+asyncpg://user:pass@host:5432/nicheknow"; alembic upgrade head
```

采集（当前数据源为 `tests/fixtures/*.html` 离线夹具，真实适配器留到下一阶段）：

```bash
python -m app.ingest.run --fixture --db dev.db     # 跑一轮，打印入库/去重/拒绝报告
python -m app.worker --db dev.db --once            # worker 单轮（--interval 可常驻）
```

落地的硬约束：个人公众号/社交平台链接在建库前就被 `app/ingest/policy.py` 拒绝；正文只生成 200 字摘要，
不入库全文；A/B 级机构来源直接发布，C 级落 `draft` 待人工审核；同一活动多来源转载按标题归一 + SimHash 去重。

## 7. 骨架阶段的关键取舍

- **原生 CSS 而非 Tailwind**：当前环境无网络，无法验证 Tailwind 4 的构建链路；样式集中在 `globals.css`，组件结构已按可替换样式层设计，后续接入 Tailwind 不影响页面组件。
- **mock 优先**：没有数据库时也能演示完整链路（列表 → 筛选 → 搜索 → 详情），便于先对齐产品与视觉。
- **搜索先做"能用的启发式"**：标题命中 6 分、前缀 +2、标签 3 分、摘要/主办 1 分，按分数与时间排序；正式版的词典、同义词、向量召回与 RRF 融合见 `TECH_DESIGN.md` 第 4 节。
- **没有真实数据源**：所有条目均为虚构示例（如「梧桐树下新年音乐会」），仅用于界面演示，不代表真实活动。

## 8. 下一步（按优先级）

1. ~~接 PostgreSQL：Alembic 迁移、把 mock 换成真实查询~~（已完成：`schema.sql` + 仓库层 + `0002_init` 迁移，DB 不可用时自动回落演示数据）。
2. ~~采集流水线：白名单 → 解析 → 去重 → 入库~~（已完成离线闭环：`app/ingest/*` + `app/worker.py`；下一步接真实官网/机构号适配器与 Celery）。
3. ~~搜索替换为 Meilisearch + pgvector，补齐东大词典与同义词表~~（已完成离线内核：`app/search/*` + 96 项自检；生产索引待 Meili 上线后切换）。
4. ~~日历订阅（ICS）、收藏、订阅提醒、举报下架后台~~（收藏 / 订阅 / 举报 / **ICS 导出 / 24h 提醒** 已端到端打通，见 `/v1/me/*`、`/v1/calendar.ics` 与「我的 → 提醒」；邮件与微信推送渠道待接）。
5. ~~校徽等 VI 素材按授权文件替换 `preview` 与 `site-header` 中的占位标识~~（已完成：`components/school-mark.tsx` 支持 `NEXT_PUBLIC_SEU_MARK` 一键替换 + 失败回退；`app/icon.svg` 站点图标、`app/manifest.ts` 主题色；素材与合规说明见 `assets/vi/README.md`）。
6. 内容与运营：真实来源适配器（60 官网 + 20 授权号）、来源健康度看板、D1–D30 冷启动内容补齐。

## 9. VI 与品牌（第 5 步）

- **校徽**：页头左上固定位，`SchoolMark` 组件在未配置 `NEXT_PUBLIC_SEU_MARK` 时显示字母占位（SEU / 1902），配置后改为学校 VI 授权图片，加载失败自动回退，不出现破图。
- **站点名**：右上角固定「泥车知道」，全站唯一来源 `SITE_NAME`（`packages/shared/src/index.ts`）。
- **配色**：深绿 `#0B5D3B`、中绿 `#127A4B`、浅绿 `#E7F1EA`、金黄 `#E8B23A`、米白 `#FAFBF7`，全部在 `apps/web/app/globals.css` 的 `:root` 中定义为变量。
- **合规**：不自行重绘校徽；站点名与域名不含「东南大学」字样；页脚保留「非官方」声明与侵权下架入口。
- 素材放置与替换步骤见 [`assets/vi/README.md`](assets/vi/README.md)。

## 10. 日历订阅与提醒（第 6 步）

- **导出**：`/v1/calendar.ics`（全站，可按 `category`/`campus`/`q` 过滤）、`/v1/items/{id}.ics`（单场）、
  `/v1/me/feed.ics`（按订阅合并）三条出口，都是标准 RFC 5545：`TZID=Asia/Shanghai`、75 字节折叠、
  `\,`/`\;`/`\n` 转义、`UID` 用 `{event_id}@nicheknow.cn` 保证手机端去重。
- **提醒**：`app/worker.py` / `app/notify.py` 扫未来 24 小时的活动，按「分类 / 校区 / 关键词」匹配活跃订阅，
  写 `notifications` 表；唯一索引 `(subscription_id, event_id)` 保证重复运行不重复提醒。
  生产环境用 systemd timer 或 APScheduler 每 15 分钟跑一次（MVP 不引入 Celery）。
- **前端**：详情页「加入日历」、日历页「订阅全部活动 / 导出我的订阅日历」、「我的 → 提醒」可手动生成并标记已读；
  静态预览 `preview/index.html` 的「导出日历」是纯前端生成同一格式的 `.ics`，免装依赖即可体验。
- **边界**：只做「生成 + 落库」，邮件/微信推送渠道未接；没有订阅时导出接口返回 404 并给出中文提示。

## 11. 订阅源 RSS / Atom（第 7 步）

为什么不接邮件：SMTP 要账号、要发信额度、还容易进垃圾箱——对「想第一时间知道讲座」的用户，
**RSS 是零成本的等价物**。任何阅读器（Feedly / Inoreader / NetNewsWire / 手机自带）粘一个地址即可。

- **两个出口**：`/v1/feeds/rss.xml`（RSS 2.0）与 `/v1/feeds/atom.xml`（Atom 1.0），
  都支持 `category` / `campus` / `q` 过滤——「只要九龙湖的讲座」就是
  `/v1/feeds/rss.xml?category=lectures&campus=jiulonghu`。
- **为什么手写生成器**：只有两种格式、字段固定，一百多行即可；关键是 XML 转义必须自己兜住
  （标题里一个 `&` 或 `]]>` 就能让整份 feed 静默解析失败）。`app/services/rss.py` 里
  `xml()` / `attr()` / `cdata()` 三个函数各管一段，并清掉 XML 1.0 非法控制字符。
- **空结果返回 200 空 channel**，不返 404：阅读器对 404 的处理普遍不友好（会标成订阅失效）。
- **发现机制**：`app/layout.tsx` 的 `alternates.types` 让浏览器/阅读器自动发现订阅源，页脚也给了
  「RSS 订阅 / Atom 订阅」两个入口。
- **自检**：`python tools\verify_rss.py`（34 项，`xml.etree` 真解析后逐字段比对，含转义、控制字符、
  空 feed、时间格式）。

## 12. SEO（第 8 步）

- **单一数据源**：站点地图由 API 生成（`/v1/sitemap.xml`），Web 侧在 `next.config.ts` 里用 rewrite
  把 `/sitemap.xml`、`/robots.txt` 转发到 `/v1/...`。这样 sitemap 里的 URL 与真实可访问页面永远一致，
  不会出现「收录了但 404」。
- **收录范围**：首页、`/search`、`/calendar`、`/about`、12 个分类页、所有 `published` 条目；
  `lastmod` 收敛到 `YYYY-MM-DD`（Google 只认到天），脏日期回落到今天而不是丢掉整条。
- **robots**：屏蔽 `/v1/me`、`/mine`、`/report`、`/admin`（个人向与举报表单不该被索引），并声明 sitemap。
- **结构化数据**：条目详情内联 JSON-LD（活动用 `Event`、通知用 `Article`），带 `startDate`/`endDate`/
  `location`/`organizer`/`isBasedOn`，让搜索结果能出富摘要；同时给 canonical 与 OpenGraph。
- **XSS 细节**：JSON-LD 里 `JSON.stringify(...).replace(/</g, "\\u003c")`——标题含 `</script>` 时不会提前闭合。
- **自检**：`python tools\verify_seo.py`（45 项：XML 真解析、条目数、转义、脏日期、robots 规则、Web rewrite 与页面断言）。

## 13. 管理后台（第 9 步）

举报如果只入库没人看，等于没做——所以第 9 步补上「有人能处理」的闭环。

- **入口**：`/admin`（`apps/web/app/admin/page.tsx`），口令存 `localStorage` 的 `nk:admin`，
  每个请求带 `X-Admin-Token` 头；口令本身只在服务端 `ADMIN_TOKEN` 环境变量里，**不落库、不进日志、不进 URL**。
- **默认关闭**：`ADMIN_TOKEN` 为空时 `/v1/admin/*` 一律 503。演示环境忘了配口令不会「裸奔」；
  配了口令但请求没带 → 401，带错 → 403（`hmac.compare_digest` 定长比较，不泄漏前缀）。
- **三个动作**：
  | 动作 | 反馈状态 | 条目状态 | 说明 |
  |---|---|---|---|
  | `hide` | `open → handled` | `published → hidden` | 列表与搜索不再出现，直链仍可访问 |
  | `remove` | `open → handled` | `published/hidden → removed` | 直链 404，**不可逆** |
  | `reject` | `open → rejected` | 不变 | 条目没问题，只关反馈 |
- **状态机**：条目只能单向收紧（`draft|published → hidden → removed`），`removed` 是终态；
  反馈只能从 `open` 出边，重复处理返回 409。规则写在 `app/services/moderation.py`（纯函数），
  仓库层只负责落库——所以这套判断能脱离 FastAPI 单独断言。
- **审计**：每次处理写 `audit_logs`（谁、对谁、`from_status → to_status`、备注、时间），
  `hide`/`remove` 会同时记「反馈」和「条目」两条；表只增不改，没有删除接口。
- **并发**：`UPDATE ... WHERE status = :from_status`，两个管理员同时点同一条只有一次生效。
- **自检**：`python tools\verify_admin.py`（57 项：鉴权四态、状态机合法/非法迁移、审计 id 可重放、
  SQL 在 sqlite 上真执行、迁移链、路由与页面断言）。

启动方式：

```bash
# PowerShell
$env:ADMIN_TOKEN="换成你自己的长口令"
uvicorn app.main:app --reload --port 8000
# 然后打开 http://localhost:3000/admin 输入同一口令
```


## 14. 办事指南（第 10 步）

活动是「什么时候去哪」，办事是「去哪办、带什么、几步、多久」。这类内容没有时间与报名，
但决定了站点能不能当工具用——所以单独建表、单独检索、单独页面。

- **数据**：`guides` 表（`app/db/schema.sql`），字段含 `dept`（办理单位）、`venue`/`hours`（地点与时间）、
  `duration`/`fee`（多久、多少钱）、`materials`/`steps`（带什么、怎么办，按换行存）、`keywords`。
  演示数据 10 条在 `app/db/guide_seed.py`，**均为示例，以官方最新公告为准**。
- **接口**：`GET /v1/guides?q=&category=&campus=&page=`、`GET /v1/guides/{slug}`；
  只返回 `status='published'`，未知分类 422，找不到 404，列表带派生字段 `summary`
  （`时长 · 费用 ｜ 地点`），前端不用自己拼。
- **打分**：标题整串 6 / 标题前缀 +2 / 关键词 4 / 部门 2 / 材料 2 / 步骤 1 / 地点 1，
  同一词可能多字段命中——这是有意的：`补办` 同时出现在标题和关键词里时，这条本来就该排得更前。
- **页面**：`/guides`（列表 + 关键词框 + 分类/校区筛选）、`/guides/[slug]`（步骤渲染成时间线，
  材料、时间、电话、费用成组展示，底部提示「以官方公告为准」）。
- **自检**：`python tools\verify_guide.py`（62 项：切行、归一化、七档打分、过滤与排序、
  摘要拼接、校验规则、种子数据完整性、SQL 在 sqlite 上真执行、路由与页面断言）。

```bash
# 单跑（本机离线可跑）
python tools\verify_guide.py
```


## 15. 申诉流程（第 11 步）

举报处理是管理员单方面的动作，被处理方应当有申辩的机会——所以补上「举报 → 处理 → 申诉 → 复核」的闭环。

- **谁能申诉**：只有条目处于 `hidden`（已隐藏）或 `removed`（已下架）时才能提交；`published` 的条目没人拦你，不需要申诉。
- **流转**：`pending` 只能出边到 `accepted` / `rejected`，出边后再处理返回 409；同一条目同一用户只允许一条
  `pending`（`appeals` 表的部分唯一索引 `idx_appeals_open` 兜底）。
- **恢复到哪**：受理时按审计日志里「被隐藏/下线之前的真实状态」回滚（`hidden → published`，
  `removed → hidden|published`），取不到历史时保守处理（`hidden → published`、`removed → hidden`）。不做「一律恢复 published」。
- **理由校验**：10–500 字（`app/services/appeal.py` 的 `validate_reason`），太短敷衍、太长当留言板都不行。
- **审计**：受理写两条（申诉 + 条目），驳回写一条；`audit_logs.target_type` 扩展为 `report|item|appeal`。
- **接口**：
  - 用户侧 `POST /v1/me/appeals`（`X-Client-Id` 匿名标识）、`GET /v1/me/appeals`
  - 后台 `GET /v1/admin/appeals?status=`、`POST /v1/admin/appeals/{id}/resolve`、`GET /v1/admin/appeals/stats`
- **页面**：`/mine` 的「申诉」tab（提交表单 + 我的申诉记录）、`/admin` 的「申诉复核」区块（受理 / 驳回）。
- **自检**：`python tools\verify_appeal.py`（61 项：理由校验、可申诉状态、恢复目标、id 可重放、
  状态机、SQL 在 sqlite 上真执行、部分唯一索引拒绝重复、路由与页面断言）。

```bash
# 单跑（本机离线可跑）
python tools\verify_appeal.py
```

## 16. 来源健康度（第 12 步）

采集是无人值守的：某个官网改版、证书过期、公众号停更，都不能让首页悄悄变空。
这一步给每个来源记「最近一次成功、连续失败几次、上次错在哪」，并在后台提供一个可处置的看板。

### 判定规则

| 状态 | 触发条件 | 建议动作 |
| --- | --- | --- |
| 正常 `healthy` | 最近一次成功在窗口内、无连续失败 | 按计划巡检 |
| 长期未更新 `stale` | 超过该等级窗口未成功（A 级 3 天 / B 级 7 天 / C 级 14 天） | 检查改版或停更，必要时换备份来源 |
| 连续失败 `failing` | 连续失败 ≥ 3 次 | 看最后一次错误：网络、反爬还是结构变化 |
| 已暂停 `paused` | 连续失败 ≥ 5 次自动停用，或人工暂停 | 确认恢复条件后手动恢复 |
| 从未成功 `unknown` | 没有 `last_ok_at` | 先手动跑一次采集，确认解析规则 |

阈值集中在 `app/services/health.py` 的 `STALE_DAYS` / `FAILING_AFTER` / `AUTO_PAUSE_AFTER`，
判定是纯函数，便于离线断言。

### 采集回写

`app/ingest/run.py` 在每轮采集结束时调用 `report_source_health()`：

- 该来源**产出了入库条目或重复跳过** → 记为成功：`last_ok_at` 更新、失败计数清零、错误清空；
- 该来源**整批被拒**（合规、解析失败） → 记为失败：失败计数 +1、写入 `last_error`，达到 5 次自动 `is_active = 0`；
- 自动暂停只停采集，不删历史条目，恢复后从下一轮继续。

### 后台接口与页面

| 接口 | 说明 |
| --- | --- |
| `GET /v1/admin/sources?status=` | 来源健康度列表（按严重程度排序），`status` 非法返回 422 |
| `GET /v1/admin/sources/stats` | 各状态计数、正常率、需要关注的来源 id |
| `POST /v1/admin/sources/{id}/active` | `{"active": true}` 恢复、`false` 暂停；恢复时失败计数清零 |

`/admin` 页面新增「来源健康度」表格：状态徽标、上次成功距今、连续失败数、最近错误、建议与暂停/恢复按钮。

### 自检

```bash
cd apps/api
python tools/verify_health.py    # 78 项：阈值 / 判定 / 打分 / SQL 真执行 / 采集回写 / 接线
```

边界：健康度只回答「采集是否正常」，不代表内容质量；暂停是自动的，恢复必须人工确认。

## 17. 相关推荐（第 13 步）

详情页不能是「死胡同」：看完一条讲座，应该能顺手看到同类活动；办一件事之前，应该能看到相关的通知与截止时间。
这一步把「条目 ↔ 条目」「条目 ↔ 指南」「指南 ↔ 条目」三个方向的推荐接上，规则全部是纯函数。

### 打分规则

| 关系 | 权重 | 说明 |
|---|---|---|
| 同类目 | 3.0 | 最强的信号：看讲座的人大概率还想看讲座 |
| 共同标签 | 每个 2.0，封顶 6.0 | 如「人工智能」「补办」；避免标签多的一方通吃 |
| 标题二元组重叠 | 每个 0.5，封顶 2.0 | 只在没有共同标签时启用，防止「大学」这类泛词误伤 |
| 同校区 | 1.0 | 兜底：至少是能去的地方 |
| 同来源 | 0.5 | 同一发布单位的内容通常相关 |

- **宁缺毋滥**：条目推荐的分数必须 > 0 才返回，没有相关就返回空数组，不拿随机内容凑数；
- **指南不加校区分**：同校区指南几乎覆盖所有条目，加了就变成「谁都能推荐」；
- 指南 → 条目另算：同类目 3 分 + 指南关键词命中 2 分/个（封顶 6），保证「图书馆借阅」能找到「考试周延长开放」；
- 排序：分数降序 → 时间降序（同分时新的在前）；`limit` 夹在 1–8；
- 每条结果带 `reason`（`同类目` / `同标签 · xx` / `同校区`），前端直接展示，不用猜。

### 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/v1/items/{id}/related?limit=4` | 相关条目；条目不存在 404 |
| GET | `/v1/items/{id}/guides?limit=3` | 相关办事指南 |
| GET | `/v1/guides/{slug}/related?limit=4` | 相关通知与活动 |

### 页面

- 条目详情页：正文下方「相关条目」（最多 4 条）+「相关办事指南」（最多 3 条）；
- 指南详情页：「相关通知与活动」（最多 4 条），放在操作按钮上方；
- 无数据库时前端用同类目演示数据兜底，保证骨架可独立演示。

### 自检

```bash
cd apps/api
python tools/verify_related.py   # 54 项：标签/打分/理由/排序/排除/指南三向/取数回落/接线
```

## 18. 申诉时限与自动升级（第 14 步）

申诉提上来最怕「没人管」：条目还被隐藏着，用户等三天也没回音。这一步给申诉加一条时间线，
到点自动升级提醒，把「沉底的申诉」变成后台一眼能看见的红色条目。

### 时限

| 已等待 | 级别 | 含义 | 后台表现 |
|---|---|---|---|
| < 24 小时 | 正常 | 在时限内 | 无标记 |
| ≥ 24 小时 | 临近超时 | 该看了 | 金色「临近超时」徽标 |
| ≥ 48 小时 | 已超时 | 超出承诺时限（SLA） | 红色「已超 48 小时」 |
| ≥ 72 小时 | 已升级 | 定时任务写一条 `action=escalate` 审计 | 实心红「已超 72 小时」+ 计入统计 |

- **级别是算出来的，不落库、不改状态**：申诉状态仍然只有 `pending / accepted / rejected`，
  升级不会让用户误以为「已经被处理了」；
- 定时任务 `python -m app.escalate --once`（生产用 systemd timer 每小时一次）；
- **幂等**：审计 id = `esc-` + `sha1(申诉id|级别)[:12]`，重复扫描不会刷重复记录；
- 后台 `POST /v1/admin/appeals/escalate` 可手动触发（带 `dry_run=true` 只看不写）；
- `GET /v1/admin/appeals` 的每条记录带 `age_hours` 与 `sla_level`，`/appeals/stats` 多一个 `overdue_appeals`。

### 自检

```bash
cd apps/api
python tools/verify_escalation.py   # 51 项：解析/时长/四档/幂等 id/SQL 真执行/内存回落/接线
```

## 19. 搜索排序（第 15 步）

「搜索要好」不只是排得准，还要能按场景换一种看法：找**这周有什么**要按时间正序看，
回看**最近发了什么**要按发布时间倒序，而默认那一屏应该是相关度。

| 取值 | 含义 | 排法 |
|---|---|---|
| `relevance`（默认） | 相关度 | `0.55·rel + 0.20·fresh + 0.15·auth + 0.10·complete` |
| `latest` | 最新发布 | 按 `starts_at`（无则 `published_at`）倒序 |
| `upcoming` | 即将开始 | **只要还没开始的**，按 `starts_at` 正序；纯通知不出现 |

实现要点：

- 排序发生在**打分之后、分页之前**（`SearchEngine._reorder`），否则「最新」第一页可能不是真最新；
- `upcoming` 是过滤而不是排序：用 `datetime.now(timezone.utc)` 判断，演示数据里 12 月的活动都能命中；
- 空关键词也走同一套（`browse(sort=...)`），所以「分类 → 即将开始」是一条可用路径；
- 非法取值在路由层被 `Literal` 拦成 422，引擎层再抛 `ValueError` 兜底（自检直接调引擎）；
- 前端 `/search` 用 `?sort=` 保留可分享链接，chip 以 `data-on` 高亮；`searchMock` 同样支持，
  断网演示时切换排序也会真的变序。

### 自检

```bash
cd apps/api
python tools/verify_search.py   # 107 项（其中 8.7 节 11 项专测排序）
```

## 20. 静态预览补齐（第 16 步）

`preview/index.html` 是给外部访客看的零依赖演示页（部署在 GitHub Pages），之前只能看列表。
这一步把它补到「能动手试」：

| 能力 | 做法 | 与生产的一致性 |
|---|---|---|
| 排序 | 结果头三枚 chip：相关度 / 最新发布 / 即将开始 | 与 `/v1/search?sort=` 同名同语义 |
| 详情展开 | 点标题就地展开（不跳页，避免预览需要路由） | 字段与条目详情页一致 |
| 相关条目 | 按「同类目 + 标题/摘要二元组重合」取 3 条 | 与 `services/related.py` 的打分同思路 |

实现要点：

- `itemMoment()` 从 `date` 文本里解析「12月9日 19:00」；`upcoming` 要求**带时间且晚于当前时刻**，
  纯通知（只有发布日期）不会出现在「即将开始」里；
- 排序、详情、相关全部在前端算，预览仍不依赖任何接口，双击即可打开；
- 单文件版由 `python tools/make_standalone_preview.py` 生成（CSS 内联，约 6.5 万字节）；
- `apps/api/tools/check_preview_js.py` 现在会断言 `sort-row`/`setSort`/`toggleDetail`/`relatedItems`
  以及单文件版里这些区块都在。

### 自检

```bash
cd apps/api
python tools/check_preview_js.py     # 内联 JS 语法 + 关键区块 + 单文件版
```

## 22. 公开来源页（第 18 步）

地址 `/sources`，数据来自 `GET /v1/sources`（公开，无需口令）。

为什么要做：聚合站最容易被问的一句是「你这些信息哪来的」。与其在关于页写一段话，不如把**每个来源的状态摊开**——
谁在采、采了多少条、最近一次成功是什么时候、有没有停。

| 字段 | 含义 | 注意 |
|---|---|---|
| `tier` | A/B/C 级 | 决定更新窗口（3/7/14 天），也决定页面分组 |
| `platform` | website / wechat_org / rss / manual | 页面上显示为「官网 / 机构公众号」 |
| `item_count` | 已收录条数 | **只算 published**，草稿不计入 |
| `status` | healthy / stale / failing / paused / unknown | 由 `services/health.assess` 统一判定，与后台同源 |
| `last_ok_at` | 最近一次成功抓取 | 空值显示「尚未」，不显示 `last_error` 原文 |

三条刻意设计：

1. **不暴露 `last_error`**：错误信息里可能带内部地址或堆栈，公开页只给「抓取失败」这种结论态。
2. **计数只算已发布**：否则「收录 3 条」点进去只有 1 条能看，比不显示更伤。
3. **没有数据库也能打开**：`source_repo.list_sources(None)` 用种子数据 + 条目映射回落，页面永远不白屏（前端 `lib/sources.ts` 还有第二层回落）。

页面上还有一段「还没接的来源」，把研究生院与就业中心为什么没接写清楚——**承认缺口比假装完整更可信**。

自检：`python tools/verify_sources.py`（29 项：回落、计数口径、状态判定、SQL 真执行、路由/页面/导航/样式接线）。

## 21. 官网适配器（第 17 步）

第 17 步把「采集」从夹具推进到**真实官网**，并做成**声明式**的：每个来源只描述
「列表项长什么样、链接在哪、日期在哪」，解析器是一套通用 `html.parser` 状态机。
新增来源是加一条 `Spec`，不是复制一份解析代码。

| 来源 id | 站点 | 列表项 | 链接 | 日期 |
|---|---|---|---|---|
| `seu_jwc` | 教务处 `jwc.seu.edu.cn` | `li.msg-text-item` | `div.msg-text-title a[title]` | `span.msg-text-date`（`YYYY-MM-DD`） |
| `seu_lib` | 图书馆 `lib.seu.edu.cn` | `li.list-item` | `a.name[title]` | `span.time`（`MM-DD`，按「不晚于今天」推年份） |
| `seu_arch` | 建筑学院 `arch.seu.edu.cn` | `li.news` | 标题在 `div.news_title` 里（无 `title` 属性） | `div.news_time`（`YYYY-MM-DD`） |

为什么是这三个：教务处信息密度最高、图书馆活动多、建筑学院更新勤；三者的列表结构**互不相同**
（日期在右 / 在左 / 在标题下方，标题取 `a[title]` / `a.name` / `div` 文本），
正好用来验证通用引擎不是只对一家站点过拟合。

**暂未接入**：经济管理学院、自动化学院、研究生院、就业中心——前两家首页是门户 + 轮播结构，
列表项里混着导航与重复图，需要单独适配；后两家本机 DNS 解析不到。
宁可少接一家，也不把导航当新闻入库。


### 抓取链路

```
列表页 → parse_list(html, base, spec) → Candidate(url, title, published_at)
      → policy.check_url()（公众号 / 微博 / 小红书等一律拒绝）
      → fetch_html() 抓详情页（每条间隔 0.8s）
      → RawDoc → pipeline.process() → 分类 / 去重 / 入库
      → report_source_health() 回写来源健康度
```

要点：

- **不引第三方解析库**：`html.parser` 足够处理这个列表页，也保证无网络环境仍能跑自检；
- 教务处标题只取 `div.msg-text-title` 里的 `a`——`li` 里第一个 `a` 是分类（「教务信息」），
  早先版本把它当标题，结果列表第一条永远是分类页；
- 图书馆首页混着 `javascript:void(0)` 与问卷星外链，解析阶段就按协议白名单丢掉；
- 列表里混着的 `mp.weixin.qq.com` 链接不会被无声丢弃：它们进 `rejected`，
  既出现在报告里，也让来源健康度知道「这批里有被策略挡下的」；
- 详情页抓取失败不中断整批：记一条 `rejected` 继续下一条，单条失败不会拖垮整轮。

### 命令

```bash
cd apps/api
python -m app.ingest.run --source seu_jwc --limit 3 --db .tmp-adapter/real.db
python -m app.ingest.run --source seu_lib --limit 3 --db .tmp-adapter/real.db
python -m app.ingest.run --source seu_jwc --limit 5 --dry-run --json   # 只看报告
python tools/verify_adapter.py          # 离线：夹具解析 + 入库链路 + CLI 接线
python tools/verify_adapter.py --live   # 联网：真的抓一遍教务处首页
```

### 实测（2026-12-04）

- 教务处首页解析出 **108 条**、图书馆 **16 条**、建筑学院 **36 条**，日期全部带 `+08:00`；
- 教务处取前 3 条抓详情入库：2 条 `academics/notice`、1 条 `arts/event`；
- 图书馆取前 3 条入库，来源健康度变成 `正常2`；
- 用 `MOOC` 搜索能命中这 3 条——真实抓来的数据直接进了检索链路；
- 来源健康度显示 `正常1 · 从未成功12`（其余来源还没接）。

### 边界

- 正文抽取仍是规则化的（标题/时间/校区/主办），复杂版式需要针对性适配器；
- 目前接了教务处、图书馆、建筑学院三个来源，其余按 `SPECS` 逐家补（每加一家：`Spec` + 夹具 + 断言）；
- 部分二级站点（研究生院、就业中心）本机 DNS 解析不到，暂未接入；
- 抓取前需确认目标站点的 robots / 转载政策，本项目的原则是**只存标题、摘要与回链**。

## 23. 来源 → 条目（第 19 步）

「来源健康度」告诉运营哪个源挂了，「来源页」告诉访客数据从哪来，但两者都不能回答一个更实际的问题：**这个来源到底收录了什么**。这一步把来源和条目打通。

| 入口 | 行为 |
|---|---|
| `/sources` 每行的「N 条」 | 变成链接，进 `/sources/{id}` |
| `/sources/{id}` | 来源名 + 机构类型 · 平台 · 状态 + 收录总数，下面是该来源的条目列表（分页 10 条/页） |
| `GET /v1/items?source=seu_jwc` | 按来源过滤（`source` 参数，最长 40 字符） |

实现要点：

- 过滤条件本来就在 `app/db/sql.py` 的 `_where(source_id=...)` 里，这一步只是把它从 `sql.list_items` / `count_items` 一路透传到 `repo.list_items` 与 `/v1/items`；`count_items` 也补了 `source_id`，否则「总数」会和列表对不上。
- 内存回落（`_mock_list`）用 `seed_data.ITEM_SOURCE` 建允许集合过滤，演示模式同样点得动。
- 空态文案区分两种原因：新来源只进草稿（`draft`）不公开，所以「暂无内容」不等于「抓取失败」，提示里给了这条说明。
- 分页沿用分类页的 `?page=` 方案，不做无限滚动——条目数在几十条量级，翻页更可预期。

自检：`python tools/verify_sources.py`（42 项，含一条真跑 SQL 的断言：`source=seu_jwc` 的结果条数必须多于 0、少于全量，且与 `count_items` 一致）。

## 24. 搜索按来源筛选（第 20 步）

来源页解决了「这个源收录了什么」，但用户真正会用的入口是搜索框。这一步让「来源」成为搜索的一个维度：`/search?source=seu_jwc&q=考试`。

| 位置 | 行为 |
|---|---|
| `GET /v1/search?source=` | 与 `q/category/campus/need_signup/sort` 并列的过滤条件 |
| `/search?source=` | 带上该参数时结果只来自这个来源；来源页的「在搜索中查看」直接跳过去 |
| 空关键词 | 走 `browse(source=...)`，等价于「只看这个源」 |

实现要点：

- 条目模型上没有 `source_id`（只有 `source_name`），所以匹配走两条路：`SOURCES_RAW` 的 id→名称映射，以及 `seed_data.ITEM_SOURCE` 的采集映射。生产接库后前者即可覆盖。
- 过滤放在**候选集收紧**这一步，而不是分页之后——否则「第 2 页全是空」这种毛病会很难查。
- 来源过滤也算「有筛选条件」：词面命中被过滤光时，允许退化为该来源内的条件浏览，而不是直接给零结果。
- 前端 `lib/api.ts` 的 `SOURCE_NAME` 表兼作 `searchMock` 的本地过滤，断网演示时同样点得动。

自检：`python tools/verify_sources.py` 55 项（新增 13 项：引擎签名、候选收紧、路由/页面接线，以及真跑 `search("考试", source="seu_jwc")` 与「不匹配来源必须为空」）。

## 25. 数据看板（第 21 步）

`/stats`（接口 `GET /v1/stats`）回答三个不问自明的问题：**总共多少、最近有没有在更新、都长什么样**。

| 卡片 | 口径 |
|---|---|
| 收录条目 | `status=published`，活动/通知按 `kind` 拆分 |
| 本周新增 | `published_at >= now - 7d` |
| 一周内活动 | `starts_at` 落在 `[now, now+7d]`，且 `kind=event` |
| 办事指南 | 指南表全部（不含草稿语义，指南数量少、全量可展示） |
| 有内容的来源 | 活跃来源中 `item_count > 0` 的数量 |

设计取舍：

- **只算已发布**。草稿、已隐藏、已下线一律不计——看板要是把「被下架的内容」算进总量，运营会误判。
- 「本周新增」用**发布日期**，不是活动日期：读者关心「这周有没有新东西进来」。
- 「一周内活动」用 `starts_at`，且**只统计还没开始的**：已经结束的活动列进去没有意义。
- 分类条形的宽度按**最大值**归一（不是按总量），否则 12 个分类全是细线，看不出差异。
- 演示模式：后端不可用时 `demoStats()` 用同一套 mock 现算，页面结构与真实环境一致，不会出现空白看板。

自检：`python tools/verify_stats.py` 41 项（口径、7 天窗口边界、时区解析、对象行兼容、路由/页面/样式/导航接线）。

## 26. 采集运行记录（第 22 步）

采集跑没跑、抓到多少、为什么失败——原来只能翻终端输出。现在每跑一次就写一条 `crawl_runs`，后台「最近采集」一眼看完。

| 字段 | 含义 |
| --- | --- |
| `started_at / finished_at` | 开始与结束（Asia/Shanghai，秒级） |
| `fetched` | 候选条数（列表页解析出来的） |
| `inserted` | 实际入库条数 |
| `duplicates / rejected` | 去重跳过 / 合规拒收 |
| `duration_ms` | 历时 |
| `status` | `ok`（入过库）/ `empty`（抓到了但都是重复）/ `failed`（没抓到或全被拒） |

三条约定：

1. **状态由数据算，不由人填**：`run_status(fetched, inserted, rejected)` 是纯函数，`ok/empty/failed` 三态只有这一个来源，避免「日志里写成功、库里其实没进」。
2. **ID 可重放**：`run-` + `sha1(source_id|started_at)[:12]`，同一来源同一秒重复跑只留一条（`ON CONFLICT DO NOTHING`）。
3. **失败也留痕**：抓取异常把原因写进 `error`，后台表格里直接显示——排查时不用再去翻 CI。

接口：`GET /v1/admin/runs?limit=10`（口令同后台），返回 `{ items, total, stats }`，`stats` 是 24 小时次数 / 失败数 / 平均耗时 / 最近一次。

自检：`python tools/verify_runs.py` 39 项（三态判定、ID 幂等、耗时容错、24 小时窗口、sqlite 真落库、内存回落、路由与页面接线）。

## 27. 定时采集（第 23 步）

采集不能靠人手跑。这一节是 systemd 单元，不引入 Celery / APScheduler：一个 `oneshot` 服务 + 一个 `timer`，跑完就退出。

| 文件 | 作用 |
| --- | --- |
| `deploy/systemd/nicheknow-ingest.service` | 跑一轮 `python -m app.ingest.batch --limit 5` |
| `deploy/systemd/nicheknow-ingest.timer` | 每天 06:10 / 12:10 / 18:10，重启后补跑，随机延迟 5 分钟 |
| `apps/api/app/ingest/batch.py` | 逐来源调用既有采集入口，单源失败不影响其它源 |

三个选择：

1. **一次跑全部来源，而不是一个来源一个 timer**。单元数量不随来源增长；日志在一处，`crawl_runs` 里也按来源分行。
2. **`Persistent=true`**。机器夜里重启，第二天开机会把错过的那次补上，不会整天没有新内容。
3. **`RandomizedDelaySec=300`**。三个来源本来就在不同域名，打散只是礼貌；但如果以后把同一学院的多个栏目都接进来，它能避免同一秒并发。

失败处理沿用第 22 步：每来源的 `status=failed` 与 `error` 会写进 `crawl_runs`，后台「最近采集」直接可见；连续失败 5 次由来源健康度自动暂停。

**失败再试一轮**：`--retries 1`（默认）时，第一轮失败的来源等 `--retry-delay`（默认 15 秒）后重跑，成功的来源不重跑；两轮都失败才汇总为「仍失败」。dry-run 不等待；要单轮结果就加 `--retries 0`。

自检：`python tools/verify_schedule.py` 42 项（单元键值、入口接线、批量覆盖全部来源、部分失败退出码、重试行为、文档命令、无新依赖）。

## 28. 搜索里的办事指南（第 25 步）

「补办学生证」这种查询，用户要的不是一条通知，而是「去哪办」。搜索结果现在会顺手带 3 条指南。

- 后端 `GET /v1/search` 的响应多一个 `guides` 数组（`GuideHit`：id/slug/title/dept/category/campus/summary/分类与校区中文名）。
- 只带 3 条、只在一页里出现在结果上方——指南是入口，不该挤掉条目。
- 检索复用指南自己的打分（标题 6 / 关键词 4 / 部门 2 …），与 `/guides` 页同一套，不另写一份规则。
- 前端 `search/page.tsx` 渲染 `.guide-hits` 条：金色左边框 + 药丸链接，点进 `/guides/{slug}`。空关键词不查指南（浏览态没有「相关指南」可言）。

自检：`python tools/verify_search.py` 116 项（新增 9 项：模型字段、路由接线、只带 3 条、前端归一化、页面与样式、`补办` 能命中 `student-card-reissue`）。

## 29. 站点地图收录指南（第 26 步）

`/v1/sitemap.xml` 原来只有条目，办事指南是「常青页」却进不了搜索结果，等于白写。现在一并收录：

- `build_sitemap(items, *, guides=None, today=None)`：指南链接 `/guides/{slug}`，`lastmod` 用 `updated_at`，`priority` 0.7（高于普通条目的 0.6）。
- 条目按 `MAX_URLS=5000` 截断，指南不截断——指南是人工维护的，数量有限且每条都值得被搜到。
- 没有 `slug` 的行直接跳过，不生成空链接。
- `/v1/robots.txt` 无需改动：它只声明 `Sitemap:` 指向这份文件。

自检：`python tools/verify_seo.py` 54 项（新增 9 项：指南全收录、用 slug、无重复链接、权重、lastmod、缺 slug 跳过、不传 guides 时不出现、路由接线）。

## 30. 首页「本周」条（第 28 步）

首页第二屏给一条横向概览，回答「最近有什么新的」——不用先点进看板。

| 指标 | 来源 | 口径 |
|---|---|---|
| 条新增 | `stats.thisWeek.newItems` | `published_at` 落在最近 7 天 |
| 场活动即将开始 | `stats.thisWeek.upcomingEvents` | `starts_at ∈ [now, now+7d]` 的 event |
| 个来源有内容 | `stats.totals.sourcesWithItems` | 至少一条已发布条目的来源 |

- 数据来自 `GET /v1/stats`（与 `/stats` 页同一接口，不新增后端）；接口不可用时 `getStats()` 回落到 `demoStats()`，条上标「演示数据」。
- 两个出口：「看日历」`/calendar`、「数据看板」`/stats`——条本身不是链接，避免整块可点造成的误触。
- 预览页同款 `#week-facts`，用演示时钟 `2026-12-04 09:00` 现算，保证离线也能看到非零数字。

自检：`python apps/api/tools/verify_stats.py`（52 项，含本周条 11 项）。

## 31. 条目详情回链来源（第 29 步）

详情页原来只写「来源：东南大学教务处」这行字——知道是谁发的，但没法顺藤摸瓜看「这个来源还收录了什么」。

- 数据：`Item` 增加 `source_id: str = ""`（`app/schemas.py`）；`item_sources` 的映射在种子与采集时都会写 `items.source_id`，`repo.row_to_item` 用 `_source_id(row)` 读取，**缺列时回落空串**（旧行/内存字典不会因此 500）。
- 演示数据：`app/mock.py` 用 `ITEM_SOURCE` 把 id 补上，离线模式也能点。
- 前端：`packages/shared` 的 `Item.sourceId?` 可选；`lib/api.ts` 归一化 `source_id → sourceId`；详情页「来源」这一行在有 id 时渲染成 `/sources/{id}` 链接（绿色虚线下划线），没有就退回纯文本。
- 预览页没有来源映射，本轮不动（避免把「主办单位」当来源）。

自检：`python apps/api/tools/verify_sources.py`（64 项，含本节 9 项）。

## 32. 预览页办事指南按校区筛（第 30 步）

外部访客打开的静态预览里，指南区原来只有一个关键词框——「我在丁家桥，这事能不能就近办」没法回答。

- **校区 chip 按数据生成**：`renderGuideChips()` 从 `GUIDES` 现数每个校区的条数，只渲染真有指南的校区（演示数据是九龙湖 4 条、四牌楼 1 条），不会出现点了必然 0 条的「死 chip」。
- **筛选语义**：`matchCampus` 先比校区；`线上` 可办的指南**不受校区限制**（选了九龙湖也能看到「线上办理」的条目），反过来选「线上」时只看线上。
- 关键词与校区**叠加生效**（`九龙湖 + 补办` → 学生证补办），不是二选一。
- 底部一行随选择变化，说明当前口径，避免「为什么只剩 4 条」。
- 顺带修掉一处结构问题：`#guides` 之前嵌在 `#list` 的容器里、`#stats`/`#sources` 落在 `</main>` 之后——现在各 section 都在 `main` 内、各自带 `.container`。

自检：`python apps/api/tools/verify_guide.py`（69 项，含本节 7 项）；`check_preview_js.py` 的期望值新增 `guide-campus-row`/`matchCampus`。

## 33. 适配器扩到五个来源（第 31 步）

第 17 步只接了教务处与图书馆；这一轮把「学院官网」也纳入，验证同一套声明式解析器能不能吃下结构差异很大的页面。

| 来源 | 列表项 | 标题 | 日期 | 实测 |
|---|---|---|---|---|
| `seu_jwc` 教务处 | `li.msg-text-item` | `div.msg-text-title a[title]` | `span.msg-text-date` | 108 条 |
| `seu_lib` 图书馆 | `li.list-item` | `a.name` | `span.time`（`MM-DD`） | 16 条 |
| `seu_arch` 建筑学院 | `li.news` | `div.news_title` | `div.news_time`（`YYYY.MM.DD`） | 36 条 |
| `seu_radio` 信息学院 | `li.news1` | `div.news_title1 a[title]` | `div.news_time`（`MM-DD`） | 30 条 |
| `seu_civil` 土木学院 | `li.news` | `div.news_title a[title]` | `div.news_time`（`YYYY.MM.DD`） | 26 条 |

两条经验写进了解析器：

1. **标题取「更长的那一个」**。很多学院页面可见文本被截成「关于公示……的通知...」，而 `title` 属性是全文；反过来也有站点只有可见文本。规则是 `len(title 属性) >= len(可见文本)` 时用属性，否则用可见文本。
2. **公众号链接一律拦在 policy**。信息学院与土木学院的列表里都混着 `mp.weixin.qq.com`，适配器照常产出候选，由 `policy.check_url` 拒绝并记进 `rejected`——适配器不承担合规判断，避免以后改规则要动五个文件。

真实入库验证：`--source seu_radio --limit 2` 与 `--source seu_civil --limit 2` 各入库 2 条（均为 `research / notice`），来源健康度显示「正常2」。

注意：信息学院首页有一条标题没有 `title` 属性、可见文本本身就被站点截断成「…」，这不是解析缺陷，是源站如此；自检只断言「截断不超过 2 条」。

自检：`python apps/api/tools/verify_adapter.py`（62 项，新增两院 15 项）。

## 34. 零结果兜底（第 32 步）

搜索最差的结果不是「排得不好」，而是「一片空白让用户自己猜」。这一轮把零结果页从一句话改成三条可点的出路。

- **换个说法试试**：`packages/shared` 的 `HOT_SEARCHES`（讲座/奖学金/校车/选课/图书馆/宿舍报修/成绩单/志愿者），挑的是站内确有内容、平时真有人搜的词；当前查询词会被剔掉，避免点了原地不动。
- **也许你要办的是**：零结果时才多取 3 条办事指南（`getGuides({ pageSize: 3 })`）。放在 `result.items.length === 0` 分支里，正常搜索不会多一次请求——「补办学生证」这类意图本来就常常搜不到条目，但确实有办事指南。
- **或者按分类翻**：给出除当前分类外的 8 个分类入口，等于承认「关键词没匹配上，但内容还在」。
- 末尾保留「告诉我们你缺什么」，把缺口变成反馈而不是死路。

静态预览同步实现：`emptyState(q)` 输出同样三块，并**顺手补上 `escapeHtml`**——之前预览里 `renderGuideHints`/指南卡片调用了它但从没定义，浏览器里会抛 `ReferenceError` 导致指南区空白（`node --check` 只查语法，发现不了）。这是本轮最值钱的一处修复。

自检：`python apps/api/tools/verify_search.py`（126 项，新增 10 项）；`check_preview_js.py` 的内联脚本 34916 字符、`node --check` OK。

## 35. 来源页显示「最近一次采集」（第 33 步）

`/sources` 原来只有「最近成功：2026-12-04」——它由 `sources.last_ok_at` 推出来，回答不了「昨天到底跑没跑」。

这一轮把 `crawl_runs` 接进公开来源页：

- **一个相关子查询，三列**：`LAST_RUN_AT` / `LAST_RUN_STATUS` / `LAST_RUN_INSERTED` 都是
  `(SELECT ... FROM crawl_runs r WHERE r.source_id = s.id ORDER BY r.started_at DESC LIMIT 1)`。
  用相关子查询而不是 `LEFT JOIN LATERAL`，是因为同一句 SQL 要能在 sqlite（离线自检）和 PostgreSQL（生产）上原样跑。
- **转成一句人话**：`run_label()` 输出 `12-04 06:10 · 入库 3 条` / `12-04 06:10 · 无新条目` / `12-04 06:10 · 抓取失败`；没有记录返回空串，页面直接不渲染那一行——不写「从未采集」这种让人以为坏了的话。
- **公开页仍然不给错误原文**：只给状态词，`error` 列（可能含内部地址、堆栈）留在后台。
- 详情页同步显示：`最近成功：2026-12-04 ｜ 最近采集：12-04 06:10 · 入库 3 条`。

没有数据库时（演示模式）`last_run_label` 为空，页面退化成只有「最近成功：尚未」，不会出现假数据。

自检：`python apps/api/tools/verify_sources.py`（77 项，新增 13 项），其中包含一次真实的 sqlite 执行（建表 → 灌种子 → 插一条 `crawl_runs` → 跑 `PUBLIC_LIST_SQL` → 断言标签为「12-04 06:10 · 入库 3 条」）。

## 36. 演示模式也有「最近采集」（第 34 步）

第 33 步之后暴露了一个问题：没有数据库时 `/sources` 只有「最近成功：尚未」，因为种子里的 `last_ok_at` 全是 `None`。这不是 bug，是**不伪造状态**的代价——但演示页因此几乎没信息。

这一轮的做法是**补真实的演示运行记录**，而不是改 `last_ok_at`：

- `run_repo.latest_by_source()`：先 `seed_demo()` 播三条演示运行（教务处入库 3 条、图书馆无新条目、建筑学院抓取失败），再按 `started_at` 倒序给每个来源取第一条。
- `source_repo._seed_rows()` 延迟导入它，把 `last_run_at / status / inserted` 填进种子行；没有记录的来源仍是空串。
- 因此「最近采集」来自 `crawl_runs` 语义，`last_ok_at` 仍然是 `None`——两个字段各说各的，不会为了好看而谎称「最近成功过」。
- 建筑学院那条演示记录是失败，所以公开页显示「待首次抓取 + 最近采集：抓取失败」，逻辑自洽：试过但没成功。

静态预览同步：三条来源各加一句「最近采集：…」，建筑学院的状态从「正常更新」改成「待首次抓取」，与失败的采集记录对上。

自检：`python apps/api/tools/verify_sources.py`（82 项，新增 5 项：三条演示记录各自的状态词、未跑过的来源为空、演示记录不污染 `last_ok_at`）。

## 37. 办事材料清单可勾选（第 35 步）

指南详情页原来把「需要带什么」渲染成静态列表——用户去办事前得自己在脑子里对一遍。

改成可勾选清单：

- `apps/web/components/guide-checklist.tsx`（客户端组件）：每条材料一个 checkbox，顶部显示「已备 2 / 4」，全勾上时出现「都齐了，可以出发」。
- **只存本地**：`localStorage` 的 `nk:guide:{slug}`，不上传、不进账号体系。理由很实际——这是「我出门前的私人核对表」，同步反而要处理「谁能看到我在办什么」的隐私问题。
- 勾过的条目加绿底 + 删除线，视觉上区分「已备 / 待办」；`aria-label` 写成「已备：xxx」，读屏能直接播报状态。
- 存储被禁（隐私模式）时 try/catch 兜住，页面照常可用，只是记不住。

一个实现细节：`useEffect` 的依赖只写 `[slug]`，不写 `materials`——后者是每次渲染的新数组，进了依赖会让 effect 反复执行、`setDone` 反复触发。

自检：`python apps/api/tools/verify_guide.py`（77 项，新增 8 项：组件存在/客户端标记/只用 localStorage/无障碍标签/备齐提示/页面接入/旧列表已移除/样式存在）。

## 38. 预览页指南可展开、材料可勾选（第 36 步）

第 35 步的勾选清单只存在于 Next 应用里，而外部访客看的是静态预览——他们只能看到一行「学生证补办 · 3 个工作日」，看不到要带什么。

这一轮把预览页的指南卡片做成可展开：

- 卡片底部加「展开材料与步骤 ▾」，点开面板显示：办理部门 / 校区 / 地点、**材料清单（可勾选）**、办理步骤。
- 勾选状态与 Next 应用同一套键：`localStorage` 的 `nk:guide:{slug}`，数组形式存布尔值。这样以后两处切来切去，勾过的还是勾过的（同一浏览器下）。
- 顶部实时显示「已备 1 / 3」，全勾完出现「都齐了，可以出发」，与详情页文案一致。
- 同一时刻只展开一个面板，避免整页被撑长。
- 五条演示指南补齐了 `slug / materials / steps`；材料写的是真会用到的东西（学生证补办要照片和工本费、心理咨询只要校园卡）。

验证方式与其它预览功能一致，外加一次 **node 逻辑测试**：把 `GUIDES`、`escapeHtml`、`guideChecks`、`guideHtml`、`toggleMaterial` 抽到一个 IIFE 里跑，伪造 `localStorage` 与空 `document`，断言：

```
guides 5 · materials 3 · steps 4
checkbox count 3
初始 0/3 ✓ → 勾第 1 条变 1/3 ✓（存储为 [true]）→ 取消回 0/3 ✓
```

自检：`python apps/api/tools/verify_guide.py`（86 项，新增 9 项）；`check_preview_js.py` 的期望值加了 `toggleGuide/guideHtml/toggleMaterial/guide-card-more`。

## 39. 来源详情页的最近采集记录（第 37 步）

来源页原来只说「最近采集：12-04 06:10 · 入库 3 条」——一条记录。但「这个源稳定吗」要看**最近几次**：昨天成功、今天失败，说明站点改版了。

这一轮在 `/sources/{id}` 顶部加了一张「最近采集」表（最多 5 条）：

| 时间 | 结果 | 抓取 | 入库 | 重复 | 耗时 |
|---|---|---|---|---|---|
| 12-04 06:10 | 入库成功 | 12 | 3 | 8 | 6.4s |
| 12-04 02:10 | 无新条目 | 18 | 0 | 18 | 3.1s |
| 12-03 19:00 | 抓取失败 | 0 | 0 | 0 | 20.0s |

三个取舍：

- **公开页不显示 error 原文**。失败原因可能含内网地址或堆栈，只给「抓取失败」，具体原因留在后台。
- **没有记录就不渲染**整块，而不是显示空表——新接入的来源不该看起来像坏掉了。
- **接口没人看时也轻**：`GET /v1/sources/{id}/runs?limit=5`（1–20），三种情况都返回得出来：有库查库、没库用演示记录、表还没建好也不 500。

实现上沿用「同一句 SQL 跑两种库」的做法：`crawl_runs` 加 `WHERE source_id = :source_id ORDER BY started_at DESC, id DESC LIMIT :limit`，sqlite 与 PostgreSQL 语法一致；内存模式按 `started_at` 倒序过滤。

自检：`python tools/verify_sources.py` → 97 项（新增第 10 节 15 项，含真建表、真插三条记录、按来源过滤、倒序、limit、呈现不含 error、路由 404 文案）。

## 40. 搜索时间窗（近 7 天 / 近 30 天）（第 38 步）

首页「本周」条上写了「N 条新增」「M 场活动即将开始」，但数字点不动——用户看到 12 条新增，没法看是哪 12 条。这一轮把它们接上，并给搜索加了时间窗。

- 接口：`GET /v1/search?since_days=7`（1–90）。引擎在**候选集阶段**就按 `published_at`（缺则 `starts_at`）收紧，和来源筛选同一位置——不能等分页之后再筛，否则会出现「第 1 页 0 条、第 2 页 3 条」。
- 空关键词也生效：`browse(since_days=...)` 同样过滤，所以「近 7 天 + 某分类」这种浏览可用。
- 与排序的关系：`since_days` 只裁剪范围，不改变「最佳匹配/最新/即将开始」的排序逻辑，两者正交。
- 前端：搜索页「排序」后面加了「时间」两枚 chip（近 7 天 / 近 30 天），结果头显示「· 近 7 天」；首页「N 条新增」链到 `/search?since=7&sort=latest`，「M 场活动」链到 `/search?sort=upcoming`。
- 边界：`since_days=0`、`91` 都会被 FastAPI 挡成 422；时间基准是**条目自己的发布时间**，不是抓取时间——补录的旧通知不会因为「今天入库」而冒充新增。

自检：`verify_search.py` → 138 项（新增 8.10 节 12 项，含窗口内/外断言、窗口越窄结果越少、浏览分支同样过滤、路由/页面/首页接线）。

## 41. 预览页「本周」数字可点（第 39 步）

首页那条「本周 · 4 条新增 · 5 场活动即将开始」在 Next 里已经能点进筛选，但预览页还是两个死数字。这一轮补上。

- 两个数字变成 `<button class="week-fact">`，点一下把列表筛成「这一周新增的」或「还没开始的活动」，再点一下取消。
- 与 Next 用**同一套判定**：新增 = 发布时间落在 `[now-7d, now]`；即将开始 = `kind === "event"` 且开始时间 `>= now`。预览的演示时钟固定在 2026-12-04 09:00，所以数字稳定、可复现。
- 筛选发生在搜索/分类/日历筛选之后、排序之前——四个条件可以叠加：选「讲座」+「近 7 天」得到的是交集，符合直觉。
- 结果头会追加「· 近 7 天」或「· 即将开始」，让用户知道为什么只剩这么几条；不显示的话，容易被当成漏数据。
- 点完自动滚到列表，避免在长页面上还要自己找。

真数据验证（把 `ITEMS`、`itemMoment`、`applyWeek` 抽出来在 node 里跑）：

```
new count 4    12月1日/12月2日 发布的通知
upcoming count 5  还没开始的活动
```

与 `renderWeek()` 算出的数字一致——数字和列表不会对不上。

自检：`check_preview_js.py` 的 expect 增加 `week-fact`；`run_verifies.py` 19/19 套。

## 42. 采集退避（第 40 步）

连续失败 3 次的来源，每 6 小时还去撞一次，既没意义也容易被对面当成爬虫。这一轮给批量采集加了「退避」：

- `sources.consecutive_failures`（来源健康度那一步写入）达到 `--max-failures`（默认 3）的来源，本轮**直接跳过**，日志与 JSON 里单独列 `skipped`。
- 跳过不是永久放弃：人工看过 `last_error`、确认站点恢复后，`--force` 一次性重开。
- `--max-failures 0` 等于关闭退避（老行为），`--max-failures > N` 也可以把门槛调宽。
- 全部来源都在退避里时，退出码 1（定时任务能看出「这轮什么都没跑」），并打印「所有来源都在退避中，本轮不跑」。
- 退避只影响**开始与否**，不影响重试：跑起来的来源如果失败，仍然按 `--retries` 重试。

一个实现取舍：失败次数从 sqlite 直接读一条 `SELECT id, consecutive_failures FROM sources`，不引入 ORM/连接池——批量脚本可能在「表还没建」的首轮运行，读不到就当 0，不让采集因此挂掉。

自检：`verify_schedule.py` → 54 项（新增 12 项：阈值跳过、次数保留、阈值可调、0 关闭、--force 忽略、空库/坏路径不报错、全跳过退出码 1、CLI 参数与 JSON 字段）。

## 43. 办事指南的常见问题（第 41 步）

指南回答了「去哪办、带什么、几步」，但真正让人白跑一趟的往往是**细则**：学生证丢了要不要先挂失、英文成绩单是不是另一份文件、毕业前不还书会怎样。这一轮补了 FAQ：

- 数据：`guide_seed.py` 的 `FAQ_RAW`（按 slug 组织，每个问题一行「问题::回答」）—— 与指南正文分开维护，写的时候就不会把「问答」混进「步骤」。
- 存储：`guides.faq` 存换行分隔文本（与 materials/steps 一致，不依赖 JSON 列），迁移 `0010_guide_faq`。
- 解析：`services/guide.py` 的 `faq_of()` —— 没有 `::` 的行**直接跳过**，宁可少显示一条，也不把回答当问题抛出去。
- 页面：`<details>/<summary>` 折叠，不引 JS；同时输出 `FAQPage` 结构化数据（`<` 转义防 `</script>` 提前闭合）。
- 预览页：五条指南各配 2 条 FAQ，与 Next 应用共用同一份问答文案（`GUIDE_FAQ` + `faqBlock()`），全部过 `escapeHtml`。

写作标准只有一条：**能在两句话说清、且通知里查不到**的才写。写不出具体答案的（比如「多久能办完」要按窗口排队）就不写，避免变成正确的废话。

自检：`verify_guide.py` → 107 项（新增 21 项：解析容错、十条全覆盖、问号/长度、落库拼接、schema 列、路由填充、页面 FAQ 与结构化数据、预览转义）。

## 44. 分类页的「本周 +N」（第 42 步）

分类页原来只有「共 N 条」，看不出这个分类最近有没有人发东西。加了角标：

- 后端 `sql.category_counts(since)` 在同一个查询里多算一列 `SUM(CASE WHEN published_at >= :since THEN 1 ELSE 0)` —— 分两次查询既慢，又可能出现两个数字对不上（中间刚好有人入库）。
- 窗口 7 天，与首页「本周」条、`/v1/stats` 同一口径；无 `since` 时仍返回老结构（不带 `fresh` 列），调用方不必改。
- 前端 `getCategoryCards()` 走 `/v1/categories`，失败时按本地演示数据现算；分类页标题旁渲染 `<span class="cat-fresh">本周 +N</span>`，为 0 时不显示（不制造噪音）。
- 预览页的分类卡同样带 `本周 +N`，用的是演示时钟 `2026-12-04` 往前 7 天。

一个踩坑：`sqlite3.Row` 的 `in` 判断的是**值**而不是列名，`"fresh" in row` 恒为 False——判断列是否存在必须写 `"fresh" in row.keys()`。这一条写进了 `verify_db.py` 的断言里，免得下次又踩。

自检：`verify_db.py` → 34 项（新增 3 项：`fresh` 列存在、`fresh` 合计不超过 `total`、不传 `since` 时不算本周）。

## 45. 首页分类卡也显示本周数（第 43 步）

分类页有了角标之后，首页的分类网格还停在“N 条”，两处口径不一致。这一轮把首页也接上：

- `app/page.tsx` 从 `getCategoryCards()` 取 `{count, newThisWeek}`，替换原来只读本地 mock 的 `getCategoryCounts()`——之前首页的数字其实**从来没走过后端**，只是演示数据的计数，和分类页可能对不上。
- 卡片右下角渲染 `.cat-fresh`（比分类页标题旁的小一号），为 0 不显示。
- 预览页上一轮已经带了同样角标，所以这轮只动 Next 应用。

自检：`verify_stats.py` → 56 项（新增 4 项：首页走接口、角标存在、不再只用本地计数、紧凑样式）。

## 46. 搜索页的筛选摘要（第 44 步）

筛选项越多，越容易忘了自己勾了什么；切页回来看到的是“共 0 条”，却不知道该去掉哪一个。这一轮在结果上方加一条摘要：

- `activeFilters` 由当前 `category / campus / signup / since / sort / source` 现算，每项带自己的移除链接（`chipHref(sp, {...: undefined})`），点一下只去掉这一条。
- `清空筛选` 一次去掉全部，但**保留关键词**（`q` 不清），避免把用户正在搜的东西一起丢掉。
- 顺序固定为分类 → 校区 → 报名 → 时间 → 排序 → 来源，和下面 chips 的顺序一致，读完不会串。
- 排序也算“已筛选”：选了“最新发布”会显示 `排序：最新发布 ×`，因为不显示的话用户会以为结果顺序是随机的。

自检：`verify_search.py` → 144 项（新增 6 项：摘要存在、清空存在、逐项可移除、来源用中文名、两条样式）。

## 47. 首页的办事指南入口（第 45 步）

在此之前，办事指南只有顶部导航一个入口——“通知看完了，顺便看看怎么办事”这条路径并不存在。首页现在多一条「常用办事指南」：

- 四个指南卡（`getGuides({ pageSize: 4 })`），显示标题、归属部门、`时长 · 费用 ｜ 地点` 摘要，点进 `/guides/{slug}`。
- 版式用 `.guide-grid`（`auto-fit, minmax(240px, 1fr)`），宽屏两列、窄屏单列，不写死列数。
- 卡片复用了指南列表页的 `.guide-card`（金色左边框），视觉上“办事”这件事保持一致。

自检：`verify_stats.py` → 60 项（新增 4 项：指南条存在、取了指南数据、链接到详情、卡片样式）。

## 48. 指南列表按办理时长排序（第 46 步）

指南列表原来固定按更新时间倒序——想知道“哪个最快办完”只能一条条点开看。现在多一个排序切换：

| 排序 | 依据 |
|---|---|
| 最近更新（默认） | `ORDER BY updated_at DESC` |
| 最快办结 | 从 `duration` 文本里估出分钟数，升序；估不出的排最后 |

估时的三条规则（`duration_minutes()`）：

1. 「当场 / 即时 / 立即 / 随到随办」→ 1 分钟，排最前；
2. 认「数字 + 分钟/小时/工作日/天」，允许「3 个工作日」这种量词，工作日按 8 小时折算；
3. **同一句里出现多个时限取最短**——「一般 24 小时内上门，紧急 2 小时」按 2 小时算，因为用户关心的是最快那条；「借期 30 天，可续借 2 次」只认 30 天。

不追求精确：这是排序用的估计值，页面上仍显示原文，不让用户以为“保证 2 小时办完”。

自检：`verify_guide.py` → 119 项（新增 12 项：五条解析规则 + 三种排序行为 + 路由/页面接线）。

## 49. 条目详情页的「同校区还有什么」（第 47 步）

相关推荐按「同类目 → 标签 → 校区」打分，但不保证推的是同一校区——用户站在九龙湖看到牌区的活动，点进去发现过不去。这一轮补一个独立的区块：

- 新接口 `GET /v1/items/{item_id}/nearby?limit=3`，规则在 `services/related.nearby()`：**同校区 + 已发布 + 排除自己**，先给还没开始的活动（按开始时间升序），不够再用同校区通知补位，每条带 `同校区 · 即将开始 / 近期` 的理由。
- 与 `rank_items` 的关键区别：**不要求同类目**。「这附近还有什么」问的是距离，不是分类。
- 前端详情页在「相关办事指南」上方渲染「同校区还有什么」，右侧「九龙湖全部」链到 `/search?campus=...`；演示模式下前端按同一条规则在 mock 里筛，不会编造校区。

自检：`verify_related.py` → 64 项（新增 10 项：同校区过滤、排除自己/隐藏、未开始优先、通知补位、理由文案、无校区返空，以及仓库/路由/页面接线）。

## 50. 空查询时的搜索页（第 48 步）

不带关键词打开 `/search`，原来直接掉进“共 N 条”的列表——用户不知道从哪下手。现在顶部多一块导向面板，只在 `q` 为空时出现：

- **大家常搜**：`HOT_SEARCHES` 的八个词（与首页、零结果兜底共用一份）；
- **你最近搜过**：`RecentSearches` 客户端组件读 `nk:recent`（搜索框在提交时写入，最多 4 条，这里最多展示 6 条），没有历史就整块不渲染；
- **按分类翻**：12 个分类，链接带 `sort=latest`，点进去是“该分类最新发布”，而不是默认相关度（没有关键词时相关度没有意义）。

`RecentSearches` 必须在 `useEffect` 里读 localStorage：服务端没有这个值，直接读会导致 hydration 前后不一致；读失败（隐私模式、坏 JSON）就当没有历史，不报错。

自检：`verify_search.py` → 152 项（新增 8 项：面板只在空查询出现、常搜词、最近搜索、分类入口、样式、组件读同一个键、客户端读、类型过滤）。

## 51. 首页告诉用户数据有多新（第 49 步）

聚合站最怕“看起来在更新、其实上周就断了”。首页的「本周」条现在带一行小字：

```
数据更新：昨天更新（2026-12-04）
```

口径说明：取**已发布条目里最新的 `published_at`**，而不是 `crawl_runs` 的最后一次运行时间。

- 有意的取舍：演示模式没有运行记录，而条目时间一直存在；两个值只差“一次抓取 + 入库”的延迟，作为“数据更新于”足够；
- 没有条目时显示「还没有数据」，不显示日期，避免暴露一个空洞的时间；
- 天数差按 +08:00 算：今天 / 昨天 / N 天前。

自检：`verify_stats.py` → 64 项（新增 4 项：接口字段、按已发布算、首页渲染、样式）。

## 52. 同一部门的其他指南（第 50 步）

指南详情页底部现在会列 3 条「同一部门的其他指南」：同一个窗口、同一批人，用户往往一次要办好几件（补学生证顺带问校园卡）。

排序权重：

| 关系 | 加分 | 理由 |
|---|---|---|
| 同部门 | +6 | 同一批人在办，最可能是下一步 |
| 同类目 | +3 | 同类业务，材料常常互通 |
| 同校区 | +1 | 只做兜底，很多指南各校区都能办 |

- 跳过自己、跳过非 published（草稿不外链）；
- 分数相同按标题排，保证输出稳定；
- 理由随结果返回（`reason`），前端直接显示「同部门 · 15 个工作日」。

自检：`verify_guide.py` → 129 项（新增 10 项：排序、理由、上限、草稿排除、空池、路由/前端/页面/样式接线）。

## 53. 预览页也能看「同一部门」（第 51 步）

静态预览的指南详情展开里，步骤下方多了一块「同一部门的其他指南」，规则与 Next 应用一致（同部门 +6 / 同类目 +3 / 同校区 +1）。

- 点其中一条会**直接切换**到那条指南的展开面板（`toggleGuide(slug)`），不用回到列表再点；
- 理由是给用户看的（「同部门」「同类目」），不是内部字段；
- 与第 50 步共用同一套权重，所以两边推荐顺序一致，不会出现「网页里推 A、预览里推 B」。

自检：`verify_guide.py` → 132 项；`check_preview_js.py` 的 expect 加了 `siblingGuides`/`guide-siblings`。

## 54. 适配器扩到计算机学院（第 52 步）

`seu_cs`（https://cs.seu.edu.cn/）是本轮新增的第六个来源。它的首页比前几个更「野」：

| 区域 | 结构 | 处理 |
|---|---|---|
| 首屏轮播 | `li.news > a[title] > div.news_meta > div.news_year(27) + div.news_days(2026-11)` | 日期被拆成两半且只有「日」，直接丢弃 |
| 新闻列表 | `li.news > a > div.news_title + div.news_meta(10-14)` | 采用 |

两条由此产生的通用改进：

1. **孤立数字不算日期**：抓到 `27` 这种纯数字直接跳过——它是卡片装饰，不是日期。之前会把这种条目当成「无日期」放进来。
2. **详情页标题补全**：列表页把长标题截成「……工作的...」，而详情页 `<h1>` 是全文。规则是「列表标题以省略号结尾时，用详情标题覆盖」，即便详情标题字符数更少（省略号 3 个字符换 2 个汉字）。

真实入库（`--source seu_cs --limit 2`）得到 2 条 `services/departments` 通知，来源健康度显示「正常 1」。

自检：`verify_adapter.py` → 69 项（新增 6 项：条数、日期、去重、首条日期、主机白名单、截断识别 + 详情补全规则）。

## 56. 办事指南按部门筛选（第 54 步）

指南列表多了「部门」一行 chip，只显示**至少有 2 条指南**的部门，点击后在当前条件上叠加（关键词、分类、校区都保留）。

- 部门列表来自 `GET /v1/guides/depts`（`SELECT dept, COUNT(*) ... GROUP BY dept`），不是前端写死的白名单——指南增删后 chip 跟着变；
- 路由顺序有坑：`/depts` 必须注册在 `/{slug}` **之前**，否则 `depts` 会被当成某条指南的 slug 而 404；
- 演示模式从本地种子现数，没有后端也能点。

自检：`verify_guide.py` → 141 项（新增 9 项：分布数量/倒序/合计、路由参数、路由顺序、SQL 条件、页面、前端方法、样式）。

## 57. 来源页按等级折叠（第 55 步）

来源列表从「三块一直铺开」改成可折叠分组：

- 每个等级（A 级 3 天窗口 / B 级 7 天 / C 级 14 天）是一个 `<details>`，标题行右侧显示「N 个来源 · M 个正常更新」；
- **默认只展开 A 级**；任何等级里只要有「非正常」（stale/failing/unknown/paused）的来源，该组默认展开——折叠是为了省地方，不是为了把问题藏起来；
- 用原生 `<details>/<summary>`，不写 JS：键盘可操作、打印时也完整、无 hydration 风险；
- `＋/－` 用 CSS `::after` 按 `[open]` 切换，`::-webkit-details-marker` 去掉三角。

自检：`verify_sources.py` → 102 项（新增 5 项：details 分组、默认展开规则、计数文案、闭合标签、折叠样式）。

## 58. 预览页按校区浏览（第 56 步）

外部访客打开的静态预览里补了「按校区」区块：

- 7 个校区卡片，每张显示「N 条安排」，数字从当前演示数据现算，不写死；
- 点一张卡片：列表即时只留该校区，再点一次取消；选中态是金色描边 + `aria-pressed`；
- 校区筛选与关键词、分类、日历日期、本周条**叠加**生效（过滤链在 `applyWeek` 之后、`applySort` 之前）；
- 底部说明保留「线上活动不占校区」，避免把线上讲座误当成某校区专属。

自检：`verify_stats.py` → 75 项（新增 5 项：校区区块、campusFilter、过滤接入搜索链、导航入口、样式）。

## 59. 搜索页来源筛选（第 57 步）

搜索页多了「来源」一行 chip：

```
来源  全部  [教务处 8] [图书馆 5] [建筑学院 3] [信息学院 2] [土木 2] [计算机 2]
```

- 来源清单与计数来自 `GET /v1/sources`，只列 `item_count > 0` 的源——刚接入还没入库的源不占位；
- 点一个 chip 叠加 `source=` 参数，与关键词、分类、校区、时间、排序同时生效；「已筛选」摘要里也有一项「来源：教务处」可单独移除；
- 没有后端时退回到 `SOURCE_NAME` 里的三个已知来源名、**不显示计数**（宁可少一个数字，不编一个数字）。

自检：`verify_search.py` → 157 项（新增 5 项：引入 getSources、chip 行、source 参数、回落来源名、计数只在有值时显示）。

## 60. 已结束标记（第 58 步）

活动结束后不该还以「即将开始」的样子出现在列表里。这一轮补的是**标记**，不是删除：

- `isPast(startsAt, now)` 在 shared 里，卡片、详情页、预览页共用同一套判定；
- 只有带 `startsAt` 的**活动**才可能被判为结束；通知类没有开始时间，永远不算「已结束」（否则「长期有效」的通知会被误伤）；
- 无时区的 ISO 串按 `+08:00` 解释，与全站时间口径一致；
- 卡片与详情页显示灰底「已结束」角标；预览页用演示时钟（2026-12-04 09:00）判定，所以 12 月 1–3 日的活动会带角标；
- **不做过滤**：搜索结果仍可返回已结束活动（用户可能就是来找回放/材料），只是不再让人误以为它还没开始。要只看未开始的，用排序「即将开始」。

自检：`verify_search.py` → 163 项（新增 6 项：isPast 存在、无 startsAt 不判过期、卡片角标、详情页角标、预览判定、样式）。

## 61. 搜索词记录与零结果运营（第 59 步）

搜索每次被使用都会留一条记录，目的是回答「**没人搜到什么**」——内容缺口只能从零结果里看出来。

- 表 `search_logs`（`id / q / hits / zero / origin / created_at`），迁移 `0011_search_logs`；
- **不记身份**：没有 IP、没有客户端 id，只有关键词、命中数、是否零结果、时间。够做内容运营，不足以还原「谁在搜什么」；
- 归一化后再聚合：「 讲座 」与「讲座」算一条（全角转半角、压空格、小写、截断 40 字）；空词与 `/` 开头的路径不记；
- 写日志是**旁路**：任何异常都被吞掉，搜索接口不会因为日志失败而失败；没有数据库时进内存（演示模式也能看到样例）；
- 后台 `GET /v1/admin/searches?days=7` 返回总数、零结果数、零结果率、去重词数与 Top 词（按次数倒序，带零结果次数）；
- 后台页面「搜索词」区块直接展示，零结果次数用红色标记——运营每周看一次就够。

自检：`verify_admin.py` → 66 项（新增 9 项：聚合同词、计数、零结果数、零结果率、倒序、后台路由、搜索接口接线、页面渲染、迁移文件）。

## 62. 指南按部门分组（第 60 步）

指南列表在没有关键词、没指定部门、且在第一页时，按**部门**分区显示：

```
学工部学生事务中心   2 条
  [学生证补办] [校园卡挂失与补办]
教务处              2 条
  [成绩单与在读证明打印] [教室与场地借用]
```

- 服务大厅是按窗口办事的，用户找的是「学工部管什么」，而不是第 3 条指南是谁发的；
- 分组按条数倒序、同条数按部门名排序，避免每次刷新顺序乱跳；
- 一旦有搜索词或指定了部门，就退回平铺列表——此时用户已经在找具体那一条，分组反而挡路；
- 只对第一页分组：分页之后每组条数会失真。

自检：`verify_guide.py` → 146 项（新增 5 项：分组构造、触发条件、排序、标题条数、样式）。

## 63. 首页「最近更新」（第 61 步）

首页原来只按「近期活动 / 最新通知」各切一刀，看不出**哪条是刚发的**。新增一条时间线：按 `published_at` 倒序取 5 条，左侧分类色点、右侧相对时间。

- 相对时间由 `packages/shared` 的 `relativeTime()` 提供：刚刚 / N 分钟前 / N 小时前 / N 天前，超过 14 天退回日期；无时区的时间按 `+08:00` 解释；
- 排序用 `localeCompare` 而不是 `new Date()` 相减：时间统一是 ISO 字符串，字典序即时间序，脏值也不会让整列乱掉；
- 「按时间看全部」直接链到 `/search?sort=latest`，复用第 15 步的排序，不新开页面。

自检：`verify_stats.py` → 80 项（新增 5 项：区块存在、排序方式、相对时间、shared 导出、样式）。

## 64. 零结果词转内容待办（第 62 步）

第 59 步能看见「哪些词搜了没结果」，但看见不等于处理。这步把它变成一条可跟进的事项。

- 表 `content_todos`（第 16 张）：`term / kind(missing|thin) / note / status(open|done|ignored) / hits / created_at / resolved_at`；
- `POST /v1/admin/todos` 从零结果词一键建单；**同词已有 open 记录就直接复用**（`is_duplicate`），不会因为狂点出现十几条一样的；
- `POST /v1/admin/todos/{id}/resolve` 只能 `open → done|ignored`，`UPDATE ... WHERE status = 'open'` 保证并发下只有一次生效；
- 后台「搜索词」表每行零结果词右侧多一个「记为待补」，下方「内容待办」表可标「已补齐 / 不做」，也可以自己手动加一条；
- 演示模式在 `seed_demo()` 里放了一条「雅思」的样例，说明为什么有些词是**故意不做**的。

自检：`verify_admin.py` → 75 项（新增 9 项：服务/schema/迁移/路由/前端/按钮/区块）。

## 65. 多词查询：先全中、再沾一个（第 63 步）

原来多词搜索是「或」：搜「讲座 九龙湖」会把全校讲座都捞出来，用户还得自己一条条看校区。

- 先算每条内容**命中几个查询词**（`_coverage()`：标题/摘要/标签/地点/主办/分类/来源）；
- 如果存在「全中」的条目，就只返回全中的；一条都不全中才退回「沾一个」（宁可给宽的，也不给空页）；
- 全中的候选之间再按命中数微调相关度（`rel + 0.04 × 命中数`，封顶 1.0）；
- 「报名」这类词只当软条件：查询里还有别的实词时，硬过滤把结果打空就先松掉报名条件再试（单查「报名」仍是硬过滤）；
- 预览页同规则：`terms.every(...)` 先全中、`terms.some(...)` 兜底。

自检：`verify_search.py` → 166 项（多词全中/词序无关/报名不误杀/硬条件不硬凑/覆盖度/预览同规则）。

## 66. 「我是这样理解的」（第 64 步）

搜「九龙湖讲座」时，服务端会自动把「讲座」认成分类、「九龙湖」认成校区。猜对了很省事，**猜错了却不说**——用户只会觉得“这搜索有问题”。所以把猜的结果显式讲出来。

- `SearchResult` 新增 `intent: {category, category_name, campus, campus_name, need_signup}`；
- `_intent_payload()` 只回报“服务端自己猜的”部分：用户手动点的筛选项不算（那是用户的选择，页面底部已有筛选摘要）；
- 直接搜分类词（“讲座”）不提示，否则就变成“已按讲座理解讲座”的废话；
- 结果区顶部一行：「已按 讲座论坛 · 九龙湖 理解 —— 猜错了就改下面筛选，或换个说法」；
- 预览页同样有 `paintIntent()`，按查询里的校区词/分类名算一遍。

自检：`verify_search.py` → 171 项（新增 5 项：字段/不提示/会说/页面/预览）。

## 67. 搜索结果的两种看法：列表 / 按分类分组（第 65 步）

搜「奖学金」这类词，结果会横跨多个分类；一条条平铺下来，看不出“哪类多、哪类少”。

- 结果区顶部加「视图」切换：**列表**（默认，按相关度）/ **按分类分组**（同类归拢、组内保持相关度序、组按条数倒序）；
- 状态放在 URL（`group=1`），可分享、可后退；切换视图不清空关键词与筛选；
- 分组无额外请求——后端一次返回的结果在前端归拢，避免“分组视图要重新查一遍”的双请求；
- 分组标题带条数，左侧金色竖线，和分类页视觉一致。

自检：`verify_search.py` → 175 项（新增 4 项：参数、分组渲染、切换 chip、样式）。

## 68. 「最近更新」页（第 66 步）

首页只给 5 条，想看更多原来的唯一办法是去搜索页按时间排序——但那要先知道“搜索页能排序”。

- 新页 `/updates`：按 `published_at` 倒序、20 条一页，**按天分组**（今天 / 昨天 / N 天前 / 日期），每组带条数；
- 分类 chip 直接链到 `?category=`，翻页保留分类；状态全在 URL，可分享；
- 顶部一句“想看更细的筛选，去搜索”，把两个入口的关系说清楚，而不是让用户猜；
- 导航加「更新」；`activeKeyOf` 同步，否则点进去首页还亮着。

自检：`verify_search.py` → 179 项（新增 4 项：页面存在、时间排序、按天分组、导航入口）。

## 69. 适配器扩到物理学院（第 67 步）

再补一个结构不同的院系：物理学院 `physics.seu.edu.cn`。

- 列表项 `li.news.n1.clearfix`，标题在 `span.news_title > a[title]`，日期在 `span.news_meta`（右侧、`YYYY-MM-DD`）；
- 首页是「多栏目并排」：8 个 `news n1..n8` 栏目各 6 条，同一套 Spec 一次全抓，解析 **43 条、全部带日期、URL 无重复**；
- 标题有 5 条被源站截断成「…」，交给 `collect()` 的详情页补全（与计算机学院同一套机制）。

实测：`--source seu_physics --limit 2` → 入库 2 条（`research/notice`）；`verify_adapter` 76 项、`verify_db` 34 项、`verify_sources` 102 项；全量 19/19。

化学（`chem.seu.edu.cn` 只回 2725 字节跳转壳）、交通（`transport.seu.edu.cn` DNS 失败）暂时接不了，已在来源页「还没接的来源」里注明。

## 70. 移动端导航折叠（第 68 步）

导航到第 66 步已经有 11 个入口（首页/活动/通知/更新/校区/日历/指南/来源/看板/我的/关于），手机上横排只会挤成一排小字。

- 760px 以下：导航收进抽屉，右侧出现 ☰ 按钮；展开时按钮变 ✕，`<nav>` 由 `display:none` 切到 `flex`（纵向）；
- 用 `data-open` 挂在 `<header>` 上而不是把导航复制两份——同一份 DOM，桌面/移动只差一条媒体查询；
- **换页自动收起**（`useEffect` 依赖 `pathname`），否则点了链接，菜单还摊在那儿盖住新页面；
- 按钮带 `aria-expanded` / `aria-controls` / 动态 `aria-label`，不是纯图标。

自检：`verify_vi.py` → 38 项（新增 4 项：折叠按钮、aria-expanded、随路径收起、媒体查询样式）。

## 71. 预览页移动端菜单 + 首页「全部更新」（第 69 步）

公开演示页（GitHub Pages 那个单文件）之前也没有移动端菜单，手机上 9 个区块链接照样挤成一行。

- 预览页加 ☰ 按钮（`toggleNav()` 切 `data-open`、同步 `aria-expanded`/`aria-label`、图标在 ☰/✕ 之间换）；
- 点任意导航链接自动收起——预览页是锚点跳转，不收起会盖住刚跳到的区块；
- 样式复用 `globals.css` 里第 68 步写的那套 `.nav-toggle` / `.site-header[data-open="true"] .main-nav`，单文件版构建时一并内联。

顺手把首页「最近更新」右上角从 `/search?sort=latest` 改成 `/updates`——第 66 步已经有专门的时间线页，链到搜索结果页是绕远路。

自检：`check_preview_js.py` 的 `expect` 加 `nav-toggle`/`toggleNav`；`verify_search` 179 项、全量 19/19。

## 72. 报名状态双向筛选（第 70 步）

之前只有一个「仅需报名」的单向过滤，等于假设大家都想报名。实际上校园里很大一类需求是「不用报名、直接去」（展览、露天演出、开放日）。

接口 `GET /v1/search?signup=yes|no`：

| 取值 | 语义 | 实现 |
| --- | --- | --- |
| `yes` | 需要报名 | `item.need_signup` 为真 |
| `no` | 免报名、直接能去 | **有开始时间**且 `need_signup` 为假 —— 通知本来就没有“报名”这回事，不该混进「能去」 |
| 不传 | 不限制 | 原行为 |

- 过滤发生在**候选集阶段**（与 `source`、`since_days` 同位置），避免“先分页再过滤”出现空页；退化浏览池同样过滤。
- 旧参数 `need_signup=true` 仍可用，`signup` 优先。
- 前端把原来的单枚 chip 换成「需报名 / 免报名」两枚，同 URL 互斥；「已筛选」摘要按取值显示对应文案。

自检：`verify_search` 新增 8.16 节 12 项（引擎助手、免报名含开始时间、路由取值、前端参数、两枚 chip、摘要文案、双向结果性质、互不重叠）→ 191 项；全量 19/19。

## 73. 预览页补报名筛选（第 71 步）

线上演示页之前只有分类/校区/时间，没有报名这一维，和第 70 步的接口能力对不上。

- 结果区加一行 `报名 [需报名] [免报名]`，两枚互斥、再点一次取消；
- `signupOk(item)` 与后端同规则：`no` 要求 `kind === "event"` 且有可解析的开始时间，通知不算“能去”；
- 过滤接在分类/校区/周筛选之后、排序之前，计数与列表同源，不会出现「共 3 条」但只显示 1 条。

自检：`check_preview_js.py` 的 expect 加 `signup-row`/`setSignup`/`signupOk`；`verify_search` 193 项；全量 19/19。

## 74. 来源页「只看异常」（第 72 步）

来源页本来按 A/B/C 折叠，异常来源会自动展开——但来源一多，想回答「现在到底哪几个断了」仍要翻三组。

- `/sources` 顶部加切换：`全部 N` / `只看异常 M`（M = `attention + pending`，即需要关注的加从未抓到的）；
- 过滤只作用于展示，统计卡仍是全站口径——不然「只看异常」时统计也跟着变，就失去参照；
- 异常全清时给空态：「现在没有需要关注的来源」，而不是一片空白让人怀疑页面坏了。

自检：`verify_sources` 新增 4 项（参数、按状态过滤、切换链接、空态文案）→ 106 项；全量 19/19。

## 75. 指南详情「办不成怎么办」（第 73 步）

办事指南最容易失效的环节不是“流程写错”，而是「你按流程去了，结果没办成」——材料差一样、窗口临时没人、系统在升级。原来页面末尾只有一句「以官方公告为准」，等于把问题丢回给用户。

新增区块（金色左边框，视觉上从“流程”切到“兜底”）：

1. **先打电话确认**：`tel:` 链接直接可拨，附部门名；没电话的指南改成“到官网确认窗口时间”，不假装有联系方式。
2. **把情况告诉我们**：`/report?guide={slug}` 带上下文，反馈能定位到具体指南。
3. **同部门其他指南**：只在真有同部门指南时出现——有些材料办另一项时能一起开，少跑一趟。

自检：`verify_guide` 新增 4 项（区块、tel 链接、反馈入口、样式）→ 150 项；全量 19/19。

## 76. 预览页指南按办理时长排序（第 74 步）

Next 应用第 46 步已经支持「办得最快」，预览页还没有。这轮补齐，两处规则一致。

- `guideMinutes(text)` 与后端 `services/guide.duration_minutes` 同规则：先认「当场/即时/立即/随到随办」为 1 分钟，再用 `/(\d+)\s*个?\s*(分钟|小时|工作日|天)/g` 找所有时长取**最小值**；
- 「紧急情况 2 小时，一般 3 个工作日」这类写法，取最短的那个才符合“多久能办完”的直觉；
- 解析不出来的排最后，不排在前面冒充最快；
- 排序只影响渲染顺序，不改筛选结果，切换时保留当前关键词与校区条件。

自检：`check_preview_js.py` expect 加 `guide-sort-row`/`setGuideSort`/`guideMinutes`；`verify_guide` 155 项；全量 19/19。

## 77. 指南列表显示办理时长徽标（第 75 步）

列表层原来只有摘要里那句「3 个工作日 · 工本费 10 元 ｜ 地点」，想比较“哪个快”得逐条读。现在每个指南卡片前面有个绿色小徽标：

```
学生证补办   [生活]   [3 个工作日] 3 个工作日 · 工本费 10 元 ｜ 大学生活动中心…
宿舍报修     [生活]   [2 小时]     …
```

- `duration_minutes` 由后端 `svc.duration_minutes(duration)` 算好下发（与第 46 步排序同源），前端不重复解析；
- 徽标显示原文时长（「当场」「2 小时」「3 个工作日」），`title` 提示里给规范化后的说法（约 3 个工作日）；
- 没有时长的不渲染徽标，不留空壳。

自检：`verify_guide` 新增 4 项（模型字段、接口填充、前端渲染、样式）→ 159 项；全量 19/19。

## 78. 条目详情显示「还有多久开始」（第 76 步）

详情页原来只有一个绝对时间「2026-12-09 19:00」，读者还要自己减一遍。现在时间后面跟一句相对时间：

```
2026-12-09 19:00 · 3 天后
```

- `distanceToStart` 放在 shared：`N 天后` / `N 小时后` / `马上开始`；
- **已结束返回空串**——已有「已结束」徽标，再来一句“还有 -2 天”是噪音；
- 无时区按 `+08:00` 解析，日期脏值返回空串，不显示“NaN 天后”。

自检：`verify_search` 新增 8.17 四项 → 197 项；全量 19/19。

## 79. 卡片上的「一周内」提示（第 77 步）

详情页有“3 天后”，但列表层看不到——用户要先点进去才知道哪个快开始了。这轮把提醒下沉到卡片徽标。

- `daysUntil(value)` 放 shared；今天开始返回 `0`，已结束/无时间返回 `null`；
- **只在一周内显示**：23 天后的讲座给“23 天后”没有行动价值，反而稀释“快开始了”这个信号；
- 已结束的卡片不显示（已有「已结束」徽标，两者同时出现会自相矛盾）；
- 今天开始的写「就在今天」，比“0 天后”自然。

自检：`verify_search` 新增 6 项 → 203 项；全量 19/19。

## 80. 搜索统计文案说人话（第 78 步）

结果头原来是 `共 12 条 · 12 ms`——一个没有单位的数字紧跟在“条”后面，读者第一眼以为是“12 条 · 12 条”。

- 真实接口：`共 12 条 · 用时 12 ms`；
- 演示模式（无后端、`tookMs = 0`）：`共 12 条 · 演示数据`，不假装有性能数字；
- `tookMs > 0` 才显示耗时——mock 与“极快但没测到”都不该显示 0 ms。

自检：`verify_search` 新增 2 项 → 205 项；全量 19/19。

## 81. 日历支持月份切换（第 79 步）

原来的日历把月份写死在 `YEAR=2026 / MONTH=11`，而且**按“日”分组、不判月份**——1 月的活动会掉到 12 月的 1 号格子里。

- `?m=YYYY-MM` 决定显示哪个月，非法或缺失回落「本月」（按东八区算，不用服务器时区）；
- 每天格子按 `partsOf(startsAt)` 的年月日过滤后再归组，跨月活动不再串格；
- 顶部「上个月 / 本月 / 下个月」三个 chip，链接可分享；
- 活动条数文案改成当月的合计数，不再是全部活动数。

自检：`verify_search` 新增 5 项（读参数、校验格式、按年月过滤、上下月、样式）→ 210 项；全量 19/19。

## 82. 预览页日历也能切月（第 80 步）

线上 demo 的日历之前也钉死在 2026 年 12 月：`const year = 2026, month = 12;`，而且键写死成 `year + "-12-" + day`——换月就全错。

- 新增 `calMonth = { y, m }` 与 `shiftCal(delta)`（-1 / 0 / +1，0 回本月），标题 `#cal-title` 同步；
- 计数与格子键都用 `calMonth`，并先判 `getFullYear/getMonth` 是否属于当月，跨月活动不再串格；
- 切月时清掉 `dayFilter`，避免“上次选中的那天”在新月份里显示成高亮但内容对不上。

自检：`check_preview_js.py` 的 expect 增加 `shiftCal`/`cal-title`；`verify_search` 加 3 项 → 213 项；全量 19/19；standalone 124943 字节，Pages 已更新。

## 83. 首页「近期活动」只放还没开始的（第 81 步）

原来首页取活动只做 `filter(kind === "event").slice(0, 4)`——取的是接口返回顺序（发布时间倒序），于是：

- 刚发的**已经办完**的活动会排在「近期活动」第一位；
- 下周才开始的反而被挤掉。

改法：

1. 先只要 `startsAt >= now` 的，按开始时间**正序**（最近要发生的在最前）；
2. 全站活动都结束了才回退到「最近几场」，避免首页出现一整块空白；
3. 时间脏值（`NaN`）直接跳过——`new Date(...).getTime()` 为 `NaN` 时比较永远 false，正好当过滤掉。

自检：`verify_stats` 加 3 项 → 83 项；全量 19/19。

## 84. 预览页补「最近更新」时间线（第 82 步）

线上 demo 一直看不到「按天分组的时间线」——预览数据里根本没有发布时间，只有 `12月5日 19:00` 这种活动日期。

- 加 `PUB_TIMES`（14 条 id → 发布日期），仅演示用，注释写明真实站点来自 `published_at`；
- `renderUpdates()`：按发布时间倒序、`updateDayLabel()` 分「今天 / 昨天 / N 天前 / MM/DD」；
- 每行带分类色点、标题、分类名、日期；点标题会展开该条详情（复用 `toggleDetail`）；
- 导航加「更新」锚点，滚动观察者同步（否则点了不亮）。

自检：`check_preview_js` expect 加 `renderUpdates`/`update-list`；`verify_search` 加 3 项 → 216 项；全量 19/19；standalone 127.7KB。

## 85. 后台搜索词导出 CSV（第 83 步）

后台能看到「哪些词没人搜到」，但运营要拿去开会/发群里，只能截图。

- 新增 `GET /v1/admin/searches.csv?days=&limit=`，`Content-Disposition: attachment`；
- 组装放在服务层 `searchlog.csv_text(terms, *, bom=True)`——**纯函数、可离线断言**：BOM、表头、零结果率、逗号/引号转义、CRLF 都在自检里真跑；
- 默认加 BOM，Excel 双击打开中文不乱码；`Cache-Control: no-store`，避免代理缓存后台数据；
- 后台「搜索词」标题右侧一个「导出 CSV」按钮，前端用 `Blob` + `URL.createObjectURL` 触发下载，口令仍走 `X-Admin-Token`（不拼进 URL，避免进访问日志）。

自检：`verify_admin` 加 14 项 → 89 项；全量 19/19。

## 86. 更新页支持时间范围（第 84 步）

`/updates` 之前只能翻页——想知道「这周发了什么」得自己数日期。

- `?since=7|30` 两个范围 chip（全部 / 近 7 天 / 近 30 天），与分类 chip 叠加；
- 只保留一个 `since` 值，非法值当作「全部」，不报错；
- 点「全部」时只摘掉 `since`，**保留分类与分页前期状态**——`href({ since: null })` 里区分了「显式清空」和「未指定」，否则点一下会把分类也清掉；
- 副标题会写明「只看近 N 天」，避免误以为没数据。

自检：`verify_search` 加 4 项 → 220 项；全量 19/19。

## 87. 指南详情页「同校区还能办」（第 85 步）

跨校区跑一趟成本很高（九龙湖 ↔ 四牌楼单程一小时），但用户看一条指南时不知道同一栋楼里还能办什么。

- 详情页并行取 `getGuides({ campus: guide.campus, pageSize: 6 })`，排除自己后取前 3；
- 区块放在「办不成怎么办」之前——先给“顺路能办的事”，再讲失败兜底；
- 每条显示部门与办理时长，末尾「看全部」链到 `/guides?campus=xxx`；
- 没有同校区其它指南时整块不渲染，不出现空标题。

自检：`verify_guide` 加 5 项 → 164 项；全量 19/19。

## 88. 后台待办批量处理（第 86 步）

零结果词能一键变待办，但攒到二三十条时逐条点「不做」太费手。

- `POST /v1/admin/todos/bulk`：`{ids: [...], status: "done"|"ignored"}`，一次最多 50 条；空选、超限都返回 422 中文提示；
- SQL 用 `WHERE status = 'open' AND id IN (...)`——**只动还在待办的**，返回 `rowcount` 即实际改动数；重复点不会把「已补齐」改写；
- 前端表格加了勾选列（已处理的不可选），标题行右侧两个批量按钮，处理后自动刷新并提示「已忽略 N 条」；无库时走内存实现，演示模式也能用。

自检：`verify_admin` 加 12 项（真跑 sqlite：批量 2 条、重复 0、未选仍待办、状态落库、空列表、内存模式）→ 101 项；全量 19/19。

## 89. 日历页按当前月份导出 .ics（第 87 步）

日历能翻月了，但「导出」按钮仍导全部活动——看 11 月却导出一整年的日历，导进手机后要自己删。

- `FeedButtons` 接收可选 `start/end/label`：有范围时按钮文案变「导出本月（12 月）活动（.ics）」，链接带 `?start=&end=`；
- 日历页传入当月首日与 `daysInMonth` 末日，翻到哪个月就导哪个月；
- 没传范围时保持原行为（订阅全部活动），其他调用点无需改动。

自检：`verify_search` 加 4 项 → 224 项；全量 19/19。

## 90. 品牌化 404 与错误页（第 88 步）

默认的 Next 404 是一行白底黑字，和站点气质不符；页面抛错时更是把堆栈丢给用户。

- `apps/web/app/not-found.tsx`：404 编号、「这一页不在校园里」、回首页/直接搜/看最近更新三个出口、8 个分类 chip；文案里点明「撤下的内容 48 小时内移除」，让用户知道不是被针对；
- `apps/web/app/error.tsx`：`"use client"` 边界，`reset()` 重试 + 首页/搜索出口，显示 `error.digest` 便于对日志；说明「连兜底都失败」这种真实情况；
- `globals.css` 补 `.notfound*`（金色 404、绿色标题、chip 行）。

自检：`verify_vi` 加 7 项 → 45 项；全量 19/19。

## 91. 加载骨架屏（第 89 步）

页面是服务端渲染、API 还有 1.2s 超时兜底，网络慢时用户会先看到一片白——比慢更糟的是「不知道在不在加载」。

- `apps/web/app/loading.tsx`：标题/摘要/筛选 chip 的骨架 + 6 张卡片占位 + 「正在取最近的校园信息…」；
- `globals.css`：`.skeleton` 用渐变背景 + `skeleton-shimmer` 动画；`@media (prefers-reduced-motion: reduce)` 下关掉动画（前庭敏感用户不该被闪）；
- 无障碍：`aria-busy="true"` + `aria-live="polite"`，读屏会念「正在取…」而不是一堆空块。

自检：`verify_vi` 加 5 项 → 50 项；全量 19/19。

## 92. 移动端筛选行横向滚动（第 90 步）

搜索页有四行筛选（分类/校区/来源/排序），760px 以下每行都折成两三行，一屏几乎被筛选吃掉。

- `@media (max-width:760px)` 下 `.filters` / `.active-filters` 改 `flex-wrap: nowrap` + `overflow-x: auto`，隐藏滚动条（`scrollbar-width: none` + `::-webkit-scrollbar`），配 `scroll-snap-type: x proximity`；
- 行首的「分类」「校区」标签 `position: sticky; left: 0`，横向滑到中段也知道这行是什么；
- 顺手给四行筛选加了 `role="group"` + `aria-label`（按分类筛选/按校区筛选/按来源筛选/排序方式）——读屏用户听到的是分组名而不是一串孤立链接。

自检：`verify_search` 加 4 项 → 228 项；全量 19/19。

## 93. 指南详情页内导航（第 91 步）

一条办事指南详情有：办理信息、需要带什么、怎么办、常见问题、同部门、同校区、办不成怎么办、提醒、相关通知——手机上要滑很久，想直接看「带什么」得一路找。

- 在办理信息下方加吸顶导航：`带什么` / `怎么办` / `常见问题` / `办不成`，点击跳到对应小节（`#materials` `#steps` `#faq` `#fallback`）；
- **锚点按内容有无渲染**：没有材料就不出现「带什么」，没有 FAQ 就不出现「常见问题」——不做点了没反应的死链；
- `position: sticky; top: 66px`（移动端 58px，对应折叠后的页头高度），横向可滑、隐藏滚动条，`focus-visible` 用金色描边。

自检：`verify_guide` 加 5 项 → 169 项；全量 19/19。

## 94. 关于页更新（第 92 步）

关于页还停在早期版本：功能清单没有、来源只写“官网与公众号”、隐私段落写「登录仅用于订阅与收藏」——**站内根本没有登录**，这是会误导人的错误说明。

- 新增「可以做什么」清单（搜索/更新/日历/指南/校区/来源/看板/我的），每项一条链接；
- 数据来源补上已接的院系名单，并指向 `/sources`（每个源的最近采集时间在那里）；加一条「想接入自己部门的公告 → 反馈页」；
- 更正隐私段：说清「没有注册与登录，收藏/订阅/反馈绑在浏览器内随机编号上，服务端无法反推身份，清理浏览器数据等于注销，换设备看不到旧收藏」；
- 下架段补一句「认为处理有误可在 我的 · 申诉 提交申诉」，把申诉入口暴露给被处理方。

自检：`verify_vi` 加 5 项 → 55 项；全量 19/19。

## 95. 「最近更新」加类型筛选 + 修掉坏掉的 JSX（第 93 步）

更新页有「时间」「分类」两行筛选，想只看活动或只看通知只能去搜索页。

- 新增「类型」行：全部 / 活动 / 通知（`?kind=event|notice`），与时间、分类可叠加；
- 类型在**本地过滤**（接口一次 20 条），滤完再按天分组——否则“这一页 20 条刚好全是通知”会让分组看着像丢数据；
- 空态文案改成「没有符合筛选的内容（只看活动），试试放宽时间或分类」。

**顺手修掉一个真 bug**：第 84 步加时间筛选时，分类筛选行的开头 `<div className="filters">` 被吃掉，剩下一段 `<span className="chip-label">分类</span>` 和孤立的 `</div>`——JSX 不配对，`next build` 必失败，但因为本机不跑构建一直没暴露。本轮重写该页时恢复为三个 `role="group"` 的筛选行，并加了「`<div` 与 `</div>` 数量相等」的断言防止再犯。

自检：`verify_search` 加 4 项 → 232 项；全量 19/19。

## 96. 条目页「信息有误？」与预选原因（第 94 步）

详情页原来只有一个「反馈」按钮，点进去表单默认停在「信息有误」——但用户点「反馈」时可能是想说“这条重复了”，得手动改一次选项。

- 详情页拆成两个入口：「信息有误？」（`/report?item=…&reason=wrong`）与「反馈」（不带原因）；
- 反馈页读 `?reason=`，用白名单（`REASON_VALUES.includes`）校验后传给表单作为初始选项——**不直接信任 URL 参数**，非法值回落到 `wrong`；
- 表单第一次渲染就用 `useState(() => …)` 取初值，避免先渲染 `wrong` 再闪一下。

自检：`verify_search` 加 3 项 → 235 项；全量 19/19。

## 97. 条目页「信息有误？」与预选原因（第 94 步）

详情页原来只有一个「反馈」按钮，进去默认停在「信息有误」——但用户点「反馈」时可能是想说“这条重复了”，还得手动改一次。

- 详情页拆成两个入口：「信息有误？」（`/report?item=…&reason=wrong`）与「反馈」（不带原因）；
- 反馈页读 `?reason=`，用白名单 `REASON_VALUES.includes` 校验后作为表单初值——**不直接信任 URL 参数**，非法值回落 `wrong`；
- 表单用 `useState(() => …)` 取初值，避免先渲染 `wrong` 再闪一下。

自检：`verify_search` 加 3 项 → 235 项；全量 19/19。

## 98. 一次自伤事故：`_*.py` 把 `__init__.py` 删了

清临时脚本时写了 `root.rglob("_*.py")` 并逐个 `unlink()`，本意是清 `_patch_*.py`，但通配符同时匹配 `__init__.py`——`app/`、`app/db/`、`app/ingest/`、`app/search/`、`migrations/versions/`、`tools/_offline/pydantic/` 等 9 个包初始化文件被删，且随提交推到了远端。

恢复：`git show HEAD^:<path>` 逐个写回 → 提交 `fix: 恢复被清理脚本误删的包初始化文件` → 用 GitHub API 逐个核对远端 `__init__.py` 存在（0/72/502/147/36/1138 字节）；`verify_search` 235 项、全套 19/19 复跑通过。

教训：**删除前先打印路径并肉眼确认**；`Path.rglob` 的正则式 glob 很容易波及 `__init__.py` 这类合法文件。`.gitignore` 已改为
```
nicheknow/apps/api/_*.py
nicheknow/apps/web/_*.py
!__init__.py
```
（前三行分别是两个忽略规则与一条反忽略，`git check-ignore -v` 确认 `__init__.py` 不被忽略。）

## 99. 空结果页给出「放宽筛选」（第 95 步）

零结果页原来只给热词、指南与分类——那是「关键词没命中」的补救。但另一种更常见的情况是：**关键词有结果，被筛选条件筛空了**（比如「讲座 + 四牌楼 + 近 7 天 + 需报名」）。这时给热词毫无帮助，用户需要知道是哪一枚筛选把他卡住了。

- 空态顶部加 `.relax`：「当前筛选可能太窄，去掉一个试试」，逐项列出当前生效的筛选，每个都是一键移除的链接（`去掉「四牌楼」`）；
- 只在 `activeFilters.length > 0` 时出现——没筛选还给这行就是废话；
- 排序不算「筛选」，不参与放宽列表（去掉排序不会让结果变多）。

自检：`verify_search` 加 3 项 → 238 项；全量 19/19。

## 100. 空月份的日历提示（第 96 步）

翻到一个月没有活动，页面就是一张全空的月历，没有一句解释——用户不知道是「真的没有」还是「这站坏了」。

- `monthTotal === 0` 时在月历上方加 `.cal-empty` 卡片：标题「这个月还没有收录到活动」，
  正文说明两种可能（还没发 / 我们还没接上主办方渠道），三个出口：看下个月、搜「即将开始」、看来源页；
- `role="status"` 让读屏把这段当成状态变化读出来，而不是静默换页；
- 有活动时整块不渲染，不占位置。

自检：`verify_search` 加 3 项 → 241 项；全量 19/19。

## 101. 空来源的三种情况（第 97 步）

来源详情页在「该来源 0 条」时只写一句“暂时还没有已发布的内容”——但原因完全不同，用户该做的事也不同：没跑过采集、跑了但失败、跑了也正常但内容还在草稿。

- 空态按 `runs[0].status` 分三段：
  - 没有运行记录 → 「刚登记，采集任务还没跑过」；
  - 最近一次 `failed` → 「最近一次采集（时间）失败了，可能站点改版或临时不可达；恢复后会自动补齐」；
  - 其他 → 「采集是正常的（结果），但抓到的内容还在草稿或已被其他来源收录」；
- 三个出口：按这个来源搜、看其他来源、回首页；样式 `.empty-title`。

自检：`verify_sources` 加 3 项 → 109 项；全量 19/19。

## 102. 指南空结果的三种出路（第 98 步）

指南列表搜不到时只有一句「还没有「xx」相关指南」+「欢迎提交」。实际上多数情况是**筛选太窄**（部门 + 校区 + 关键词叠在一起），不是真的没有。

- 空态分三段：
  - 有筛选时先给「去掉「学生工作部」」「去掉校区筛选」「去掉分类」，点一下回到宽口径；
  - 「常见入口」：学生工作部、办得最快的、全部指南——给三条**手上有内容**的路，而不是让用户自己重想关键词；
  - 最后才是「没找到你要办的事？提交你遇到的流程」。
- 标题按有无关键词切换：`还没有「xx」相关` / `这个条件下还没有`——后者不该把筛选条件说成关键词。

自检：`verify_guide` 加 3 项 → 172 项；全量 19/19。

## 103. 收藏办事指南（第 99 步）

指南是「要办的事」，比通知更值得收藏：补办学生证、宿舍报修、成绩单打印这些，一个人一年可能跑两三次。之前只能收藏通知类条目，指南收藏不了。

- 数据：新表 `guide_favorites(user_id, guide_slug, created_at)`，主键 `(user_id, guide_slug)`，`guide_slug` 外键到 users 的删除级联；迁移 `0013_guide_favorites`。
- 接口：`GET /v1/me/guide-favorites`（列表，JOIN guides 取标题/部门/校区/时长）、`PUT /v1/me/guide-favorites/{slug}`（幂等）、`DELETE /v1/me/guide-favorites/{slug}`；未知 slug 返回 404「没有这条指南：…」。
- 前端：指南详情页「☆ 收藏这条」，键 `nk:guide-fav` **与条目收藏 `nk:fav` 分开**——混在一个数组里，取消条目收藏会误删指南；「我的」新增「收藏的指南」标签页。
- 本地优先：先写 localStorage 再异步同步接口，后端不可用时照样能收藏（演示模式）。

自检：`verify_user` 加 9 项（表结构、外键、路由、幂等、列表带标题/部门/时间、取消、取消不存在）；`verify_guide` 加 4 项（组件/详情页/本地键/我的页）；全量 19/19。

## 104. 预览页收藏办事指南（第 100 步）

线上演示（GitHub Pages）之前只能收藏通知：卡片上点 ☆ 有效，指南卡却没有收藏入口，而“补办学生证”这类才是真正会反复用的。

- 键与 Next 应用一致：`nk:guide-fav`，存 `{slug, title, dept, duration}` 数组——只存 slug 的话，预览页没有后端可查，收藏面板就只剩一串 slug。
- 指南卡右下角 ☆ / ★，`event.preventDefault()` + `stopPropagation()`：卡片本身点击是“展开材料与步骤”，不加这两句会同时展开。
- 「我的」计数改成「N 条通知 · M 条指南」，避免用户以为指南没存上。
- 本地存储异常（隐私模式）用 try/catch 吞掉，不打断浏览。

自检：`check_preview_js` 的 expect 加 `guide-fav-btn`/`toggleGuideFav`；全量 19/19；standalone 135727 字节，线上已生效（CDN 约 40 秒）。

## 105. 预览页「我的」列出收藏的指南（第 101 步）

第 100 步只把计数改成了「N 条通知 · M 条指南」，但点进「我的」看到的仍然只有通知——计数说收藏了、列表里没有，比不显示更糟。

- `showMine()` 里渲染 `#mine-guides`：每条「指南标题 + 部门 · 时长」+ 右侧取消按钮；没有收藏时整块 `hidden`，不占高度。
- 点标题走 `openGuide(slug)`：切到指南区、清空指南搜索、展开该条的详情、滚动过去。**不直接跳新页面**，因为预览是单页应用式演示，跳转会让「我的」状态丢失。
- 取消用同一个 `toggleGuideFav`，删完立即重绘计数与列表，不需要刷新。

自检：`check_preview_js` expect 加 `mine-guides`/`openGuide`；全量 19/19；standalone 138230 字节，线上已生效。

## 106. 指南收藏上限 30 条（第 102 步）

收藏没有上限时，一个人能把 10 条指南存成 40 条，收藏页就退化成第二个列表页，失去「我常办的几件事」的意义。

- 上限 `MAX_GUIDE_FAVORITES = 30`：后端写库后 `TRIM_GUIDE_FAVORITES` 删最旧（一条 SQL：保留按 `created_at DESC` 的前 30），内存回落同样 `del book[30:]`；前端 localStorage 也 `.slice(0, 30)`，三处同规则。
- 满了再点收藏不会静默失败：按钮 `title` 写「最多 30 条，先取消一条再收藏」，取消随时可用。
- 为什么是 30：一个人一年真正要办的校内事项通常个位数，30 足够覆盖「帮室友也存一份」；再大就说明该用搜索而不是收藏。

自检：`verify_user` 加 3 项（真跑 31 条只留 30、丢最旧、留最新）→ 44 项；`verify_guide` 加 3 项（常量/裁剪/提示）→ 179 项；全量 19/19。

## 107. 指南收藏显示收藏时间（第 103 步）

收藏页只有「部门 · 时长」，看不出“这条是什么时候存的」。一个学期过后再打开，分不清哪条是上周为室友存的、哪条是半年前的旧需求。

- 写入时记 `favoritedAt`（ISO 时间），显示用 shared 的 `relativeTime()`：「刚刚 / 3 小时前 / 5 天前 / 11-20」；**旧数据没有这个字段就不显示**，不补一个假时间。
- 时间戳与更新同一个 localStorage 写入，失败就整条不写入，不会出现“收藏了但时间是空”的半状态。

自检：`verify_guide` 加 2 项 → 181 项；全量 19/19。

## 108. 指南收藏与后端对齐（第 104 步）

之前指南收藏只在浏览器里：`toggleGuideFavorite` 会 `PUT` 后端，但**从不读回**。换台设备、清缓存后收藏就“消失”了，而后端明明有记录。

- 新增 `fetchGuideFavorites()`：`GET /v1/me/guide-favorites`，把 `favorited_at` 映射成 `favoritedAt`。
- 合并规则：**服务端为准**（它有真实时间戳），本地只保留服务端还没有的条目（刚点完、同步未成功的那条）；合并结果写回 localStorage，并截到 30 条。
- 我的页改成 `useState` + 两次 `useEffect`：先渲染本地（不白屏），服务端返回后再替换；组件卸载置 `alive=false`，避免迟到响应覆盖。
- 拉取失败（`!res.ok` 或超时）返回 `null`，页面继续用本地数据——演示模式不受影响。

自检：`verify_guide` 加 2 项 → 183 项；全量 19/19。

## 109. 收藏同步失败可见、可重试（第 105 步）

第 104 步读回了服务端列表，但 `syncGuideFavorite` 失败时是**静默吞掉**的：用户以为存上了，换设备才发现没有。静默失败是最难补救的一类问题——用户根本不知道要补救。

- `syncGuideFavorite` 现在把失败条目写进 `nk:guide-fav-pending`（slug 数组），删除成功后从待同步里移除。
- 我的页顶部出现黄色提示条：「N 条收藏还没同步到服务端 [重试]」；点重试走 `flushGuideFavorites()`，逐条按当前本地状态 `PUT`/`DELETE`，**仍然失败才继续留在待同步**。
- 提示条只在 `pending > 0` 时渲染，成功同步后自动消失。

自检：`verify_guide` 加 3 项 → 186 项；全量 19/19。

## 110. 收藏上限由配置决定（第 106 步）

上一轮把 30 写死在三个地方（后端常量、前端常量、预览页 slice）。真要调成 20 或 50，得改三处，漏一处就出现「本机 50 条、服务端 30 条」。

- 新增 `settings.guide_favorite_limit: int = 30`（环境变量 `GUIDE_FAVORITE_LIMIT` 可覆盖）。
- `user_repo` 读配置算出 `MAX_GUIDE_FAVORITES`；**离线自检环境没有 pydantic-settings 时 `except` 回落 30**，不让自检因为缺依赖而失败。
- `GET /v1/me/guide-favorites` 返回 `limit` 字段；前端拉到后写入 `serverLimit`，「我的」页显示「最多收藏 N 条」，不再假设是 30。
- 预览页仍是本地静态演示，保持 30 不变。

自检：`verify_guide` 加 3 项 → 189 项；全量 19/19。


## 111. 条目收藏也有上限（第 107 步）

条目收藏原本没有上限：一直点下去，localStorage 和 `favorites` 表都会长。现在与指南收藏同一套规则，只是数字不同（条目 100 条、指南 30 条）。

- 配置：`app/core/config.py` 的 `item_favorite_limit: int = 100`，环境变量 `ITEM_FAVORITE_LIMIT` 可覆盖；离线自检没有配置模块，`user_repo` 用 `try/except` 回落到 100。
- 写库：`user_sql.TRIM_FAVORITES` 在插入后执行，保留 `created_at DESC` 前 N 条（`NOT IN (SELECT ... LIMIT :keep)`，一条 SQL 完成，不需要先把 id 全读出来）。
- 内存：`user_memory.set_favorite(..., limit=...)` 插入到列表头并 `del bucket[limit:]`，与数据库同语义（新的在前、丢最旧）。
- 接口：`GET /v1/me/favorites` 多返回 `limit`，前端不必写死。
- 页面：「我的 · 收藏」顶部写明「条目收藏最多 100 条（超出时丢最旧的一条）；办事指南另算」。

自检：`verify_user.py` 52 项（真插 105 条、裁剪后 100 条、`cap-000` 被丢；另加 6 条接线断言）。


## 112. 「我的收藏」按分类分组（第 108 步）

收藏多了以后，平铺的列表只剩「一堆卡片」，想找某类得从头翻。现在按分类分组，组内按条数倒序。

- 分组在页面里算（`favoriteGroups`）：`Map` 按 `item.category` 归拢，名字走 `categoryBySlug(slug)?.name`，没有分类的归「其他」。
- 排序：`b.items.length - a.items.length || a.name.localeCompare(b.name)`——条数多的先看，同数按中文名稳定排序。
- 组头显示条数；组内仍是原来的 `ItemCard`，交互不变。
- 组是 `<section>` + `<h2>`，读屏能按标题跳转。

自检：`verify_user.py` 56 项（分组存在、中文名、排序、样式接线）。


## 113. 收藏导出成清单（第 109 步）

收藏是给自己看的，也需要能带走：期末整理资料、把讲座清单发给同学、换设备前留个底。现在「我的 · 收藏」右上角有「导出清单（.md）」。

- 纯前端生成（`apps/web/lib/export.ts`），不新增接口、不需要登录：数据本来就在浏览器里。
- 结构：`# 泥车知道 · 我的收藏` → 导出时间 → `## 信息` 按分类分组 → `## 办事指南` 单列 → 页脚版权说明。
- 每条信息是 Markdown 链接，指向 `https://nicheknow.cn/item/{id}`，后面跟「时间 · 校区」；指南同理指向 `/guides/{slug}`，跟「部门 · 时长」。
- 空收藏也导出（只有一句「还没有收藏」），比点了没反应好。
- 文件名 `nicheknow-favorites-YYYYMMDD.md`。

自检：`verify_user.py` 61 项（导出函数、分组、链接、文件名、按钮接线）。


## 114. 订阅也按分类分组（第 110 步）

订阅多了以后，「我的 · 订阅」同样是一长条，看不出自己订了哪几类、哪类订得多。现在按分类分组，与收藏同一套版式。

- 归拢键：`sub.category ?? "all"`，名字走 `categoryBySlug(...)?.name`，没有分类的订阅归「全部内容」（订阅的是「全部新内容」而不是某一类）。
- 排序：数量倒序 → 中文名，条数多的组先看。
- 组头显示「N 个」；组内每行仍是标题 + 频率 + 订阅日期 + 取消按钮。
- 复用 `.fav-groups/.fav-group/.fav-group-head`，不新增样式。

自检：`verify_user.py` 66 项（分组计算、中文名、全部内容、排序、组头）。


## 115. 空收藏时给点东西可点（第 111 步）

「还没有收藏 → 去逛逛」是句废话：用户刚点进来就被弹回首页。现在空态里直接给三条办事指南与两个出口。

- 指南来自现有接口（`getGuides({ pageSize: 3 })`），进入「我的」时拉一次，失败就只显示两个按钮，不阻塞页面。
- 每行「标题 · 部门」，点进 `/guides/{slug}`；出口是「办事指南」与「最近更新」——两个最可能有用的地方，而不是笼统的首页。
- **顺带修复一个会导致构建失败的缺陷**：第 108、110 步把 `favoriteGroups` / `subscriptionGroups` 的计算插进了 `useEffect` 内部，JSX 里引用它们会 `Cannot find name`。自检只做字符串匹配，所以没拦住。现已把两段计算移回组件体、JSX 之前，并给自检加了「分组不在 effect 内、在 JSX 之前」的结构断言。

自检：`verify_user.py` 73 项。


## 116. 订阅空态也能直接挑（第 112 步）

订阅空态原来只有一句「去挑一个分类」，点回首页还得自己找。现在直接给六个“真有人订”的分类，外加两个出口。

- `SUGGESTED_CATEGORIES` 只挑讲座、学业、就业、生活、校园、奖学金六类——12 个全铺出来等于没推荐。
- 每个 chip 直接进 `/category/{slug}`，在分类页点「订阅更新」即可，路径最短。
- 另两个出口是「最近更新」（先看看有什么）与「活动日历」（时间维度）。
- 复查时发现**上一轮遗留的导入缺失**：`mine/page.tsx` 用了 `categoryBySlug`，但 `@nicheknow/shared` 的 import 里只有 `relativeTime`——同样会导致构建失败，自检只查字符串没发现。已补齐，并加了「共享库导入齐全」断言（扫源码里用到的符号，逐个比对 import 行）。

自检：`verify_user.py` 77 项。


## 117. 收藏按时间分组（第 113 步）

收藏多了以后，「上周收了什么」比「收了哪些类」更常用——分类分组解决“找某类”，时间分组解决“最近存了什么”。这轮把收藏列表改成按时间切两段。

- 分界：`Date.now() - 7 天`；`favoritedAt` 有效且不早于分界的进「本周收藏」，其余进「更早收藏」。
- 没有收藏时间的旧本地数据**归「更早」而不是猜成本周**——宁可保守。
- 服务端收藏现在会带回 `favorited_at`：`GET /v1/me/favorites` 本来在 SQL 里就取了这个字段，只是前端没透传；这轮补上了 `FavoriteView.favoritedAt`。
- 组顺序固定：本周在前，不受条数影响。

自检：`verify_user.py` 81 项（时间字段、透传、7 天切分、两组名字、顺序）。


## 118. 收藏里的活动也能进日历（第 114 步）

清单解决了“带走文字”，日程解决“别忘了去”。收藏区现在多一个「导出日程（.ics）」。

- 只导出**带开始时间**的条目：通知没有 `startsAt`，硬塞进日历会变成全天事件，误导。
- 默认时长 2 小时（活动时长多数没写）；时区固定 `Asia/Shanghai`，与站点一致。
- `UID` 用 `{item_id}@nicheknow.cn`，同一条重复导入日历不会生成两份。
- 文本按 RFC 5545 转义（`\` `;` `,` 换行），长行按 74 字节折行（UTF-8 下一个汉字 3 字节，所以不能按字符数折）。
- 一条活动都没有时按钮禁用，`title` 说明原因，而不是点了下载一个空文件。

自检：`verify_user.py` 89 项。


## 119. 订阅可以一次全退（第 115 步）

订阅是“试错型”的：先订三四个分类，发现太吵想全退，原来只能一个个点。现在订阅区顶部有「全部取消」。

- 先 `window.confirm` 确认并说明数量，取消类操作不该点错就执行。
- 按当前列表逐个 `DELETE /v1/me/subscriptions/{id}`，**不用批量接口**：后端没有事务性批量删除，逐个删失败时也只是少退几个，不会出现“一部分成功一部分 500”。
- 执行期间按钮变「正在取消…」并禁用，避免连点。
- 订阅清空后回到空态（上一轮刚给空态加了分类推荐），不是一片白。
- 收藏不受影响——退订与收藏是两件事，页面上也写明了。

自检：`verify_user.py` 94 项。


## 120. 收藏多了可以搜（第 116 步）

收藏超过二三十条，翻找就变成体力活。收藏标签页顶部多了一个搜索框。

- **本地过滤，不打接口**：收藏本来就已经在内存里，再发一次请求既慢又没必要；输入即时生效。
- **匹配范围**是标题、分类名、校区——用户记得的通常是「那个讲座」「九龙湖那条」，不会记得 id。
- 过滤后分组（本周收藏 / 更早收藏）按可见条目重算，计数跟着变，不会出现「显示 3 条、分组写 8 条」。
- 搜不到时区分两种空：**还没有收藏**（给推荐入口）与**没搜到**（给「清空搜索」），两者混用会让用户以为收藏丢了。
- 导出按钮跟着可见条目走：搜出 2 条带时间的活动，导出的就是这 2 条。

自检：`verify_user.py` 100 项。


## 121. 订阅也能搜（第 117 步）

订阅同样会越积越多，收藏那个搜索框顺手挪到订阅标签页。

- 匹配 **标题 / 分类名 / 校区 / 关键词** 四个字段：订阅的“名字”本来就是这几样拼出来的。
- 分类和校区在数据里是 slug，显示要中文名 → 用 `categoryBySlug()` / `campusName()` 还原后再匹配，否则用户搜「九龙湖」永远搜不到。
- 分组（全部内容 / 各分类）按可见订阅重算，计数随之变化。
- 有订阅但被过滤空时给「清空搜索」，没有订阅时仍给分类推荐——两种空态不能混。

顺带修掉一个**时间炸弹**：`verify_search.py` 原来用「讲座」验证 `sort=upcoming`，而演示数据里那场讲座就在当天 19:00；到点之后这条断言就红。改成空查询浏览（池子里总有未来活动），并注释说明原因。

自检：`verify_user.py` 106 项、`verify_search.py` 241 项。


## 122. 两个搜索框各管各的（第 118 步）

收藏和订阅共用一个 `keyword` 时，从收藏切到订阅会遇到一个尴尬：词还在，订阅页却显示「没有匹配」——其实只是两个 tab 的搜索词被混在了一起。

- 两个 tab 各有自己的状态：`favKeyword` / `subKeyword`，`matchText(needle, ...parts)` 显式接收关键词。
- 切 tab 不清空输入：用户在自己的 tab 里继续输入是正常的，切回来还能看到上次的关键词。
- 计数（`N / M`）也各算各的。

自检：`verify_user.py` 112 项。


## 123. 我的页告诉你数据存哪（第 119 步）

匿名身份的好处是不用登录，代价是“数据到底存在哪”不直观：收藏写进 localStorage 了，还是也进了服务端？后端没起的时候用户看不到任何提示，只会觉得“怎么换台设备就没了”。

「我的」页标题下多了一行小字：

- **已连接服务端**：收藏与订阅会同步（绿色实线徽标）。
- **仅本机保存**：后端未连接，数据只在这台设备（灰色虚线徽标）。

实现上是一个**只读探测**：`probeServer()` 发 `GET /v1/me`，2.5s 超时，成功即连接、失败即本机。它不改任何本地数据、不写日志；探测失败也不弹错，只是把事实说出来。

自检：`verify_user.py` 118 项。


## 124. 收藏也能按校区筛（第 120 步）

收藏页原来只有关键词。但“我收藏了哪些九龙湖的事”是更自然的问法——尤其活动类收藏，地点常常比标题更先被想起来。

- 校区选项**从收藏里现算**（`new Set(campusName)`），不写死七个校区：收藏里没有的校区不出现，避免点进去空列表。
- 只有一个校区时不渲染 chip 行——一个选项的筛选器是噪音。
- 校区与关键词**叠加**过滤，计数 `N / M` 的条件也跟着变成「有词或有校区」。
- 再点一次已选中的校区即取消（`favCampus === name ? "" : name`），和站内其他 chip 的行为一致。

自检：`verify_user.py` 123 项。


## 125. 订阅里的关键词标出来（第 121 步）

订阅项本身就叫「讲座 · 九龙湖」这种拼出来的标题，用户很难一眼看出自己当初设的关键词是哪一段。现在订阅列表里把关键词那一段标成金色。

- 只高亮**第一处**命中：一条订阅只有一个关键词，标满整行反而更乱。
- **大小写不敏感**（`toLowerCase` 比对），但标出来的是原文那一段，不改写用户输入。
- 关键词为空、或标题里没有这个词（历史数据被改过）→ 原样返回，不报错、不显示空 `mark`。
- 用 `<mark>` 而不是 `<span>`：屏幕阅读器与浏览器自带的“查找高亮”语义一致。

自检：`verify_user.py` 129 项。


## 126. 一键导出我的全部数据（第 122 步）

匿名身份最大的风险是「清一次浏览器缓存就全没了」，而且用户自己看不到到底存了什么。所以给一个整包导出。

导出的 JSON 长这样：

```json
{
  "app": "泥车知道", "version": 1, "exportedAt": "...", "clientId": "nk-...",
  "counts": { "favorites": 6, "subscriptions": 2, "reports": 0, "appeals": 0, "guideFavorites": 1 },
  "favorites": [{ "itemId": "evt-1001", "title": "...", "url": "https://nicheknow.cn/item/evt-1001" }],
  "subscriptions": [...], "guideFavorites": [...], "reports": [...], "appeals": [...]
}
```

- **纯本地生成**，不经过服务端：导出这件事本身不该依赖网络；
- 带 `version` 与 `exportedAt`：以后要写“导入”时能判断格式；
- 收藏里附**原文链接**：备份给人看时，光有标题没法回到原文；
- `counts` 放在最前面：一眼能看出「我到底存了多少东西」。

自检：`verify_user.py` 135 项。


## 127. 从备份恢复（第 123 步）

有了导出，就得有导入，否则备份只是个安慰。「我的」页多了「从备份恢复（.json）」。

- 三重校验：能解析成 JSON、`app === "泥车知道"`、`version === 1`；任何一条不满足都给出具体原因，而不是笼统的「导入失败」。
- **合并而非覆盖**：订阅按「分类|校区|关键词」去重、指南按 slug 去重、反馈与申诉按 id 去重，本机已有的不会被清掉。
- 指南收藏恢复后按上限截断，不会因为导入而突破 30 条。
- **收藏内容不恢复**：导出里只有摘要（标题/分类/校区/链接），缺 `kind`、`summary`、`organizer` 等字段，硬塞回来会渲染成坏卡片。导入结束会明确告诉用户「收藏的 N 条没有恢复，请用文件里的原文链接重新收藏」——这比静默丢数据或造出坏数据都好。
- 恢复成功后 `location.reload()`，让所有 tab 重新从本地读一遍，避免内存态与 localStorage 不一致。

自检：`verify_user.py` 144 项。


## 128. Meilisearch 作为兜底召回（第 124 步）

之前 Meili 只做了「推索引」(`reindex`)，查询侧没用上。现在接成**兜底**，而不是主检索。

为什么不换掉自研引擎：站内排序有大量业务规则（新鲜度、机构等级、完整性、报名状态、来源、时间窗），换成 Meili 打分会让「为什么这条排第一」变得不可解释；而 Meili 真正的长处是**拼写容错**——恰好是本地引擎最弱的一环。

链路：

```
本地引擎 search(q)
  └─ total == 0 且配置了 MEILISEARCH_URL
       └─ Meili 宽松召回 top20 id → 从池子里取子集 → 本地引擎重排
```

三条纪律：

- **只在零结果时调用**，正常搜索不会多付一次网络往返；
- **失败进 60 秒冷却**（`mark_down()`），避免高峰期每个零结果请求都等 2.5s 超时；
- **只拿 id 不拿排序**，排序仍由本地引擎决定，两套打分混用会让结果不可解释。

没有 `MEILISEARCH_URL` 时全模块立即返回空，不报错、不打日志——演示环境与离线自检都走这条路。

自检：`verify_meili.py` 13 项（开关、冷却、空查询、状态字段、路由接线、reindex 推 maxTotalHits）。


## 部署套件与 CI

生产部署不是「跑起来」三个字，而是**能升级、能备份、能回滚、出事能查**。仓库里现在有：

| 文件 | 作用 |
|---|---|
| `deploy/docker-compose.prod.yml` | db / meili / api / web / caddy 五个服务；数据库不映射端口；三个 healthcheck；密钥全部来自 `.env` |
| `deploy/Caddyfile` | 自动 HTTPS；安全头（CSP、`frame-ancestors 'none'`）；`/v1/*` 转 API，静态资源长缓存 |
| `deploy/.env.example` | 变量清单；真实 `.env` 已被 `.gitignore` 拦住 |
| `deploy/backup.sh` | `pg_dump -Fc` + Meili 快照，默认保留 14 份 |
| `deploy/upgrade.sh` | `git pull` → 重建镜像 → `alembic upgrade head` → 重启 |
| `DEPLOY.md` | 从装 Docker 到上线检查清单的七节步骤，含 **ICP 备案**与校徽素材两个非代码前置条件 |

`python -m app.ingest.reindex` 负责把条目推进 Meilisearch：**只推检索字段，不推正文**（版权与体积两个原因），并且未配置 Meili 时返回 `skipped:no-meilisearch` 而不是报错——离线环境与演示环境不该因为没装搜索引擎就崩。

`.github/workflows/ci.yml` 是第一个**真实构建验证**：GitHub Actions 上跑 21 套后源自检，再跑 `tsc --noEmit` 与 `next build`。本机无网络装不了依赖，这条流水线就是补上这一环的地方——第一次跑大概率会暴露类型错误，按报错修即可。

## 我的页：导入上限与收藏排序

- 导入备份前先看大小：超过 **10 MB** 直接拦下并说明原因（正常备份是几十 KB，选错文件时能立刻发现）。
- 收藏排序两档：**最近收藏**（按收藏时间）与**最近活动**（按开始时间正序，没有开始时间的通知排最后）。后者是「我收藏的里最近要去哪个」的用法。

两者都只在前端，不新增接口——数据已经在手上了。
