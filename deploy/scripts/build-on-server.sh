#!/usr/bin/env bash
# 上传源码到服务器构建镜像并部署（本地 Docker 镜像源异常时的推荐方式）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"

IMAGE_NAME="trending-ai-bot"
IMAGE_TAG="1.0.0"
IMAGE_FULL="${IMAGE_NAME}:${IMAGE_TAG}"

SERVER_IP="${SERVER_IP:-8.155.24.69}"
SERVER_USER="${SERVER_USER:-root}"
SSH_KEY="${SSH_KEY:-${HOME}/.ssh/heyuan-key.pem}"

REMOTE_APP_DIR="/opt/1panel/apps/trending-ai-bot"
REMOTE_BUILD_DIR="${REMOTE_APP_DIR}/build"
REMOTE_1PANEL_APP="/opt/1panel/resource/apps/local/trending-ai-bot"

SSH_OPTS=(-i "${SSH_KEY}" -o StrictHostKeyChecking=yes)

echo "==> 打包源码"
TMP_TAR="$(mktemp /tmp/${IMAGE_NAME}-src.XXXXXX.tar.gz)"
cd "${PROJECT_DIR}"
tar czf "${TMP_TAR}" \
  --exclude='venv' --exclude='.git' --exclude='data' --exclude='logs' --exclude='*.db' \
  Dockerfile requirements.txt main.py config.py crawl_service.py ai_service.py \
  notify_service.py crud.py db.py static .dockerignore

echo "==> 上传并构建镜像"
scp "${SSH_OPTS[@]}" "${TMP_TAR}" "${SERVER_USER}@${SERVER_IP}:/tmp/trending-ai-bot-src.tar.gz"
rm -f "${TMP_TAR}"

ssh "${SSH_OPTS[@]}" "${SERVER_USER}@${SERVER_IP}" bash -s <<EOF
set -euo pipefail
mkdir -p "${REMOTE_BUILD_DIR}"
cd "${REMOTE_BUILD_DIR}"
tar xzf /tmp/trending-ai-bot-src.tar.gz
docker build -t "${IMAGE_FULL}" .
EOF

echo "==> 上传部署配置"
ssh "${SSH_OPTS[@]}" "${SERVER_USER}@${SERVER_IP}" "mkdir -p ${REMOTE_APP_DIR}"
scp "${SSH_OPTS[@]}" "${PROJECT_DIR}/deploy/server/docker-compose.yml" "${SERVER_USER}@${SERVER_IP}:${REMOTE_APP_DIR}/docker-compose.yml"
scp "${SSH_OPTS[@]}" "${PROJECT_DIR}/deploy/server/.env.production.example" "${SERVER_USER}@${SERVER_IP}:${REMOTE_APP_DIR}/.env.production.example"
scp -r "${SSH_OPTS[@]}" "${PROJECT_DIR}/deploy/1panel/trending-ai-bot" "${SERVER_USER}@${SERVER_IP}:${REMOTE_1PANEL_APP}"
scp "${SSH_OPTS[@]}" "${PROJECT_DIR}/scripts/backup_db.sh" "${SERVER_USER}@${SERVER_IP}:${REMOTE_APP_DIR}/backup_db.sh"

echo "==> 重启服务"
ssh "${SSH_OPTS[@]}" "${SERVER_USER}@${SERVER_IP}" bash -s <<EOF
set -euo pipefail
mkdir -p "${REMOTE_APP_DIR}/data" "${REMOTE_APP_DIR}/logs" "${REMOTE_APP_DIR}/backups"
chmod +x "${REMOTE_APP_DIR}/backup_db.sh"
docker network inspect 1panel-network >/dev/null 2>&1 || docker network create 1panel-network
cd "${REMOTE_APP_DIR}"
docker compose up -d --force-recreate
docker compose ps
EOF

echo "==> 完成: http://${SERVER_IP}:8000/dashboard"
