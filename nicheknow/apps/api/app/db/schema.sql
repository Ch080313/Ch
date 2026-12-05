-- 泥车知道 · 数据层 Schema（v0.2，骨架期）
--
-- 设计约束：
-- 1. 只用 PostgreSQL 与 SQLite 都接受的语法，便于本地零依赖验证（tools/verify_db.py 用 sqlite3 跑）。
-- 2. 时间统一存 Asia/Shanghai 的 ISO-8601 文本（+08:00），同一时区下字典序 = 时间序，
--    因此 ORDER BY 可以直接作用于文本；接入 PostgreSQL 后由迁移改为 timestamptz。
-- 3. 布尔用 INTEGER 0/1（SQLite 无原生布尔，PG 会自动转换）。
-- 4. tags 用逗号分隔的单列，正式版拆 item_tags + GIN 索引（见 TECH_DESIGN 第 3 节）。
-- 5. 不引入 AUTOINCREMENT / SERIAL：主键统一由应用层生成（UUID / 业务前缀 ID）。

CREATE TABLE IF NOT EXISTS categories (
    slug        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('event', 'notice')),
    description TEXT NOT NULL DEFAULT '',
    color       TEXT NOT NULL DEFAULT '#0B5D3B',
    sort_order  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sources (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    org_type   TEXT NOT NULL CHECK (org_type IN ('university', 'department', 'student_org', 'other')),
    tier       TEXT NOT NULL CHECK (tier IN ('A', 'B', 'C')),
    platform   TEXT NOT NULL CHECK (platform IN ('website', 'wechat_org', 'rss', 'manual')),
    url        TEXT,
    wechat_id  TEXT,
    is_active  INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    sort_order INTEGER NOT NULL DEFAULT 0,
    -- 健康度（第 12 步）：最近成功/尝试时间、连续失败次数、上次错误、上次抓到条数
    last_ok_at            TEXT,
    last_tried_at         TEXT,
    last_error            TEXT NOT NULL DEFAULT '',
    consecutive_failures  INTEGER NOT NULL DEFAULT 0,
    last_item_count       INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
);

CREATE TABLE IF NOT EXISTS items (
    id           TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('event', 'notice')),
    category     TEXT NOT NULL REFERENCES categories (slug),
    summary      TEXT NOT NULL DEFAULT '',
    organizer    TEXT NOT NULL DEFAULT '',
    venue        TEXT NOT NULL DEFAULT '',
    campus       TEXT NOT NULL DEFAULT 'other'
                 CHECK (campus IN ('sipailou', 'jiulonghu', 'dingjiaqiao', 'wuxi',
                                   'suzhou', 'online', 'other')),
    starts_at    TEXT,
    ends_at      TEXT,
    published_at TEXT NOT NULL,
    need_signup  INTEGER NOT NULL DEFAULT 0 CHECK (need_signup IN (0, 1)),
    signup_url   TEXT,
    source_id    TEXT REFERENCES sources (id),
    source_name  TEXT NOT NULL DEFAULT '',
    source_url   TEXT NOT NULL DEFAULT '',
    is_official  INTEGER NOT NULL DEFAULT 1 CHECK (is_official IN (0, 1)),
    status       TEXT NOT NULL DEFAULT 'published'
                 CHECK (status IN ('draft', 'published', 'hidden', 'removed')),
    tags         TEXT NOT NULL DEFAULT '',
    content_hash TEXT,
    created_at   TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00',
    updated_at   TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
);

CREATE INDEX IF NOT EXISTS idx_items_category_published ON items (category, published_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_published ON items (published_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_starts ON items (starts_at);
CREATE INDEX IF NOT EXISTS idx_items_campus ON items (campus);
CREATE INDEX IF NOT EXISTS idx_items_source ON items (source_id);
CREATE INDEX IF NOT EXISTS idx_items_status ON items (status);

CREATE TABLE IF NOT EXISTS item_sources (
    item_id    TEXT NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    source_id  TEXT NOT NULL REFERENCES sources (id),
    raw_url    TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00',
    PRIMARY KEY (item_id, source_id)
);

CREATE TABLE IF NOT EXISTS events (
    id         TEXT PRIMARY KEY,
    item_id    TEXT NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    occur_date DATE NOT NULL,
    start_at   TEXT,
    end_at     TEXT,
    UNIQUE (item_id, occur_date, start_at)
);

CREATE INDEX IF NOT EXISTS idx_events_date ON events (occur_date);

CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    -- 匿名访客标识：前端 localStorage 生成（crypto.randomUUID），登录体系上线后与邮箱账号合并
    client_id     TEXT UNIQUE,
    email         TEXT UNIQUE,
    display_name  TEXT NOT NULL DEFAULT '',
    digest_opt_in INTEGER NOT NULL DEFAULT 0 CHECK (digest_opt_in IN (0, 1)),
    created_at    TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
);

CREATE TABLE IF NOT EXISTS favorites (
    user_id    TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    item_id    TEXT NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00',
    PRIMARY KEY (user_id, item_id)
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    category   TEXT REFERENCES categories (slug),
    campus     TEXT,
    keyword    TEXT,
    frequency  TEXT NOT NULL DEFAULT 'daily' CHECK (frequency IN ('instant', 'daily', 'weekly')),
    is_active  INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
);

CREATE TABLE IF NOT EXISTS reports (
    id         TEXT PRIMARY KEY,
    item_id    TEXT NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    -- 提交者：匿名 client_id（游客）或 user_id（登录后），二者至少有一个
    client_id  TEXT,
    user_id    TEXT,
    reason     TEXT NOT NULL CHECK (reason IN ('wrong', 'expired', 'duplicate', 'copyright', 'other')),
    detail     TEXT NOT NULL DEFAULT '',
    contact    TEXT,
    status     TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'handled', 'rejected')),
    created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
);

CREATE INDEX IF NOT EXISTS idx_reports_item ON reports (item_id);
CREATE INDEX IF NOT EXISTS idx_reports_status ON reports (status, created_at DESC);

-- 订阅提醒（站内信）：同一订阅 + 同一场次只投递一次，靠唯一索引去重
CREATE TABLE IF NOT EXISTS notifications (
    id              TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    subscription_id TEXT REFERENCES subscriptions (id) ON DELETE CASCADE,
    event_id        TEXT,
    item_id         TEXT NOT NULL,
    occur_date      TEXT,
    title           TEXT NOT NULL,
    body            TEXT NOT NULL DEFAULT '',
    channel         TEXT NOT NULL DEFAULT 'inapp' CHECK (channel IN ('inapp', 'email')),
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'failed', 'read')),
    created_at      TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00',
    sent_at         TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedupe
    ON notifications (subscription_id, event_id);
CREATE INDEX IF NOT EXISTS idx_notifications_user
    ON notifications (user_id, status, created_at DESC);

-- 审计日志：后台每一次状态变更都留痕（谁、对谁、从什么状态到什么状态、备注）
-- 只增不改：没有 UPDATE / DELETE 的接口，条目软删后仍可追溯
CREATE TABLE IF NOT EXISTS audit_logs (
    id          TEXT PRIMARY KEY,
    actor       TEXT NOT NULL,
    action      TEXT NOT NULL,
    target_type TEXT NOT NULL CHECK (target_type IN ('report', 'item', 'appeal')),
    target_id   TEXT NOT NULL,
    from_status TEXT,
    to_status   TEXT,
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
);

CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_logs (target_type, target_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs (created_at DESC);


-- 办事指南（第 10 步）：服务向内容，没有时间与报名，只有「去哪办、带什么、几步」
-- materials / steps / keywords / faq 存换行分隔文本（faq 一行一条，格式「问题::回答」）（可移植 SQL 不依赖 JSON 类型），仓库层 split
CREATE TABLE IF NOT EXISTS guides (
    id         TEXT PRIMARY KEY,
    slug       TEXT NOT NULL UNIQUE,
    title      TEXT NOT NULL,
    dept       TEXT NOT NULL,
    category   TEXT REFERENCES categories (slug),
    campus     TEXT,
    venue      TEXT NOT NULL DEFAULT '',
    hours      TEXT NOT NULL DEFAULT '',
    phone      TEXT NOT NULL DEFAULT '',
    duration   TEXT NOT NULL DEFAULT '',
    fee        TEXT NOT NULL DEFAULT '',
    materials  TEXT NOT NULL DEFAULT '',
    steps      TEXT NOT NULL DEFAULT '',
    keywords   TEXT NOT NULL DEFAULT '',
    faq        TEXT NOT NULL DEFAULT '',
    url        TEXT,
    status     TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('published', 'draft', 'archived')),
    updated_at TEXT,
    created_at TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00'
);

CREATE INDEX IF NOT EXISTS idx_guides_category ON guides (category, status);
CREATE INDEX IF NOT EXISTS idx_guides_campus ON guides (campus, status);


-- 申诉（第 11 步）：被隐藏 / 下线的条目可以申辩一次，管理员受理或驳回
-- handled_at / handled_by / resolution_note 记录处理痕迹；reason 10–500 字由服务层校验
CREATE TABLE IF NOT EXISTS appeals (
    id              TEXT PRIMARY KEY,
    item_id         TEXT NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    report_id       TEXT,
    client_id       TEXT NOT NULL,
    user_id         TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    reason          TEXT NOT NULL,
    evidence        TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected')),
    created_at      TEXT NOT NULL DEFAULT '2026-12-01T00:00:00+08:00',
    handled_at      TEXT,
    handled_by      TEXT,
    resolution_note TEXT NOT NULL DEFAULT ''
);

-- 同一条目同一用户只能有一条待处理申诉（部分唯一索引，PostgreSQL / SQLite 均支持）
CREATE UNIQUE INDEX IF NOT EXISTS idx_appeals_open ON appeals (item_id, user_id) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_appeals_user ON appeals (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_appeals_status ON appeals (status, created_at DESC);

-- 采集运行记录：每次跑采集留一条（第 22 步）
CREATE TABLE IF NOT EXISTS crawl_runs (
    id TEXT PRIMARY KEY,
    source_id TEXT,
    trigger TEXT NOT NULL DEFAULT 'cli',
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    fetched INTEGER NOT NULL DEFAULT 0,
    inserted INTEGER NOT NULL DEFAULT 0,
    duplicates INTEGER NOT NULL DEFAULT 0,
    rejected INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('ok', 'empty', 'failed')),
    error TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_runs_started ON crawl_runs (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_runs_source ON crawl_runs (source_id, started_at DESC);

-- 搜索词记录：用于看「没人搜到」的需求（第 59 步）
CREATE TABLE IF NOT EXISTS search_logs (
    id TEXT PRIMARY KEY,
    q TEXT NOT NULL,
    hits INTEGER NOT NULL DEFAULT 0,
    zero INTEGER NOT NULL DEFAULT 0,
    origin TEXT NOT NULL DEFAULT 'web',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_searches_created ON search_logs (created_at DESC);

CREATE TABLE IF NOT EXISTS content_todos (
    id TEXT PRIMARY KEY,
    term TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'missing' CHECK (kind IN ('missing', 'thin')),
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'ignored')),
    hits INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    resolved_at TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_todos_status ON content_todos (status, created_at DESC);

CREATE TABLE IF NOT EXISTS guide_favorites (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    guide_slug TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, guide_slug)
);
CREATE INDEX IF NOT EXISTS idx_guide_favs_user ON guide_favorites (created_at DESC);
