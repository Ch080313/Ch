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
│  │  ├─ app/               layout / page / search / category/[slug] / item/[id] / calendar / about
│  │  ├─ components/        site-header、site-footer、search-box、item-card、highlight
│  │  ├─ lib/api.ts         统一取数：优先真实 API，1.2s 超时后回落 mock
│  │  └─ app/globals.css    设计系统（色板、排版、组件、响应式）
│  └─ api/                  FastAPI 后端
│     ├─ app/routers/       /v1/categories、/v1/items、/v1/search、/v1/recent、/v1/calendar
│     ├─ app/db/            schema.sql、参数化 SQL、仓库层、种子数据、Alembic 迁移
│     ├─ app/ingest/        采集：合规策略 → 解析 → 分类 → 去重 → 入库
│     ├─ app/worker.py      采集 worker（run_once / run_forever）
│     ├─ app/services/      检索打分与过滤（骨架期实现）
│     ├─ tools/             verify_db.py、verify_ingest.py（离线自检，不需要装依赖）
│     ├─ migrations/        Alembic：0002_init 复用 schema.sql
│     └─ app/mock.py        14 条演示数据，与前端共用同一套字段
├─ packages/shared/         类型、分类枚举、演示数据（前后端单一事实源）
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
| GET | `/v1/search?q=&category=&campus=&need_signup=&page=` | 关键词检索，返回 `highlight.title/summary`、`terms`（高亮词）与 `suggestion`（零结果兜底） |
| GET | `/v1/suggest?q=&limit=` | 搜索下拉建议，返回 `suggestions[{text,kind,count}]`；`q` 为空时给热词 |

字段命名：后端 snake_case（`page_size`、`need_signup`、`published_at`），前端在 `packages/shared` 中映射为 camelCase，两边共用同一份 `Item` 类型。

测试（需先装依赖）：`cd apps/api && python -m pytest -q`。

## 6. 数据层与采集（已实现，可离线自检）

这一层刻意不依赖 ORM：表结构写在 `apps/api/app/db/schema.sql`，查询用参数化 SQL（`app/db/sql.py`），
因此**没有 SQLAlchemy / 数据库 / 网络也能用标准库 sqlite3 真跑一遍**。

```powershell
cd apps/api
$env:PYTHONIOENCODING = 'utf-8'
python tools\verify_db.py          # 建表 + 种子 + 外键 + 浏览/搜索/分页/日历，29 项断言
python tools\verify_ingest.py      # 合规拒绝 + 解析 + 分类 + 去重 + CLI 与 worker 端到端，41 项断言
python tools\verify_search.py      # 黄金集 + 同义词/错别字 + 拼音 + 下拉建议，96 项断言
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
3. 搜索替换为 Meilisearch + pgvector，补齐东大词典与同义词表，跑 300 条黄金集评估。
4. 日历订阅（ICS）、收藏、订阅提醒、举报下架后台。
5. 校徽等 VI 素材按授权文件替换 `preview` 与 `site-header` 中的占位标识。
