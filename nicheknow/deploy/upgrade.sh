#!/usr/bin/env sh
# 升级：拉代码 -> 重建镜像 -> 迁移 -> 起服务；失败时不静默
set -eu

cd "$(dirname "$0")/.."

echo "[1/5] 记录当前提交"
git rev-parse --short HEAD || true

echo "[2/5] 拉取最新代码"
git pull --ff-only

echo "[3/5] 构建镜像（Web 与 API）"
docker compose -f deploy/docker-compose.prod.yml build api web

echo "[4/5] 执行数据库迁移（在 api 容器内）"
docker compose -f deploy/docker-compose.prod.yml run --rm api \
  alembic -c alembic.ini upgrade head

echo "[5/5] 滚动重启"
docker compose -f deploy/docker-compose.prod.yml up -d --remove-orphans

echo "健康检查："
sleep 5
docker compose -f deploy/docker-compose.prod.yml ps
