# AGENT.md — 泥车知道（nicheknow.cn）AI 协作说明

> 这是给 AI 编码代理的**入口文件**。每次进入本仓库，先读本文件，再按需读 `泥车知道-PRD-v1.0.md`（需求）与 `TECH_DESIGN.md`（实现）。三者的关系：**PRD 定义做什么，TECH_DESIGN 定义怎么做，本文件定义不能违反什么、从哪下手、怎么验证**。
>
> 冲突处理顺序：`AGENT.md` 硬约束 > `PRD` > `TECH_DESIGN` > 代码现状。发现事实性冲突，不要自行取一边，先改文档再改代码，并在回复里说明。

---

## 1. 项目是什么

**泥车知道**（nicheknow.cn）是东南大学的校园信息聚合站：把散落在机构公众号、学校/学院官网、教务处与学工系统里的**活动**与**通知**收拢到一个站点，核心卖点是"懂东大的关键词搜索"。

- 信息结构参考 `pkuknow.cn`（北大知道）：12 个分类、活动日历、需报名标记、来源标注。
- 品牌："泥车"取自东大昵称"车大"的谐音梗；域名 `nicheknow.cn` = niche + know。
- 目标用户：东大在校生（本科生为主）、研究生、教职工、校友。
- 阶段：**MVP 尚未开工**，当前仓库只有 PRD、TECH_DESIGN 与文档构建脚本。

## 2. 十条硬约束（改代码前逐条对照）

1. **分类固定 12 个，不多不少**：活动 5（`arts` 文体 / `recruitment` 社团 / `lectures` 讲座 / `skills` 学习 / `careers` 就业）+ 通知 7（`campus` 校园 / `research` 科研 / `departments` 院系 / `life` 生活 / `academics` 学业 / `scholarships` 奖学金 / `services` 服务）。**没有留学（exchange）**，不要"顺手补回"。新增分类必须走 PRD 变更。
2. **只接入机构认证号与官网**：学校/学院/部处/学生组织的认证公众号、官网栏目、人工录入。**禁止**采集个人公众号、个人号文章、朋友圈、群聊内容；来源清单必须可审计（白名单配置 `sources` 表，`org_required = true`）。
3. **内容按三级授权落地**（PRD 2.3）：`content_access ∈ {public, licensed, none}` 对应 L1/L2/L3。L1 只存标题、摘要（≤200 字）、封面、原文链接；L2 才允许正文入库并可建向量；L3 官网正文只用于生成摘要与片段索引，**不落全文**。图片注明来源；侵权投诉 48 小时内下架。
4. **品牌露出**：右上角固定"泥车知道"字标，左上角校徽 + "东南大学"；两者不得互相替代。移动端保留校徽 + 字标。
5. **配色只用 VI 色板**：深绿 `#0B5D3B`（主）、`#127A4B`（辅助）、`#E7F1EA`（浅底）、校徽金 `#E8B23A`（强调）、`#FAFBF7`（页面底）。不要引入第三个主色系。
6. **校徽**：只用学校官方 VI 文件，不改色、不拉伸、不加特效，四周留白 ≥ 0.5 倍直径，最小 24px。校徽/校名使用**已确认（2026-12）获得书面授权**，授权文件归档在 `docs/legal/`，改动品牌露出前先看该文件。
7. **非官方声明**必须在页脚常驻；学校要求时 24 小时内可下线校徽或调整露出。
8. **搜索是核心能力**，不是附属功能：任何"只搜标题"的退化实现都算未完成需求。检索覆盖标题、摘要、L2 正文、标签、主办方、地点，并支持纠错/拼音/同义词/筛选组合。**拼音与首字母必须靠索引期派生字段**（`title_pinyin`、`title_initials`）与应用层候选生成，不能假定 Meilisearch 自带中文拼音或纠错能力。
9. **数据可追溯**：每条 `items` 必须能回溯到 `raw_docs` 与 `sources`；`item_sources` 保留多来源映射，删除走软删（`deleted_at`），不做物理删除。
10. **中文优先**：所有用户可见文案中文；日期时区 `Asia/Shanghai`；存储用 `timestamptz`（UTC），展示层转换。

## 3. 目录结构（目标态，与 TECH_DESIGN 一致）

```text
nicheknow/
├── AGENT.md                  # 本文件
├── 泥车知道-PRD-v1.0.md      # 需求（唯一需求源）
├── TECH_DESIGN.md            # 技术设计（唯一实现源）
├── apps/
│   ├── web/                  # Next.js 15 App Router
│   │   ├── app/              # 路由：/ /search /category/[slug] /item/[id] /calendar /about
│   │   ├── components/       # ui（shadcn 派生）/ layout / search / item / calendar
│   │   └── lib/              # api client、seo、format、analytics
│   ├── api/                  # FastAPI
│   │   └── app/
│   │       ├── api/v1/       # search items categories calendar subscriptions favorites reports admin
│   │       ├── services/     # search/ ingest/ notify/
│   │       ├── models/       # SQLAlchemy 2.0
│   │       └── core/         # config, db, security, logging
│   └── worker/               # 采集循环：crawl / extract / index / notify（MVP 不用 Celery）
├── packages/
│   ├── ui/                   # 共享组件与 design tokens
│   ├── shared/               # 类型、常量、枚举（前后端同源）
│   └── dict/                 # 东大词典、同义词表、停用词、简称映射
├── infra/                    # docker-compose.yml、Caddyfile、迁移与备份脚本
├── scripts/                  # eval_search.py、seed.py、reindex.py
└── docs/                     # adr/、legal/、runbook/
```

**边界纪律**：前端不直接连数据库/Meilisearch；所有检索经 `apps/api` 的 `/v1/search`；枚举与分类常量只放 `packages/shared`，后端从同一份生成，禁止双写。

## 4. 常用命令（当前机器：无 pnpm/uv/网络；已在下方标注哪些真跑过）

```bash
# 依赖
pnpm install                       # 未验证（无网络）
pip install -r apps/api/requirements.txt   # 未验证（无网络）

# 本地起服务
pnpm --filter @nicheknow/web dev   # 未验证
uvicorn app.main:app --reload --port 8000   # 需先装依赖；未验证

# 数据库（sqlite 起步）
$env:DATABASE_URL="sqlite+aiosqlite:///./dev.db"
python -m app.db.seed              # 已实现；未在有依赖的环境跑过
alembic upgrade head               # 已实现；未验证

# 采集
python -m app.ingest.run --fixture --db dev.db   # 已验证（verify_ingest.py 内端到端）
python -m app.worker --db dev.db --once          # 已验证

# 离线自检（不需要任何第三方依赖，改数据层/采集/搜索/个人向接口/日历后必跑）
python apps/api/tools/verify_db.py        # 30 项
python apps/api/tools/verify_ingest.py    # 41 项
python apps/api/tools/verify_search.py    # 107 项（含排序）
python apps/api/tools/verify_user.py      # 31 项（匿名身份 + 收藏/订阅/举报 + 内存回落）
python apps/api/tools/verify_calendar.py  # 94 项（ICS 转义/折叠/时区 + 日历 SQL + 提醒去重 + notifications 表）
python apps/api/tools/verify_vi.py        # 30 项（校徽组件 / 图标 / PWA 清单 / 品牌色）
python apps/api/tools/verify_rss.py       # 34 项（RSS 2.0 / Atom 1.0 结构与转义）
python apps/api/tools/verify_seo.py       # 45 项（sitemap / robots / JSON-LD）
python apps/api/tools/verify_admin.py     # 57 项（管理口令四态 / 反馈状态机 / 审计 / 后台 SQL）
python apps/api/tools/verify_guide.py     # 62 项（切行/打分/过滤/摘要/校验/种子/SQL/路由与页面）
python apps/api/tools/verify_appeal.py    # 61 项（理由校验 / 可申诉状态 / 恢复目标 / 状态机 / 部分唯一索引 / 路由）
python apps/api/tools/verify_health.py    # 78 项（分级阈值 / 状态判定 / 打分 / SQL 真执行 / 采集回写 / 接线）
python apps/api/tools/verify_runs.py     # 39 项（三态判定 / ID 幂等 / 24h 窗口 / sqlite 落库 / 内存回落 / 接线）
python apps/api/tools/verify_related.py   # 54 项（打分 / 理由 / 排序 / 三向推荐 / 回落 / 接线）
python apps/api/tools/verify_schedule.py  # 35 项（unit 键值 / batch 覆盖 / 部分失败退出码 / 文档）
python apps/api/tools/verify_escalation.py   # 51 项（时限四档 / 幂等 id / 审计 / 内存回落 / 接线）
python apps/api/tools/verify_adapter.py      # 41 项（双来源夹具解析 / 日期推断 / 策略过滤 / 入库链路；--live 联网 45 项）
python apps/api/tools/run_verifies.py     # 一次跑完上面全部（每个脚本独立子进程）
python nicheknow/tools/check_preview_ics.py  # 静态预览的 .ics 生成（需要 node）

# 质量（未验证）
uv run ruff check . && uv run pytest -q
pnpm lint && pnpm typecheck
```

## 5. 技术栈（锁版本，不要擅自替换）

| 层 | 选型 | 约束 |
|---|---|---|
| 前端 | Next.js 15（App Router, RSC）、React 19、TypeScript 5.6 strict | 不引入 Redux/MobX；状态用 URL（nuqs）+ RSC；样式 Tailwind 4 + shadcn/Radix |
| 后端 | FastAPI、SQLAlchemy 2.0 async、asyncpg、Alembic、Pydantic v2 | 全异步；禁止同步 DB 调用混进请求路径 |
| 搜索 | Meilisearch 1.10（MVP）+ pgvector 0.8（V1.2） | 不用 Elasticsearch/OpenSearch；Meili 只存检索所需字段；MVP 不部署向量 |
| 语义 | bge-small-zh-v1.5（512 维）、HNSW（m=16, ef_construction=64） | **V1.2 才启用**；走 API 或独立节点，不在 4C8G 应用机本地推理 |
| 数据 | PostgreSQL 16（pg_trgm）、Redis 7.4 | Redis 只做缓存/限流，不做持久主存、MVP 不做 broker |
| 任务 | APScheduler / systemd timer + worker 循环（MVP）；Celery 5.4（日增 > 5 万条再引入） | 采集与索引任务必须幂等、可重放；Redis 只做缓存/限流 |
| 部署 | Docker Compose（8 容器）、Caddy、阿里云 | 单机起步，先不加 K8s |

**禁止清单**：Prisma、MongoDB、Elasticsearch、Redux、jQuery、运行时 `any`、把密钥写进代码、在 `apps/web` 里直连数据库。

## 6. 数据模型要点

- 枚举：`item_kind`（event/notice）、`category_slug`（12 个，见 §2）、`item_status`（draft/published/expired/removed）、`source_tier`（A 官方/B 校级机构/C 学生组织）、`source_type`（website/wechat_org/rss/manual）、`campus_slug`（sipailou/jiulonghu/dingjiaqiao/wuxi/suzhou/online/other）。
- `sources.org_required`：`wechat_org` 类型必须为 true，DB 层 CHECK 兜底，防个人号混入。
- `raw_docs` 保留 30 天用于重放与追溯；`items` 只存结构化结果 + 摘要。
- `search_logs` 按月分区，`search_clicks` 记点击位次；`item_embeddings` 与 `items` 同步更新。
- 软删除：`deleted_at`；管理端"删除"= 软删 + 从 Meili 移除文档。
- 所有表带 `created_at/updated_at`，时间统一 `timestamptz`。

## 7. 搜索实现约定

处理链（顺序固定）：

```text
归一化(全半角/繁简/去噪) → 东大词典与简称 → 拼音/首字母候选 + 错别字纠错 → 同义词扩展
→ 意图与槽位(分类/校区/时间/是否报名) → 三路词法召回(原串/全拼/首字母, Meili) ∥ 向量召回(pgvector, V1.2)
→ RRF 融合(k=60, w_key=1.0, w_vec=0.6) → 应用层精排(Top 200 → Top 20) → 高亮 → 缓存 60s
```

- 排序分：`score = 0.55*相关性 + 0.20*时效 + 0.15*权威度 + 0.10*字段完整度`，权重改动必须过黄金集。
- Meili 索引字段：`title/summary/body/tags/organizer/venue/category`；`filterable`：`category, campus, kind, need_signup, starts_at`；`sortable`：`starts_at, published_at, authority`。
- 黄金集：`data/golden_queries.jsonl` 300 条（头部 40%/腰部 40%/长尾 20%），标注 0–3 相关性；**首轮门槛 nDCG@10 ≥ 0.55，V1.1 达 0.75**；`Recall@20 ≥ 0.90`；零结果率内测 ≤ 8%、上线 3 个月 ≤ 5%；新增 Top200 高频查询覆盖率 ≥ 90%；**nDCG 较基线下降 > 2% 阻止发布**。
- 快路径端到端 P95 ≤ 300ms（引擎 ≤ 150ms），慢路径 P95 ≤ 2s 且异步返回；任一路超时降级为纯关键词召回并提示"已切换为基础检索"，不返回 5xx。
- 词典与同义词只改 `packages/dict/`，改完跑评估脚本并附前后指标。

## 8. 采集约定

- 白名单：`sources` 表 + `infra/allowlist.yaml` 双份，代码以 DB 为准，启动时校验一致性。
- 频率：机构公众号 15–30 分钟；官网 60 分钟；遵守 robots 与频控，UA 标标识与联系方式。
- 单源失败不影响其他源；连续失败 3 次进 `source_health` 告警，不自动删源。
- 抽取：规则（正则/模板）优先，LLM 只在规则低置信时兜底；LLM 输出必须过 schema 校验，成本上限与缓存 key 见 TECH_DESIGN。
- 去重：标题 simhash + 时间地点比对；同活动多源合并为事件，保留 `item_sources`。
- 新增源必须先在 `docs/sources/<name>.md` 记录：主体性质（机构/个人）、授权依据、抓取方式、字段映射、抽样 20 条验收结果。

## 9. 代码与协作约定

- Python：ruff + black 语义、行宽 100、全量 type hints、公共函数 docstring 中文；禁止裸 `except:`。
- TS：strict、`noUncheckedIndexedAccess`、禁止 `any`（必要时 `unknown` + 收窄）；组件默认 Server Component，交互才 `"use client"`。
- 命名：DB snake_case、API JSON snake_case、TS 内部 camelCase、URL kebab-case。
- 提交：Conventional Commits（`feat(search): ...`），一个 PR 只做一件事，> 400 行需拆分说明。
- 每个 PR 必须：过 lint/typecheck/test；涉及搜索的附黄金集前后指标；涉及 UI 的附截图；涉及采集的附 20 条抽样。
- 决策记录：架构级选择写 `docs/adr/NNNN-title.md`（背景/选项/结论/代价），不要只留在聊天里。

## 10. 容易踩的坑

1. **Meilisearch 默认 `maxTotalHits = 1000`**，分页到 1000 之后要改配置或改用游标，别在前端"加载更多"里死循环。
2. **中文分词**：Meili 对中文按字切分效果一般，关键词召回要配 `packages/dict` 的自定义词典与同义词，别指望默认分词。
3. **日期歧义**："周三""下周五""10.25"必须做相对时间解析并以 `Asia/Shanghai` 落地；跨年、跨学期要测。
4. **重复活动**：同一讲座被学院号与校级号同时发，去重失败会污染首页与日历；simhash 阈值调整必须回归黄金集与抽样。
5. **校徽资源**：不要从第三方站点下载 logo；只用 `docs/legal/` 归档的官方文件。
6. **全文检索与版权**：未经授权的正文不得写入 `body` 字段，宁可不召回也不能整段转载。
7. **时区**：DB 存 UTC，展示与"今天/本周"判断用东八区；服务器时区不要假设。
8. **缓存**：搜索缓存 key 必须含筛选条件与分页，否则会出现"翻页串结果"。

## 11. 当前状态与下一步

- **第 116 步，我的页收藏搜索（已完成）**：`app/mine/page.tsx` 的 `keyword`/`visibleFavorites`（标题/分类/校区本地过滤）、分组与导出按可见条目重算、空态区分“没收藏”与“没搜到”；`verify_user.py` 100 项。

- 第 107 步：条目收藏上限（100 条，配置化 + 写库裁剪 + 内存同语义），`verify_user` 52 项。
- 第 28 步：首页「本周」条（复用 `/v1/stats`，7 天窗口；演示回落带标识；预览同款）。
- 第 29 步：条目详情「来源」回链 `/sources/[id]`（Item.source_id，缺列安全回落）。
- 第 30 步：预览指南区按校区筛（动态 chip + 线上不受限 + 关键词叠加），并修正 section 嵌套。
- 第 31 步：官网适配器扩到 5 个来源（新增信息学院 `seu_radio`、土木学院 `seu_civil`，标题取更长的一个）。
- 第 32 步：零结果兜底（热词 / 可能相关的指南 / 分类），并补上预览页缺失的 `escapeHtml`。
- 第 33 步：公开来源页显示最近一次采集（crawl_runs 相关子查询 → 「12-04 06:10 · 入库 3 条」）。
- 第 34 步：演示模式下来源页也有「最近采集」（`run_repo.latest_by_source()` 供种子行使用，不伪造 `last_ok_at`）。
- 第 35 步：办事材料清单可勾选（`guide-checklist.tsx`，只存 localStorage）。
- 第 36 步：预览页指南可展开（材料勾选 + 步骤），与 Next 应用共用 `nk:guide:{slug}` 键。
- 第 37 步：来源详情页列出最近 5 次采集（公开接口 `/v1/sources/{id}/runs`，不暴露 error 原文）。
- 第 38 步：搜索时间窗 `since_days`（1–90）+ 首页本周数字可点，搜索页时间 chips。
- 第 39 步：预览页「本周」数字可点（新增 / 即将开始，与 Next 同一判定，可与分类/关键词叠加）。
- 第 40 步：采集退避（`--max-failures` 默认 3，`--force` 重开；全跳过时退出码 1）。
- 第 41 步：指南常见问题（`FAQ_RAW` + `guides.faq` 列 + `faq_of()` 解析 + FAQPage 结构化数据；verify_guide 107 项）。
- 第 42 步：分类页「本周 +N」角标（`category_counts(since)` 同查询出 `fresh`；`getCategoryCards()` + `.cat-fresh`；verify_db 34 项）。
- 第 43 步：首页分类卡显示本周数（`getCategoryCards()` 替换只读 mock 的 `getCategoryCounts()`；verify_stats 56 项）。
- 第 44 步：搜索页筛选摘要（`activeFilters` 逐项移除 + 清空保留关键词；verify_search 144 项）。
- 第 45 步：首页「常用办事指南」条（4 张卡片 → `/guides/{slug}`；verify_stats 60 项）。
- 第 46 步：指南列表「最快办结」排序（`duration_minutes()` 估时 + `sort_guides()`；verify_guide 119 项）。
- 第 47 步：条目详情「同校区还有什么」（`related.nearby()` + `/v1/items/{id}/nearby`；verify_related 64 项）。
- 第 48 步：空查询的搜索页导向（常搜词 + 最近搜索 `nk:recent` + 分类入口；verify_search 152 项）。
- 第 49 步：首页「数据更新于」（`stats.last_ingest` 取已发布条目最新时间；verify_stats 64 项）。
- 第 50 步：指南详情「同一部门的其他指南」（同部门 +6 / 同类目 +3 / 同校区 +1，`GET /v1/guides/{slug}/siblings`；verify_guide 129 项）。
- 第 51 步：预览页指南详情补「同一部门的其他指南」（`siblingGuides`，与后端同权重；verify_guide 132 项）。
- 第 52 步：适配器新增计算机学院 `seu_cs`（丢弃轮播卡片、孤立数字不算日期、详情页补全被截断的标题；verify_adapter 69 项）。
下一步对应的候选（未开始）：官网适配器覆盖更多院系、订阅邮件（需成本，暂缓）。
- 第 18 步已完成：公开来源页 `/sources` + `GET /v1/sources`（14 来源，状态与后台同源）。

- 已完成：PRD v1.0（12 章 + 2 附录）、TECH_DESIGN.md、AGENT.md、DOCX 生成脚本 `build_prd_docx.py`。
- 已完成（第 1 步，数据层）：`nicheknow/apps/api/app/db/` —— `schema.sql`（10 表，含 `notifications`）、`sql.py`（参数化查询）、`repo.py`（DB 优先 + 演示数据回落）、`seed_data.py`（12 类 / 13 来源 / 14 条目 / 7 场次）、`seed_rows.py`、`seed.py`、Alembic `0002_init`；路由已切到仓库层，`DATABASE_URL` 留空即离线模式。
- 已完成（第 2 步，采集闭环）：`nicheknow/apps/api/app/ingest/` —— `policy.py`（个人号/社交平台硬拒、摘要 200 字）、`normalize.py`（HTML→文本、h1/h2 标题、中文日期、校区/地点/主办）、`categorize.py`（12 类关键词规则）、`dedup.py`（标题归一 + SimHash）、`pipeline.py`、`run.py`、`fixtures.py`；`app/worker.py` 提供 `run_once/run_forever`。
- 离线自检（本机无需安装任何依赖、无需网络）：`verify_db`（30 项）、`verify_ingest`（41 项）、`verify_search`（96 项）、`verify_user`（31 项）、`verify_calendar`（94 项）、`verify_vi`（30 项）全过；因无网络，`pnpm install` / `pip install` / `next build` / `pytest` 均未执行过，涉及这些的命令视为**未验证**。
- 已完成（第 3 步，搜索内核，纯 Python 可离线验证）：`nicheknow/apps/api/app/search/` —— 查询理解、BM25、向量替身、RRF、精排、建议词；`tools/verify_search.py` 75 项全过。生产环境替换点为 Meili 索引 + `title_pinyin/title_initials` 派生字段。
- 已完成（第 4 步，搜索建议 + 拼音/纠错）：`/v1/suggest`（热词/分类/校区/词条/标题五类 kind，前缀 > 包含 > 模糊）、`app/search/pinyin.py`（词表级全拼 `jiangzuo`、首字母 `jz`、拼错 `jiangzhuo`、错别字 `九聋湖→九龙湖`；生产换 pypinyin）、前端 combobox（`components/search-box.tsx`）与静态预览同步；`tools/verify_search.py` 96 项全过。
- 已完成（第 4 步，个人向：收藏 / 订阅 / 举报）：`app/routers/me.py` + `app/db/user_sql.py` / `user_memory.py` / `user_repo.py` + `app/core/identity.py`（`X-Client-Id` 匿名身份，`user_id = sha1(client_id)[:16]`，不写 cookie、不采指纹）；前端 `lib/client-id.ts`、`lib/me.ts`、`components/favorite-button.tsx`、`components/subscribe-button.tsx`、`components/report-form.tsx` 与 `/mine`、`/report` 页；`tools/verify_user.py` 31 项全过。
- 已推送：`https://github.com/Ch080313/Ch`（最新 `40f6444`，101 个文件；`cc9449a` 合并初始化 README、`810c2f5` 拼音、`40f6444` 收藏/订阅/举报）。本机 DNS 污染 + `github.com:443` 被 RST，推送走 `push_github.py` 的 Git Data API（`api.github.com` 可用；个别文件 base64 会 400，已做 utf8/base64 双编码回退）。
- 已完成（第 5 步，VI 与品牌）：`components/school-mark.tsx`（`NEXT_PUBLIC_SEU_MARK` 一键换成授权校徽，`onError` 回退字母占位）、`app/icon.svg`（站点图标）、`app/manifest.ts`（PWA 主题色 `#0B5D3B`）、`globals.css` 色板别名收敛到 `:root`、`assets/vi/README.md`（素材规格、替换步骤、合规边界）。
- 已完成（第 6 步，ICS 日历 + 订阅提醒）：`app/services/ics.py`（RFC 5545：75 字节折叠、`TZID=Asia/Shanghai`、`\,`/`\;`/`\n` 转义、`UID={event_id}@nicheknow.cn`）、`app/services/reminder.py`（24h 窗口 + 分类/校区/关键词匹配 + 去重）、`app/routers/feeds.py`（`/v1/calendar.ics`、`/v1/items/{id}.ics`、`/v1/me/feed.ics`）、`/v1/me/notifications*`、`app/notify.py` CLI、`notifications` 表 + 迁移 `0004_notifications`；前端详情页「加入日历」、日历页两个导出按钮、「我的 → 提醒」；`tools/verify_calendar.py` 94 项全过。
- 已完成（第 7 步，RSS / Atom 订阅源）：`app/services/rss.py`（手写 RSS 2.0 + Atom 1.0：`xml()/attr()/cdata()` 三层转义、清 XML 1.0 非法控制字符、RFC 822 / ISO 8601 时间、空结果返 200 空 channel）、`app/routers/feeds.py` 增 `/v1/feeds/rss.xml` 与 `/v1/feeds/atom.xml`（支持 `category`/`campus`/`q` 过滤，默认 20 条上限 50）、前端页脚「RSS 订阅 / Atom 订阅」+ `layout.tsx` 的 `alternates.types` 自动发现；`tools/verify_rss.py` 34 项全过。
- 已完成（第 8 步，SEO）：`app/services/seo.py`（sitemap 生成：4 静态页 + 12 分类 + 已发布条目，`lastmod` 收敛到天、脏日期回落今天；`build_robots()` 屏蔽 `/v1/me`/`/mine`/`/report`/`/admin`）、`app/routers/seo.py`（`/v1/sitemap.xml`、`/v1/robots.txt`）、Web 侧 `next.config.ts` rewrite 根路径、详情页 JSON-LD（`Event`/`Article` + canonical + OpenGraph，`<` 转 `\u003c` 防提前闭合）、`tools/verify_seo.py` 45 项全过。
- 未开始：Meilisearch 真实索引（用户明确暂不接，避免服务器成本）、邮件/微信推送渠道、官网适配器。
- 已完成（第 9 步，举报处理后台）：`app/services/moderation.py`（纯函数状态机 + 口令判定：`open → handled|rejected`、条目 `draft|published → hidden → removed` 单向收紧、`removed` 终态、审计 id 由 `sha1(actor|target_type|target_id|action|created_at)` 派生可重放）、`app/core/admin.py`（`X-Admin-Token` + `hmac.compare_digest`，未配 `ADMIN_TOKEN` 整组 503）、`app/db/moderation_sql.py` + `moderation_repo.py`（DB / 内存双实现，`UPDATE ... WHERE status = :from_status` 防并发）、`app/routers/admin.py`（`/v1/admin/reports`、`/reports/{id}/resolve`、`/audit`、`/stats`）、`audit_logs` 表 + `0005_audit` 迁移、前端 `/admin`（口令门 + 待处理/已处理/已驳回筛选 + 三动作 + 审计表）；`tools/verify_admin.py` 57 项全过。
- 已完成（第 10 步，办事指南）：`guides` 表（第 12 张表）+ 种子 10 条 + 迁移 `0006_guides`、`app/services/guide.py`（七档打分：标题 6 / 前缀 2 / 关键词 4 / 部门 2 / 材料 2 / 步骤 1 / 地点 1；`summary` 拼「时长 · 费用 ｜ 地点」；`validate` 校验必填与步骤数，`split_lines` 兼容换行文本与已切好的列表）、`app/db/guide_sql.py` + `guide_repo.py`（只出 `published`）、`app/routers/guides.py`（`/v1/guides`、`/v1/guides/{slug}`）、前端 `/guides` 与 `/guides/[slug]`（步骤时间线 + 材料清单 + 办理信息网格）、预览页「指南」区块；`tools/verify_guide.py` 62 项全过。**注意**：指南内容为演示样例，页面已标注「以官方公告为准」。
- 已完成（第 11 步，申诉流程）：`app/services/appeal.py`（纯函数：只有 `hidden`/`removed` 可申诉、`pending → accepted|rejected` 单向、按审计回滚到「被处理前的状态」、理由 10–500 字、`app-` + `sha1(...)[:12]` 可重放 id）、`app/db/appeal_sql.py` + `appeal_repo.py`（部分唯一索引 `idx_appeals_open` 保证同条目同用户仅一条 pending，DB / 内存双实现）、`appeals` 表（第 13 张表）+ 迁移 `0007_appeals`（同时放开 `audit_logs.target_type` 到 `report|item|appeal`）、`app/routers/me.py`（`/v1/me/appeals`）、`app/routers/admin.py`（`/v1/admin/appeals`、`/appeals/{id}/resolve`、`/appeals/stats`）、前端 `/mine` 申诉 tab（表单 + 记录）与 `/admin` 申诉复核区块；`tools/verify_appeal.py` 61 项全过。
- 已完成（第 12 步，来源健康度）：`app/services/health.py`（纯函数：A/B/C 级分别 3/7/14 天无成功即 stale，连续失败 3 次 failing、5 次自动暂停）、`app/db/health_sql.py` + `health_repo.py`（`TOUCH_SUCCESS` 清零失败、`TOUCH_FAILURE` 累加并在阈值处停用，DB / 内存双实现）、`sources` 表新增 `last_ok_at/last_tried_at/last_error/consecutive_failures/last_item_count`（迁移 `0008_source_health`）、采集 CLI 每轮回写（整批被拒才算失败）、`/v1/admin/sources` + `/stats` + `/{id}/active`、`/admin` 页面「来源健康度」表格；`tools/verify_health.py` 78 项全过。
- 已完成（第 13 步，相关推荐）：`app/services/related.py`（纯函数：同类目 3 / 共同标签 2 封顶 6 / 标题二元组 0.5 封顶 2 / 同校区 1 / 同来源 0.5，分数 > 0 才返回并附理由）、`app/db/related_repo.py`（顶层不 import SQLAlchemy，`session=None` 走种子数据）、`/v1/items/{id}/related`、`/v1/items/{id}/guides`、`/v1/guides/{slug}/related`、条目详情与指南详情新增相关区块；`tools/verify_related.py` 54 项全过。
- 已完成（第 14 步，申诉时限与自动升级）：`app/services/escalation.py`（纯函数：24h 临近 / 48h 超时 / 72h 升级，级别由时间算出、不落库不改状态）、`app/db/escalation_repo.py`（SQL / 内存双实现，审计 id `esc-` + sha1 保证幂等）、`python -m app.escalate --once`、`POST /v1/admin/appeals/escalate`、后台每条申诉显示 `age_hours` / `sla_level` 徽标、`/appeals/stats` 加 `overdue_appeals`；`tools/verify_escalation.py` 51 项全过。
- 已完成（第 15 步，搜索排序）：`app/search/engine.py` 新增 `SORTS=("relevance","latest","upcoming")`、`_reorder()`（打分后、分页前重排）、`browse(sort=...)` 同样生效；`/v1/search?sort=` 用 `Literal` 校验；`/search` 页三枚排序 chip 并保留 `?sort=` 链接；`searchMock` 同步支持；`verify_search.py` 107 项。
- 已完成（第 16 步，静态预览补齐）：`preview/index.html` 结果头加排序 chip（相关度/最新发布/即将开始，与 `/v1/search?sort=` 同语义）、点标题就地展开详情并附「相关条目」（同类目 + 二元组重合，前端算）、`globals.css` 加 `.sort-row/.item-detail/.related-inline` 等样式；`make_standalone_preview.py` 重新生成单文件版（约 6.5 万字节）并部署到 `gh-pages`；`apps/api/tools/check_preview_js.py` 增加 4 个关键区块断言。
- 已完成（第 17 步，官网适配器）：`app/ingest/adapters.py`（`html.parser` 解析教务处首页 `li.msg-text-item`，标题只取 `div.msg-text-title` 的 `a`，`span.msg-text-date` 取日期；`fetch_html()` 直连 + 重试、每条间隔 0.8s；公众号链接经 `policy.check_url()` 进 `rejected`）、`run.py` 新增 `--source seu_jwc --limit N`（列表阶段跳过也计入报告与健康度回写）、`tools/verify_adapter.py` 41 项（`--live` 真抓 45 项）。声明式多来源：`SPECS` 里 `seu_jwc` / `seu_lib` / `seu_arch` 三份结构不同的配置共用同一解析器（标题可来自 `a[title]` / `a.name` / `div.news_title`）（图书馆日期是 `MM-DD`，按不晚于今天推年份；`javascript:` 与问卷星外链在解析阶段丢弃）。实测：教务处 108 条、图书馆 16 条、建筑学院 36 条，各抓 3 条入库，来源健康度 `正常3`。
- - 第 20 步（搜索按来源）：`/v1/search?source=` 与 `/search?source=`，引擎在候选集阶段收紧，`searchMock` 同步；`verify_sources.py` 55 项。
- 第 21 步（数据看板）：`/stats` + `GET /v1/stats`，只算 published，7 天窗口；前端 `demoStats()` 回落；`verify_stats.py` 41 项。
- 第 22 步（采集运行记录）：`crawl_runs` 表（迁移 `0009_runs`）+ `app/services/runs.py`（`run_status/run_id/duration_ms/summarize` 纯函数）+ `app/db/run_repo.py`（sqlite / SQLAlchemy / 内存三态）+ 采集 CLI 每轮落库 + `GET /v1/admin/runs` + 后台「最近采集」表；`verify_runs.py` 39 项。
- 第 23 步（定时采集）：deploy/systemd/nicheknow-ingest.service|.timer（oneshot + 06/12/18:10 + Persistent + 随机延迟）+ pp/ingest/batch.py（逐来源、单源失败不阻断、--retries 1 失败再试一轮）+ 
erify_schedule.py 42 项；`--retries 1` 失败来源再试一轮（等待 15 秒），不引入 Celery/APScheduler。
- 第 25 步（搜索带指南）：`SearchResult.guides`（`GuideHit`）+ `routers/search.py` 调 `guide_repo.list_guides(q, page_size=3)`+ 前端 `.guide-hits` 条；`verify_search.py` 116 项。
- 第 26 步（sitemap 收录指南）：`services/seo.build_sitemap(items, *, guides=None)` 追加 `/guides/{slug}`（priority 0.7、lastmod=updated_at），路由取 `guide_repo.list_guides(page_size=MAX_URLS)`；`verify_seo.py` 54 项。
下一步候选：官网适配器（60 个来源的真实抓取）、只读看板页、订阅邮件（需成本，暂缓）。
- 文档状态：PRD **v1.1**（吸收评审，见其第 0 章）、TECH_DESIGN 已对齐 v1.1、AGENT.md 本节同步。
- 阻塞项：**机构公众号白名单**（首批 15 个校级 + 25 个院级/社团）尚未确定；公众号内容获取方式（合规 RSS / 授权转载 / 人工录入）需与校方确认。
- 下一步：**零成本功能**优先——官网适配器、来源健康度看板、指南互链；Meilisearch 与邮件推送因需要付费服务器/发信额度，暂缓（用户 m02333：能用零成本方式替代就替代，否则跳过）。

## 12. 文档地图

| 想知道 | 看哪里 |
|---|---|
| 为什么做、给谁做、指标 | `泥车知道-PRD-v1.0.md` §1 |
| 每个功能的验收标准 | 同上 §3（HOME/CAT/SRCH/DET/CAL/SUB/USR/UGC/ADM） |
| 搜索怎么设计、怎么评估 | 同上 §4 + `TECH_DESIGN.md` §4.4 |
| 版本排期与成本 | 同上 §5 |
| 视觉规范、线框 | 同上 §6 |
| 表结构、接口 | `TECH_DESIGN.md` §3 |
| 部署、监控 | `TECH_DESIGN.md` §4.10–4.11 |
| 授权文件 | `docs/legal/`（校徽书面授权） |

**改文档的规矩**：需求变化先改 PRD 并在文末变更记录加一行日期；实现变化同步 TECH_DESIGN；两者都改完再动代码。不要出现"代码里有、PRD 里没有"的功能。
