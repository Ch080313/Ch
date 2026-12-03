# 「泥车知道」技术设计文档（TECH_DESIGN）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v1.0 |
| 对应 PRD | 《泥车知道-PRD-v1.0》，含 2026-12-02 三项决策 |
| 产品域名 | https://nicheknow.cn |
| 编写日期 | 2026 年 12 月 2 日 |
| 读者 | 前端、后端、数据/采集、运维 |
| 范围 | 技术栈、项目结构、数据模型、关键技术点 |

**已确认的产品约束（直接影响技术设计）**

1. 校徽、校名已取得学校书面授权，前端可直接使用官方 VI 资源，但资源需版本化管理。
2. **只接入机构认证号与官网**，不采集个人公众号、个人号文章、朋友圈与群聊内容。采集器需要白名单机制，而非黑名单过滤。
3. 类目为 **12 类**：活动 5 类（arts / recruitment / lectures / skills / careers）+ 通知 7 类（campus / research / departments / life / academics / scholarships / services），**不含留学（exchange）**。

---

## 0 与 PRD v1.1 的对齐（本版新增）

PRD v1.1 吸收了外部评审，以下 8 项直接改变技术方案；本文件其余章节若与此冲突，以本节为准。

| 项 | v1.1 结论 | 对本文件的影响 |
| --- | --- | --- |
| 内容授权 | L1/L2/L3 三级，`content_access ∈ {public, licensed, none}` | `items` 增加 `content_access`；`content_text` 仅 L2 落库；向量只对 L2 建 |
| 公众号来源 | 官网 60 + 授权号 20；不采个人号、不接抓取类三方服务 | `sources` 增加 `license_status`；采集器只认 `platform ∈ {website, wechat_org, rss, manual}` |
| 来源健康度 | 每源最近成功时间、连续失败数、状态机 | `sources` 增加 `last_ok_at`、`consecutive_failures`、`status(active/degraded/paused)` |
| 拼音检索 | 应用层生成候选 + 索引期派生字段 | Meili 增加 `title_pinyin`、`title_initials`、`aliases`；三路并行查询 |
| 语义召回 | 推迟 V1.2，MVP 只做词法多路 | 4.4 的 pgvector 分支标记为 V1.2；MVP 不部署向量模型 |
| 任务队列 | MVP 不用 Celery | 采集走 worker 循环 + systemd timer，Redis 只做缓存/限流 |
| SLA | 快路径 300ms / 慢路径 2s 两档 | 4.4 的单一 200ms 指标改为按路径分别打点 |
| 部署规格 | 4C8G（2C4G 会 OOM） | 成本表按 4C8G 计；索引重建放低峰 |

**不在本文件实现的内容**：首页 6 列瀑布流、登录体系、评论留言——原因见 PRD 0.2 与 1.9。

---

## 1 技术栈选择

### 1.1 选型原则

- **一个人也能维护**：MVP 阶段团队 2–3 人，优先选"单体 + 托管组件少"的方案，避免微服务。
- **搜索是核心，不是插件**：搜索引擎、词典、评估集必须能独立演进，所以搜索链路单独设计（见 4.4）。
- **中文优先**：分词、同义词、拼音纠错按中文校园语境配置，不依赖英文默认行为。
- **可降级**：任何外部依赖（LLM、微信、第三方 RSS）失效时，站点仍可读、可搜。
- **成本可控**：单机 4C8G 起步，月成本 ≤ ¥400，DAU 1 万内不换架构。

### 1.2 总览

| 层 | 选型 | 版本 | 用途 | 关键理由 |
| --- | --- | --- | --- | --- |
| 前端框架 | Next.js（App Router） | 15.x | SSR/ISR、路由、图片优化 | 首屏与 SEO 需要服务端渲染；RSC 减少客户端 JS |
| UI 运行时 | React | 19.x | 组件 | 与 Next 15 配套，支持 Server Actions |
| 语言 | TypeScript | 5.6+ | 全前端 | 类型约束接口契约 |
| 样式 | Tailwind CSS | 4.x | 原子化样式 | 设计令牌（深绿/金黄）集中配置，改版成本低 |
| 组件 | shadcn/ui + Radix Primitives | 最新 | 无障碍组件底座 | 源码可控、可深度定制，不引入黑盒设计系统 |
| 数据请求 | 原生 fetch + Server Actions；TanStack Query 仅用于强交互面板 | 5.x | 缓存与乐观更新 | 列表页走 RSC，避免全站客户端请求 |
| URL 状态 | nuqs | 2.x | 搜索筛选同步到 URL | 可分享、可被爬、前进后退正确 |
| 国际化 | next-intl | 3.x | 中/英切换 | 与 App Router 集成好 |
| 表单校验 | react-hook-form + zod | 最新 | 报料、订阅、后台 | 前后端共用 zod schema |
| 后端框架 | FastAPI | 0.115+ | REST API、OpenAPI | 异步、Pydantic 校验、自动文档 |
| 运行时 | Python | 3.12 | 后端与采集 | 采集/文本处理/LLM 生态最全 |
| ORM | SQLAlchemy（async）+ asyncpg | 2.0 | 数据访问 | 2.0 风格类型友好，异步连接池 |
| 迁移 | Alembic | 1.13+ | 表结构版本化 | 与 SQLAlchemy 同源 |
| 校验 | Pydantic | 2.x | 请求/响应/抽取结果 | 与 FastAPI 一体，抽取结果可直接校验 |
| 任务调度 | APScheduler / systemd timer（MVP）；Celery 5.4（>5 万条/日再引入） | — | 采集、抽取、提醒 | MVP 少一个 broker 与一套监控，worker 进程内循环 + 定时触发即可 |
| HTTP 客户端 | httpx | 0.27 | 采集请求 | 支持 HTTP/2、超时与重试 |
| 解析 | selectolax / lxml + trafilatura | 最新 | 列表页与正文 | 快、容错好；正文抽取用 trafilatura |
| 浏览器渲染 | Playwright（仅必要源） | 1.4x | JS 渲染页兜底 | 只对白名单站点启用，避免资源失控 |
| 中文处理 | jieba（自定义词典）+ pypinyin + rapidfuzz | 最新 | 分词、拼音、纠错 | 轻量、可离线、可解释 |
| 指纹去重 | simhash（64 位） | 自研 40 行 | 近似重复 | 无需模型，毫秒级 |
| 主数据库 | PostgreSQL | 16 | 业务数据 + 向量 + 全文兜底 | 一库多用，减少组件 |
| 向量扩展 | pgvector | 0.8（HNSW） | 语义召回（**V1.2**） | 与业务同库；MVP 不启用，避免与采集抢 CPU |
| 模糊匹配 | pg_trgm | 内置 | 标题相似、后台搜索 | 支撑去重 blocking 与后台检索 |
| 缓存 | Redis | 7.4 | 缓存、限流、热搜 | MVP 不做 broker；单实例足够 |
| 搜索引擎 | Meilisearch | 1.10 | 关键词召回、筛选、高亮 | 中文开箱可用、配置简单、毫秒级 |
| 对象存储 | 阿里云 OSS（本地 MinIO） | — | 封面图、原始 HTML 归档 | 图片走 CDN，降低源站压力 |
| 反向代理 | Caddy | 2.8 | TLS、压缩、静态缓存 | 自动证书，配置极短 |
| 部署 | Docker Compose（单机） | — | 8 个容器 | 与团队规模匹配，迁移云托管也容易 |
| CI/CD | GitHub Actions | — | lint/test/build/deploy | 免费额度够用 |
| 监控 | Prometheus + Grafana + Loki + Sentry | — | 指标、日志、异常 | 开源、可自托管 |
| 埋点 | 自建事件表 + 每日物化视图 | — | 搜索分析 | 避免引入重型 BI，数据留在自己库 |

**明确不引入**：Kubernetes、Kafka、Elasticsearch、微服务网关、独立推荐引擎。理由：MVP 数据量（10 万级条目、日请求 10 万级）用不上，运维成本会吃掉全部人力预算。

### 1.3 前端

**渲染策略**

| 页面 | 策略 | 缓存 |
| --- | --- | --- |
| 首页 | ISR，60s 重新验证 | CDN + 服务端缓存 |
| 分类页 | ISR，60s；筛选参数走客户端 | CDN（按 URL） |
| 搜索页 | SSR（结果随查询变化），不缓存 HTML | 仅缓存 API 结果 60s |
| 详情页 | ISR，300s；发布后主动 revalidate | CDN |
| 日历页 | SSR + 客户端周切换 | 周数据 60s |
| 关于/帮助 | SSG | 长期 |

**目录与职责**

- `app/` 只做路由与数据编排，业务逻辑下沉到 `lib/`。
- 颜色、字号、间距全部走 `app/globals.css` 的 CSS 变量（`--brand-green: #0B5D3B` 等），禁止组件内写死色值。
- 搜索页所有筛选状态用 `nuqs` 写入 URL：`?q=&cat=&campus=&signup=&from=&to=&sort=&page=`。
- 关键词高亮由后端返回 `<em>` 片段（Meilisearch `_formatted`），前端用 `dangerouslySetInnerHTML` 前先做白名单清洗（只允许 `em`）。

**性能预算**

- 首屏 JS ≤ 120 KB（gzip），首页 LCP P75 ≤ 2.0s（4G）。
- 字体：思源黑体/微软雅黑子集化，`font-display: swap`，只加载 400/700 两档。
- 图片：`next/image` + OSS 缩放参数，封面统一 16:9，宽度 640/1280 两档。

### 1.4 后端

**分层**

```
router（参数校验、鉴权） → service（业务编排） → repository（SQL） → model
```

- 禁止 router 里写 SQL；禁止 service 直接拼 HTML。
- 所有外部调用（采集、LLM、邮件）必须有超时、重试上限、熔断开关。
- 所有写操作记录 `audit_logs`（后台）或结构化日志（前台）。

**接口风格**

- 前缀 `/api/v1`，资源名复数，JSON。
- 列表统一返回 `{ items, total, page, page_size, took_ms }`。
- 错误统一 `{ code, message, request_id }`，HTTP 状态码语义正确。
- OpenAPI 由 FastAPI 自动生成，前端类型用 `openapi-typescript` 生成，避免手写 interface。

### 1.5 数据库与存储

| 组件 | 用途 | 备注 |
| --- | --- | --- |
| PostgreSQL 16 | 业务主库 | 单库单实例；按需读写分离（V2） |
| pgvector | 语义召回 | `vector(512)`，HNSW，`m=16, ef_construction=64` |
| pg_trgm | 标题相似、后台模糊搜索 | GIN 索引 |
| Redis 7.4 | 缓存、限流、Celery、热搜 ZSET | 不持久化业务数据，可随时清空 |
| Meilisearch 1.10 | 关键词检索 | 索引可从 PG 全量重建（幂等） |
| OSS / MinIO | 封面、原始 HTML 归档 | 原始 HTML 冷存 90 天 |
| 本地磁盘 | 备份、日志 | 每日 pg_dump 上传 OSS |

### 1.6 基础设施

- 单机 4C8G / 100GB SSD，Ubuntu 24.04，Docker Compose 编排。
- 容器：`caddy`、`web`、`api`、`worker`、`beat`、`postgres`、`redis`、`meilisearch`。
- 备份：每日 03:00 `pg_dump -Fc` → OSS，保留 30 天；每周全量 + WAL 归档（V1.1 起）。
- 发布：GitHub Actions 构建镜像 → 推送私有 registry → SSH 执行 `docker compose pull && up -d`，失败自动回滚上一 tag。

### 1.7 版本锁定

`package.json` 与 `pyproject.toml` 锁定次要版本；`Dockerfile` 固定基础镜像 digest；Meilisearch/Postgres 镜像固定 `1.10.x` / `16.x`，升级需跑迁移与回归测试。

---

## 2 项目结构

### 2.1 仓库布局（monorepo）

```
nicheknow/
├── apps/
│   ├── web/                      # Next.js 15 前端
│   ├── api/                      # FastAPI 后端
│   └── worker/                   # 采集 worker（循环 + 定时触发）
├── packages/
│   ├── ui/                       # 共享 React 组件（可选，先内置于 web）
│   ├── shared/                   # 共享类型、枚举、zod schema（TS）
│   └── dict/                     # 东大词典源文件（yaml/csv）
├── infra/
│   ├── docker/                   # Dockerfile、compose.yaml、.env.example
│   ├── caddy/                    # Caddyfile
│   ├── nginx/                    # 备用
│   └── scripts/                  # 备份、重建索引、灌数据
├── docs/
│   ├── PRD.md
│   ├── TECH_DESIGN.md
│   ├── api.md
│   └── search-eval.md            # 300 条黄金查询与评测结果
├── .github/workflows/
│   ├── ci.yml
│   └── deploy.yml
└── README.md
```

### 2.2 前端目录

```
apps/web/
├── app/
│   ├── layout.tsx                # 全局：校徽、右上"泥车知道"、页脚声明
│   ├── page.tsx                  # 首页（ISR 60s）
│   ├── search/page.tsx           # 搜索结果（SSR）
│   ├── c/[slug]/page.tsx         # 分类页（ISR 60s）
│   ├── item/[id]/page.tsx        # 详情页（ISR 300s）
│   ├── calendar/page.tsx         # 日历（SSR + 客户端周切换）
│   ├── about/page.tsx
│   ├── sitemap.ts
│   ├── robots.ts
│   └── api/revalidate/route.ts   # 后台发布后触发 ISR 失效
├── components/
│   ├── brand/                    # Logo、校徽、字标
│   ├── search/                   # SearchBox、FilterBar、ResultCard、EmptyState
│   ├── item/                     # ItemMeta、SignupBadge、DeadlineCountdown
│   ├── calendar/                 # WeekGrid、EventBlock、AgendaList
│   ├── layout/                   # Header、Footer、Nav、MobileMenu
│   └── ui/                       # shadcn 生成件
├── lib/
│   ├── api.ts                    # 后端 fetch 封装（带 request_id、超时）
│   ├── search-params.ts          # nuqs parsers
│   ├── format.ts                 # 时间、校区、截止天数
│   └── seo.ts                    # JSON-LD、meta
├── styles/
│   └── tokens.css                # 色板、字号、间距
├── public/
│   ├── logo/seu-mark.svg         # 校徽（授权文件见 docs/brand-license）
│   └── patterns/                 # 大礼堂线描、梧桐叶纹理
└── tests/                        # Playwright E2E + Vitest
```

### 2.3 后端目录

```
apps/api/
├── app/
│   ├── main.py                   # FastAPI 实例、中间件、异常处理
│   ├── core/
│   │   ├── config.py             # pydantic-settings
│   │   ├── security.py           # JWT、密码、TOTP
│   │   ├── deps.py               # 依赖注入（db、current_user、rate_limit）
│   │   ├── logging.py            # structlog + request_id
│   │   └── cache.py              # Redis 封装
│   ├── api/v1/
│   │   ├── search.py             # /search, /search/suggest, /search/hot
│   │   ├── items.py              # 列表、详情、相关推荐
│   │   ├── categories.py
│   │   ├── calendar.py           # /calendar, /calendar.ics
│   │   ├── subscriptions.py
│   │   ├── favorites.py
│   │   ├── reports.py
│   │   ├── auth.py               # 微信 OAuth、邮箱 magic link、refresh
│   │   └── admin/                # 审核、源管理、重跑抽取、词典热更新
│   ├── models/                   # SQLAlchemy ORM
│   ├── schemas/                  # Pydantic
│   ├── services/
│   │   ├── search/
│   │   │   ├── query_understand.py   # 归一、纠错、意图、时间/校区解析
│   │   │   ├── recall_keyword.py     # Meilisearch
│   │   │   ├── recall_vector.py      # pgvector
│   │   │   ├── fusion.py             # RRF
│   │   │   ├── rank.py               # 业务排序
│   │   │   └── highlight.py
│   │   ├── ingest/
│   │   │   ├── adapters/             # rss.py, listpage.py, manual.py, wechat.py
│   │   │   ├── pipeline.py           # 抓取→清洗→抽取→去重→入库
│   │   │   ├── dedup.py              # simhash + blocking
│   │   │   └── extract.py            # 规则 + LLM
│   │   ├── notify.py                 # 邮件/微信/WebPush
│   │   └── seo.py                    # sitemap 数据
│   └── workers/
│       ├── scheduler.py            # APScheduler / 兜底 cron 入口
│       └── tasks/                    # crawl_source, parse_doc, reindex, send_digest
├── alembic/versions/
└── tests/
```

### 2.4 关键约定

| 约定 | 说明 |
| --- | --- |
| 时间 | 全部存 `timestamptz`，业务时区 `Asia/Shanghai`，前端只做展示转换 |
| ID | 内部 `bigserial`，对外 `public_id`（nanoid 10 位），避免爬虫遍历 |
| 软删除 | `items.deleted_at`，查询默认过滤，7 天后物理清理 |
| 枚举 | 类目、校区用 PG enum + 代码侧常量双写，避免魔法字符串 |
| 幂等 | 采集按 `url` 唯一；抽取按 `content_hash` 缓存，重跑不重复计费 |
| 索引重建 | `scripts/reindex.py` 从 PG 全量重建 Meilisearch，可随时执行 |
| 密钥 | 只进环境变量/密钥管理，不入库、不写日志 |

### 2.5 本地开发

```bash
cp infra/docker/.env.example .env
docker compose -f infra/docker/compose.yaml up -d postgres redis meilisearch
pnpm --filter web dev          # http://localhost:3000
uv run --directory apps/api uvicorn app.main:app --reload
uv run --directory apps/api python -m app.worker --once   # MVP：单次采集
uv run --directory apps/api python -m app.worker            # 或常驻循环
```

---

## 3 数据模型

### 3.1 实体关系概览

```
sources 1─n raw_docs
sources 1─n items
items n─n sources        (item_sources：同一事件的多个来源)
items 1─n item_tags n─1 tags
items 1─1 item_embeddings
items 1─n events         (日历视角，可为空)
users 1─n subscriptions
users 1─n favorites n─1 items
users 1─n reports
search_logs 1─n search_clicks
items 1─n notify_jobs
```

### 3.2 枚举

```sql
CREATE TYPE item_kind     AS ENUM ('activity', 'notice');
CREATE TYPE category_slug AS ENUM (
  'arts','recruitment','lectures','skills','careers',              -- 活动 5 类
  'campus','research','departments','life','academics',
  'scholarships','services'                                        -- 通知 7 类
);
CREATE TYPE item_status   AS ENUM ('draft','published','expired','hidden');
CREATE TYPE source_tier   AS ENUM ('A','B','C');
CREATE TYPE source_type   AS ENUM ('website','wechat_org','rss','manual');
CREATE TYPE campus_slug   AS ENUM ('sipailou','jiulonghu','dingjiaqiao','wuxi','suzhou','online','other');
CREATE TYPE crawl_status  AS ENUM ('queued','running','ok','failed','blocked');
CREATE TYPE report_status AS ENUM ('open','accepted','rejected','done');
```

> `source_type` 只允许 `wechat_org`（机构认证号），个人号没有入库入口；管理后台新增源时必须填写"认证主体"与"授权凭证编号"，否则不允许保存。

### 3.3 核心表 DDL

```sql
-- 信息源
CREATE TABLE sources (
  id              bigserial PRIMARY KEY,
  name            text NOT NULL,
  tier            source_tier NOT NULL,
  type            source_type NOT NULL,
  homepage        text,
  feed_url        text,
  org_verified    text,            -- 机构认证主体，个人号为空即拒绝
  license_ref     text,            -- 授权/合作凭证编号
  category_hint   category_slug,
  campus_hint     campus_slug,
  enabled         boolean NOT NULL DEFAULT true,
  fetch_interval  int NOT NULL DEFAULT 30,   -- 分钟
  last_ok_at      timestamptz,
  fail_count      int NOT NULL DEFAULT 0,
  notes           text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT org_required CHECK (type <> 'wechat_org' OR org_verified IS NOT NULL)
);

-- 抓取批次
CREATE TABLE crawl_runs (
  id          bigserial PRIMARY KEY,
  source_id   bigint NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  status      crawl_status NOT NULL DEFAULT 'queued',
  started_at  timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  fetched     int NOT NULL DEFAULT 0,
  inserted    int NOT NULL DEFAULT 0,
  duplicated  int NOT NULL DEFAULT 0,
  error       text
);

-- 原始文档（先落库再解析，保证可回溯、可重放）
CREATE TABLE raw_docs (
  id           bigserial PRIMARY KEY,
  source_id    bigint NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  url          text NOT NULL,
  title        text,
  html         text,
  content_hash text NOT NULL,        -- sha256(正文)
  published_at timestamptz,
  fetched_at   timestamptz NOT NULL DEFAULT now(),
  parse_status text NOT NULL DEFAULT 'pending',  -- pending/ok/failed/ignored
  error        text,
  UNIQUE (url)
);
CREATE INDEX idx_raw_docs_pending ON raw_docs (parse_status, fetched_at);

-- 条目主表
CREATE TABLE items (
  id               bigserial PRIMARY KEY,
  public_id        text NOT NULL UNIQUE,
  kind             item_kind NOT NULL,
  category         category_slug NOT NULL,
  title            text NOT NULL,
  summary          text,
  content_text     text,             -- 仅 L2 授权源入库；L1/L3 为 NULL
  content_access   text NOT NULL DEFAULT 'public'
                   CHECK (content_access IN ('public','licensed','none')),
  evergreen        boolean NOT NULL DEFAULT false,   -- 办事指南
  cover_url        text,
  source_id        bigint REFERENCES sources(id),
  source_name      text,
  source_url       text NOT NULL,
  organizer        text,
  author_org       text,
  campus           campus_slug NOT NULL DEFAULT 'other',
  location_text    text,
  is_online        boolean NOT NULL DEFAULT false,
  start_at         timestamptz,
  end_at           timestamptz,
  all_day          boolean NOT NULL DEFAULT false,
  need_signup      boolean NOT NULL DEFAULT false,
  signup_deadline  timestamptz,
  signup_url       text,
  tags             text[] NOT NULL DEFAULT '{}',
  authority        smallint NOT NULL DEFAULT 50,   -- 0-100，来源权威度
  quality          smallint NOT NULL DEFAULT 50,   -- 0-100，字段完整度
  status           item_status NOT NULL DEFAULT 'published',
  dup_cluster_id   uuid,
  published_at     timestamptz NOT NULL,
  fetched_at       timestamptz NOT NULL DEFAULT now(),
  expires_at       timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  deleted_at       timestamptz
);

CREATE INDEX idx_items_feed      ON items (status, published_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX idx_items_cat       ON items (category, published_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX idx_items_campus    ON items (campus, published_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX idx_items_start     ON items (start_at) WHERE kind = 'activity' AND deleted_at IS NULL;
CREATE INDEX idx_items_deadline  ON items (signup_deadline) WHERE need_signup AND deleted_at IS NULL;
CREATE INDEX idx_items_tags      ON items USING gin (tags);
CREATE INDEX idx_items_title_trgm ON items USING gin (title gin_trgm_ops);
CREATE INDEX idx_items_cluster   ON items (dup_cluster_id);
```

```sql
-- 同一事件的多个来源
CREATE TABLE item_sources (
  item_id      bigint NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  source_id    bigint NOT NULL REFERENCES sources(id),
  url          text NOT NULL,
  title        text,
  published_at timestamptz,
  is_primary   boolean NOT NULL DEFAULT false,
  PRIMARY KEY (item_id, url)
);

-- 标签字典（主题/校区/人群/状态）
CREATE TABLE tags (
  id    bigserial PRIMARY KEY,
  name  text NOT NULL UNIQUE,
  kind  text NOT NULL,          -- topic / campus / audience / status
  alias text[] NOT NULL DEFAULT '{}'
);
CREATE TABLE item_tags (
  item_id bigint NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  tag_id  bigint NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
  PRIMARY KEY (item_id, tag_id)
);

-- 日历事件（可由 item 派生，也支持手工录入的长期安排）
CREATE TABLE events (
  id         bigserial PRIMARY KEY,
  item_id    bigint REFERENCES items(id) ON DELETE CASCADE,
  title      text NOT NULL,
  category   category_slug NOT NULL,
  start_at   timestamptz NOT NULL,
  end_at     timestamptz NOT NULL,
  all_day    boolean NOT NULL DEFAULT false,
  location   text,
  campus     campus_slug NOT NULL DEFAULT 'other',
  organizer  text,
  rrule      text,                    -- 仅手工录入支持重复规则
  status     text NOT NULL DEFAULT 'planned'
);
CREATE INDEX idx_events_window ON events (start_at, end_at);
```

```sql
-- 用户与订阅
CREATE TABLE users (
  id           bigserial PRIMARY KEY,
  openid       text UNIQUE,           -- 微信网页授权
  email        text UNIQUE,
  nickname     text,
  avatar_url   text,
  role         text NOT NULL DEFAULT 'user',   -- user/editor/admin
  created_at   timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz
);

CREATE TABLE subscriptions (
  id          bigserial PRIMARY KEY,
  user_id     bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind        text NOT NULL,          -- keyword / category / source
  keyword     text,
  category    category_slug,
  source_id   bigint REFERENCES sources(id),
  campus      campus_slug,
  channel     text NOT NULL,          -- email / wechat / webpush
  frequency   text NOT NULL DEFAULT 'daily',  -- instant / daily / weekly
  active      boolean NOT NULL DEFAULT true,
  created_at  timestamptz NOT NULL DEFAULT now(),
  last_sent_at timestamptz
);
CREATE UNIQUE INDEX uq_sub ON subscriptions (
  user_id, kind, coalesce(keyword,''), coalesce(category::text,''),
  coalesce(source_id,0), channel
);

CREATE TABLE favorites (
  user_id    bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  item_id    bigint NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, item_id)
);

CREATE TABLE reports (
  id         bigserial PRIMARY KEY,
  item_id    bigint REFERENCES items(id) ON DELETE SET NULL,
  url        text,
  type       text NOT NULL,          -- wrong_info / expired / broken_link / other
  detail     text,
  contact    text,
  status     report_status NOT NULL DEFAULT 'open',
  created_at timestamptz NOT NULL DEFAULT now(),
  handled_by bigint REFERENCES users(id),
  handled_at timestamptz
);
```

```sql
-- 搜索日志（按月分区，支撑评估与零结果分析）
CREATE TABLE search_logs (
  id               bigserial,
  session_id       text NOT NULL,
  user_id          bigint,
  query            text NOT NULL,
  normalized_query text,
  filters          jsonb NOT NULL DEFAULT '{}',
  result_count     int NOT NULL,
  latency_ms       int NOT NULL,
  request_id       text,
  created_at       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE search_clicks (
  id            bigserial PRIMARY KEY,
  search_log_id bigint NOT NULL,
  item_id       bigint NOT NULL,
  position      int NOT NULL,
  dwell_ms      int,
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- 语义向量
CREATE TABLE item_embeddings (
  item_id    bigint PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
  model      text NOT NULL,
  embedding  vector(512) NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_emb_hnsw ON item_embeddings
  USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
```

```sql
-- 后台与审计
CREATE TABLE audit_logs (
  id          bigserial PRIMARY KEY,
  actor_id    bigint REFERENCES users(id),
  action      text NOT NULL,
  target_type text,
  target_id   text,
  payload     jsonb NOT NULL DEFAULT '{}',
  ip          inet,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notify_jobs (
  id              bigserial PRIMARY KEY,
  subscription_id bigint NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
  item_id         bigint REFERENCES items(id) ON DELETE CASCADE,
  channel         text NOT NULL,
  status          text NOT NULL DEFAULT 'pending',  -- pending/sent/failed/skipped
  scheduled_at    timestamptz NOT NULL,
  sent_at         timestamptz,
  error           text
);
CREATE INDEX idx_notify_due ON notify_jobs (status, scheduled_at);
```

### 3.4 索引与查询要点

| 场景 | 方案 |
| --- | --- |
| 首页/分类列表 | `idx_items_feed` / `idx_items_cat` 覆盖 `WHERE status='published' AND deleted_at IS NULL ORDER BY published_at DESC` |
| 日历周视图 | `idx_events_window` + `start_at < week_end AND end_at > week_start` |
| 截止倒计时 | `idx_items_deadline`，只扫未来 7 天 |
| 后台标题搜索 | `gin_trgm_ops` + `similarity()` |
| 去重 blocking | 先按 `category + date(published_at)` 缩小，再算 simhash 汉明距离 |
| 语义召回 | HNSW `ef_search=64`，只取 top 50；条目数 < 5 万时无需分区 |

### 3.5 Meilisearch 索引

```json
{
  "searchableAttributes": ["title", "title_pinyin", "title_initials", "aliases", "tags", "organizer", "location_text", "summary", "source_name"],
  "filterableAttributes": ["category", "kind", "campus", "need_signup", "status", "tags", "published_ts", "start_ts"],
  "sortableAttributes": ["published_ts", "start_ts", "quality", "authority"],
  "rankingRules": ["words", "typo", "proximity", "attribute", "sort", "exactness"],
  "typoTolerance": { "enabled": true, "minWordSizeForTypos": { "oneTypo": 3, "twoTypos": 6 } },
  "pagination": { "maxTotalHits": 1000 },
  "stopWords": ["的", "了", "是", "在", "有", "和", "与", "及"]
}
```

- 文档主键 `public_id`，与 PG 一一对应。
- 同义词（`synonyms`）由 `packages/dict/synonyms.yml` 生成，热更新走后台接口，不重启。
- 索引只存检索所需字段，不存正文全文；`content_text` 仅服务 L2 授权源的详情与向量，不参与 Meili 检索。
- **中文拼音/首字母不是引擎能力**：入库时由 `pypinyin` 生成 `title_pinyin`（全拼、空格分隔）与 `title_initials`（jz）；查询期应用层再生成同样两种候选，并行发起 3 路查询（原串/全拼/首字母），由 RRF 融合。`typoTolerance` 只对拉丁字母有效，中文错别字靠应用层词典 + `pg_trgm` 兜底。

### 3.6 Redis Key 规范

| Key | 类型 | TTL | 用途 |
| --- | --- | --- | --- |
| `q:{sha1(query+filters)}` | string(JSON) | 60s | 搜索结果缓存 |
| `hot:search:{yyyymmdd}` | zset | 7d | 热搜榜 |
| `item:{public_id}` | string(JSON) | 300s | 详情缓存 |
| `rl:{ip}:{route}` | string | 60s | 限流计数 |
| `lock:crawl:{source_id}` | string | 600s | 采集互斥 |
| `dict:version` | string | 永久 | 词典版本号，变更即失效相关缓存 |

---

## 4 关键技术点

### 4.1 采集：白名单 + 可重放

**适配器接口**

```python
class Adapter(Protocol):
    async def list_docs(self, source: Source, cursor: str | None) -> list[RawDocRef]: ...
    async def fetch_doc(self, ref: RawDocRef) -> RawDoc: ...
```

- `rss.py`：优先，覆盖有 RSS/Atom 的官网与合规 RSS 服务。
- `listpage.py`：官网列表页，配置化 CSS 选择器（`title/date/link` 三个字段即可接入），支持分页游标。
- `wechat_org.py`：仅机构认证号，走授权转载或合规接口，**请求头与频控按主体登记**；发现个人号特征（无认证主体、主体为空）直接拒绝入库。
- `manual.py`：后台手工录入，用于临时通知。

**流水线**

```
调度（Beat，按 source.fetch_interval）
  → 分布式锁 lock:crawl:{source_id}
  → list_docs（增量游标：last_seen_url/last_published_at）
  → 逐条 fetch_doc，写 raw_docs（先落库）
  → 解析任务 parse_doc（队列解耦，失败重试 3 次，指数退避）
  → 抽取 → 去重 → 入库 → 触发索引更新 → 失效相关缓存
```

**硬性约束**

- `robots.txt` 检查结果入库；`Disallow` 直接标记 `blocked` 并告警。
- 单域名 ≤ 1 req/s，全局并发 ≤ 16；429/403 自动降频并记录。
- 原始 HTML 归档 90 天，便于回溯"这条信息当时怎么写的"。
- 每个源保留 `fail_count`，连续 5 次失败自动停用并通知运营。

### 4.2 结构化抽取：规则优先，LLM 兜底

**抽取目标**：`kind、category、start_at、end_at、location、campus、organizer、need_signup、signup_deadline、tags、summary`。

1. **规则层**（覆盖约 60%）
   - 时间：正则覆盖"12月5日 19:00""本周五晚七点""即日起至12月10日"，配合 `dateparser` 做相对时间归一。
   - 地点：东大地名词典（教学楼、礼堂、图书馆、体育馆、校区），最长匹配。
   - 校区：地点命中 + 文本关键词（"九龙湖""湖区""牌区"）。
   - 报名：命中"报名/扫码/填写问卷/截止"且存在链接 → `need_signup=true`。
   - 分类：关键词规则 + 来源 `category_hint` 加权。
2. **LLM 层**（规则缺失或置信度 < 0.7）
   - 使用函数调用，输出严格 JSON schema；`temperature=0`；单条上限 4k tokens。
   - 结果经 Pydantic 校验，非法则回退规则结果，不阻塞入库。
   - 缓存键 `sha256(content_hash + prompt_version)`，重跑不重复计费。
   - 成本控制：每天上限 N 次，超出转人工队列。
3. **人工复核**：置信度 < 0.5 或字段冲突（如 `start_at > end_at`）进后台队列，运营 10 秒内可改完。

### 4.3 去重与事件聚合

- **精确去重**：`url` 唯一；同 URL 重复抓取只更新 `fetched_at`。
- **近似去重**：正文 simhash 64 位，汉明距离 ≤ 3 判重；blocking 用 `category + 发布日 ±1 天` 控制比较量。
- **事件聚合**：标题相似度（`rapidfuzz.token_set_ratio` ≥ 85）且 `start_at` 相差 ≤ 2 小时且地点一致 → 同一 `dup_cluster_id`。
- 主记录选择：`authority` 高 → 字段完整度高 → 发布时间早。
- 详情页展示"另有 N 个来源"，点击展开来源列表，全部跳原文。

### 4.4 搜索链路（核心）

```
用户输入
 → 归一化（NFKC、全半角、去 emoji、繁转简可选）
 → 词典最大匹配 + 拼音纠错（rapidfuzz + pypinyin）
 → 同义词扩展（最多 2 个，权重 0.8）
 → 意图识别（找活动 / 找通知 / 办事指南 / 找地点 / 找人）
 → 槽位解析（时间范围、校区、类别、需报名、线上）
 → 并行召回：
      A. Meilisearch 关键词（title^3, summary^1.5, organizer^1, tags^1）
      B.（V1.2）pgvector 语义（bge-small-zh-v1.5，512 维，top 50）——MVP 不启用
 → RRF 融合（k=60，w_key=1.0，w_vec=0.6）
 → 业务排序
 → 高亮（_formatted）+ 分组计数
 → 缓存 60s
```

**排序公式**

```
score = 0.55 * relevance
      + 0.20 * freshness
      + 0.15 * authority
      + 0.10 * completeness

relevance  = RRF 归一化到 0–1
freshness  = exp(-days_since_publish / 30)            # 通知
           = upcoming_boost(start_at)                  # 活动：未来 7 天权重最高
authority  = sources.tier → A 1.0 / B 0.8 / C 0.4
completeness = 有封面 0.2 + 有时间 0.3 + 有地点 0.2 + 有截止 0.15 + 有主办 0.15
```

**Query Understanding 细节**

- 词典条目：`车大→东南大学`、`湖区/九龙湖`、`牌区/四牌楼`、`丁家桥`、`J3-105`、`SRTP`、`大类招生`、`强基`、`吴院`、`网安`、`至善讲堂`。
- 同义词：`讲座↔报告↔论坛↔宣讲`、`奖学金↔助学金↔奖助`、`选课↔退课↔补选`、`校车↔班车`。
- 意图与槽位命中后，自动转成 Meilisearch filter，而不是把"九龙湖"当关键词（避免召回噪音）。
- 纠错只在"结果数 = 0 且编辑距离 ≤ 2"时触发，并显示"您是不是想搜：xxx"。

**性能**

- 关键词召回 P95 ≤ 30ms，语义召回 P95 ≤ 60ms（并行），端到端 P95 ≤ 200ms。
- 结果缓存 60s，热搜词预热；大促/开学季可把热门查询结果预生成到 Redis。

**评估**

- 300 条黄金查询（覆盖 12 类、简称、错别字、时间/校区组合），离线脚本算 `nDCG@10 / MRR / 零结果率`。
- 每次排序或词典变更必须跑评估，`nDCG@10` 下降 > 2% 阻止发布。

### 4.5 语义检索

- 模型：`BAAI/bge-small-zh-v1.5`（512 维，CPU 可跑，单条 < 20ms）；量大后可换 `bge-base` 或 API。
- 只对 `title + summary` 编码，正文不参与（控制噪声与成本）。
- 全量重建：`scripts/embed_all.py`，按 500 条一批，失败重试；增量在 `parse_doc` 成功后入队。
- pgvector 查询：`ORDER BY embedding <=> :q LIMIT 50`，`SET LOCAL hnsw.ef_search = 64`。
- 语义召回只做"补召回"，不单独决定排序，避免"看起来相关但时间地点不对"。

### 4.6 日历与 ICS

- 周视图查询：`GET /api/v1/calendar?from=2026-12-01&to=2026-12-07&campus=`，返回按天分组的事件。
- 事件来源：`events` 表；`item` 派生事件在抽取成功时同步写入，避免运行时 join。
- ICS：`GET /api/v1/calendar.ics?category=lectures`，`VTIMEZONE` 固定 `Asia/Shanghai`，UID 用 `public_id@nicheknow.cn`。
- 时区：数据库 `timestamptz`，ICS 输出本地时间 + TZID；跨时区用户由客户端转换。

### 4.7 订阅与提醒

- 触发：`beat` 每 10 分钟扫描 `notify_jobs(status='pending' AND scheduled_at <= now())`。
- 生成：新条目入库后，匹配 `subscriptions`（关键词命中标题/摘要，或类别/来源匹配），写入 `notify_jobs`。
- 去重：同一 `subscription_id + item_id + channel` 只发一次（唯一索引兜底）。
- 渠道：邮件（阿里云邮件推送）、微信模板消息（服务号，需用户授权）、Web Push（V1.2）。
- 退订：每个邮件带一次性 token 退订链接，点击即 `active=false`，不需要登录。

### 4.8 前端性能与 SEO

- RSC 优先：列表、详情在服务端取数，客户端只 hydrate 交互组件。
- `revalidateTag('items')`：后台发布/下架后调用 `/api/revalidate`，精准失效而不是全站重建。
- 结构化数据：`Event`（活动）、`Article`（通知）、`BreadcrumbList`、`WebSite` + `SearchAction`。
- `sitemap.xml` 分片（每 5 万条一个），`robots.txt` 允许抓取搜索页但禁止抓 `?page>5`。
- 图片：OSS 实时缩放 + WebP/AVIF，`loading="lazy"`，首屏封面 `priority`。

### 4.9 安全

| 面 | 措施 |
| --- | --- |
| 认证 | 微信 OAuth + 邮箱 magic link；JWT access 15min + refresh 30d（httpOnly, SameSite=Lax） |
| 授权 | RBAC：user / editor / admin；后台接口全部 `require_role` |
| 后台 | 独立路径 + TOTP 二次验证 + IP 白名单（可选） |
| 限流 | `rl:{ip}:{route}`，搜索 30 req/min，报料 5 req/min，登录 10 req/min |
| 输入 | Pydantic 强校验；富文本白名单（只允许 `em/strong/a`）；URL scheme 白名单 |
| 输出 | CSP（`default-src 'self'`，图片域名白名单）；`X-Content-Type-Options`；HSTS |
| 上传 | 仅图片，大小 ≤ 5MB，魔数校验，重编码后存 OSS |
| 采集 | 不破解、不绕过登录；遵守 robots；被投诉 48 小时内下架 |
| 审计 | 后台所有写操作入 `audit_logs`，保留 180 天 |
| 依赖 | Dependabot + `pip-audit` + `pnpm audit`，每周一次 |

### 4.10 可观测性

- 指标（Prometheus）：QPS、P50/P95/P99、5xx 率、搜索零结果率、召回耗时分段、队列积压、采集成功率。
- 日志（Loki）：结构化 JSON，字段 `request_id / route / status / latency / user_id`。
- 追踪：OpenTelemetry，采样 10%，慢请求全采。
- 告警：5xx > 1%（5 分钟）、搜索 P95 > 500ms、采集连续失败 > 10 个源、磁盘 > 80%。
- 业务看板：每日新增、分类分布、热搜 Top50、零结果 Top50、点击率。

### 4.11 部署与发布

**compose 服务与资源**

| 服务 | 副本 | 内存限制 | 说明 |
| --- | --- | --- | --- |
| caddy | 1 | 128MB | TLS、反代、静态缓存 |
| web | 1 | 512MB | Next.js standalone |
| api | 2 | 512MB | uvicorn workers=2 |
| worker | 1 | 1GB | 采集 + 抽取 + 嵌入 |
| beat | 1 | 128MB | 定时任务 |
| postgres | 1 | 1.5GB | shared_buffers 512MB |
| redis | 1 | 256MB | maxmemory 256mb, allkeys-lru |
| meilisearch | 1 | 1GB | 索引常驻内存 |

**CI/CD**

1. PR：`ruff + mypy + pytest`、`eslint + tsc + vitest`、Conventional Commits 校验。
2. main：构建镜像（多阶段、非 root）、Trivy 扫描、推送 registry。
3. 部署：SSH 执行 `alembic upgrade head` → `compose up -d` → 健康检查 `/healthz` → 失败回滚上一镜像 tag。
4. 数据库迁移：向前兼容（先加列后删列），禁止在高峰发布。

**备份与恢复**

- 每日 `pg_dump -Fc` + OSS，保留 30 天；每月演练一次恢复。
- Meilisearch 索引可由 PG 重建，不作为备份对象。

### 4.12 成本估算（MVP，月）

> 对齐 PRD v1.1：云服务器按 4C8G 计；LLM 首月含历史灌库与抽检，按 ¥300–500 预估，稳态 ¥150–250；MVP 不启向量，省去推理节点。

| 项 | 规格 | 费用 |
| --- | --- | --- |
| 云服务器 | 4C8G / 100GB SSD | ¥200 |
| 对象存储 + CDN | 50GB + 100GB 流量 | ¥30 |
| 域名 | .cn | ¥8 |
| 邮件推送 | 1 万封 | ¥10 |
| LLM 抽取 | 首月 300–500，稳态 150–250 | ¥200 |
| 监控/备份 | 自建 + OSS | ¥20 |
| **合计** | | **首月 ≈ ¥470，稳态 ≈ ¥330** |

### 4.13 技术风险与备选

| 风险 | 影响 | 备选 |
| --- | --- | --- |
| Meilisearch 中文分词不理想 | 召回差 | 换 OpenSearch + IK 分词（接口层已抽象，切换成本 2 天） |
| pgvector 规模上限 | 召回变慢 | 条目 > 50 万时迁 Qdrant/Milvus |
| 机构公众号接口受限 | 内容断供 | 官网 + RSS 优先；人工补录；与号主签授权 |
| LLM 抽取成本超预算 | 成本 | 规则覆盖率提到 80%；小模型本地推理 |
| 单机故障 | 全站不可用 | 每日备份 + 30 分钟冷备重启；V1.2 上双机 |
| Next.js ISR 缓存不一致 | 内容延迟 | 发布后主动 revalidate + 详情页 300s 兜底 |

---

## 附录 A 环境变量清单

| 变量 | 示例 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+asyncpg://...` | 主库 |
| `REDIS_URL` | `redis://redis:6379/0` | 缓存/队列 |
| `MEILI_URL` / `MEILI_KEY` | `http://meilisearch:7700` | 搜索 |
| `OSS_ENDPOINT` / `OSS_BUCKET` | — | 图片 |
| `JWT_SECRET` | 32 字节随机 | 令牌签名 |
| `WECHAT_APP_ID` / `SECRET` | — | 网页授权 |
| `LLM_API_KEY` / `LLM_MODEL` | — | 抽取 |
| `SMTP_*` | — | 邮件 |
| `SENTRY_DSN` | — | 异常 |
| `FEATURE_SEMANTIC` | `true` | 语义召回开关，可一键关闭 |

## 附录 B 与 PRD 的对应关系

| PRD 章节 | 本文档 |
| --- | --- |
| 3 功能需求 | 2.2/2.3 路由与接口划分 |
| 4 搜索专项 | 4.4/4.5 搜索链路与语义召回 |
| 5 版本规划 | 4.11 部署、4.12 成本 |
| 7 技术栈建议 | 1 全章 |
| 8 非功能性需求 | 4.8/4.9/4.10 |
| 9 数据模型与接口 | 3 全章 |
