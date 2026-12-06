# DEPLOY.md — 把「泥车知道」放到 https://nicheknow.cn

> 这份文档写给未来的自己：从一台空服务器到能对外访问，按顺序执行即可。
> 所有命令都在服务器上以 `deploy` 用户执行，项目在 `/opt/nicheknow`。

## 0. 先决条件（缺一不可）

| 事项 | 说明 |
|---|---|
| 云服务器 | 2C4G 起步（4C8G 更稳）；Ubuntu 22.04/24.04 |
| 域名 | `nicheknow.cn` 已注册，能改 DNS |
| 备案 | **国内服务器必须完成 ICP 备案**，否则 80/443 会被拦；备案期间可先用香港/海外节点自测 |
| 开放端口 | 80、443、22 |
| 校徽文件 | 拿到授权的 `seu-mark.svg` 后放到 `apps/web/public/vi/`，并设 `NEXT_PUBLIC_SEU_MARK=/vi/seu-mark.svg` |

DNS 两条 A 记录指向服务器公网 IP：

```
nicheknow.cn        A   <服务器 IP>
www.nicheknow.cn    A   <服务器 IP>
```

## 1. 安装运行时

```bash
sudo apt update && sudo apt install -y git curl ca-certificates
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker deploy   # 重新登录生效
```

## 2. 取代码与配置

```bash
sudo mkdir -p /opt/nicheknow && sudo chown deploy:deploy /opt/nicheknow
git clone https://github.com/Ch080313/Ch.git /opt/nicheknow
cd /opt/nicheknow/nicheknow

cp deploy/.env.example deploy/.env
# 填写：POSTGRES_PASSWORD、MEILI_MASTER_KEY、ADMIN_TOKEN
# 口令生成：openssl rand -base64 24
chmod 600 deploy/.env
```

## 3. 首次启动

```bash
docker compose -f deploy/docker-compose.prod.yml up -d --build
docker compose -f deploy/docker-compose.prod.yml exec api \
  alembic -c alembic.ini upgrade head
docker compose -f deploy/docker-compose.prod.yml logs -f caddy   # 看证书申请
```

验证：

```bash
curl -s https://nicheknow.cn/health              # {"status":"ok","db":"configured"}
curl -sI https://nicheknow.cn/ | head -3         # 200 + CSP 头
curl -s https://nicheknow.cn/v1/categories | head -c 200
```

## 4. 灌入基础数据

```bash
# 分类、来源、演示条目、办事指南
docker compose -f deploy/docker-compose.prod.yml exec api python -m app.db.seed

# 真实采集：教务处 / 图书馆 / 建筑 / 信息 / 土木 / 计算机 / 物理
docker compose -f deploy/docker-compose.prod.yml exec api \
  python -m app.ingest.batch --limit 5
```

定时采集（宿主机 crontab，比容器内 cron 更简单）：

```cron
10 6,12,18 * * * cd /opt/nicheknow/nicheknow && docker compose -f deploy/docker-compose.prod.yml exec -T api python -m app.ingest.batch --limit 5 >> /var/log/nicheknow-ingest.log 2>&1
17 3 * * *      cd /opt/nicheknow/nicheknow && sh deploy/backup.sh >> /var/log/nicheknow-backup.log 2>&1
```

> 也可以改用仓库里的 `deploy/systemd/`（`nicheknow-ingest.timer`），二选一。

## 5. 日常运维

| 场景 | 命令 |
|---|---|
| 看日志 | `docker compose -f deploy/docker-compose.prod.yml logs -f api web caddy` |
| 升级 | `sh deploy/upgrade.sh` |
| 备份 | `sh deploy/backup.sh`（保留 14 份） |
| 恢复数据库 | `docker compose ... exec -T db pg_restore -U nicheknow -d nicheknow --clean < backups/db-xxx.dump` |
| 重建检索索引 | `docker compose ... exec api python -m app.ingest.reindex` |
| 暂停采集 | 后台 → 来源健康度 → 暂停，或 crontab 注释掉 |

## 6. 上线检查清单

- [ ] `https://nicheknow.cn` 200，证书有效（Caddy 自动续期）
- [ ] `https://nicheknow.cn/v1/sitemap.xml` 能打开且含条目与指南
- [ ] `/robots.txt` 含 `Sitemap:` 行
- [ ] `/v1/admin/*` 未带头返回 401，`ADMIN_TOKEN` 未设时返回 503
- [ ] 后台「来源健康度」不是一片红
- [ ] 备份文件真的生成（`ls backups/`）
- [ ] 校徽文件已放入，页头不是 `SEU 1902` 占位
- [ ] 关于页的「非官方」声明在校徽旁可见

## 7. 已知边界

- **Next.js 构建未在本机验证过**（开发环境无网络）。首次 `docker compose build web` 若报类型错误，按报错修 `apps/web`，不要跳过。
- 校徽必须用学校提供的正式文件，仓库里只有占位与替换机制。
- 公众号内容只接机构认证号；个人号、朋友圈、群聊不采集，这是硬约束（见 AGENT.md）。
