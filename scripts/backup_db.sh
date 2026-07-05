#!/usr/bin/env bash
# SQLite 数据库备份脚本，默认保留最近 30 天
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

DB_PATH="${DB_PATH:-${PROJECT_DIR}/data/trending.db}"
BACKUP_DIR="${BACKUP_DIR:-${PROJECT_DIR}/backups}"
KEEP_DAYS="${KEEP_DAYS:-30}"

if [[ ! -f "${DB_PATH}" ]]; then
  DB_PATH="${PROJECT_DIR}/trending.db"
fi

if [[ ! -f "${DB_PATH}" ]]; then
  echo "数据库文件不存在: ${DB_PATH}"
  exit 1
fi

mkdir -p "${BACKUP_DIR}"
STAMP="$(date +%Y%m%d_%H%M%S)"
TARGET="${BACKUP_DIR}/trending-${STAMP}.db"

cp "${DB_PATH}" "${TARGET}"
echo "备份完成: ${TARGET}"

find "${BACKUP_DIR}" -name "trending-*.db" -type f -mtime +"${KEEP_DAYS}" -delete
echo "已清理 ${KEEP_DAYS} 天前的旧备份"
