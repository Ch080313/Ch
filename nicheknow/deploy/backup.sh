#!/usr/bin/env sh
# 备份：数据库 + Meilisearch 快照 + 上次的备份保留策略
# 建议 cron：17 3 * * * /opt/nicheknow/deploy/backup.sh >> /var/log/nicheknow-backup.log 2>&1
set -eu

cd "$(dirname "$0")/.."
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="${BACKUP_DIR:-./backups}"
KEEP="${BACKUP_KEEP:-14}"
mkdir -p "$OUT"

echo "[$(date -Iseconds)] 开始备份 -> $OUT"

# 1) 数据库：自定义格式，pg_restore 可选择性恢复
docker compose -f deploy/docker-compose.prod.yml exec -T db \
  pg_dump -U "${POSTGRES_USER:-nicheknow}" -d "${POSTGRES_DB:-nicheknow}" -Fc \
  > "$OUT/db-$STAMP.dump"
echo "  数据库 $OUT/db-$STAMP.dump"

# 2) 检索索引：Meili 自带快照
docker compose -f deploy/docker-compose.prod.yml exec -T meili \
  curl -s -X POST -H "Authorization: Bearer $MEILI_MASTER_KEY" http://127.0.0.1:7700/snapshots >/dev/null || \
  echo "  Meili 快照请求失败（可忽略：索引可由数据库重建）"

# 3) 只保留最近 N 份
ls -1t "$OUT"/db-*.dump 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do
  rm -f "$old"
  echo "  清理 $old"
done

echo "[$(date -Iseconds)] 完成"
