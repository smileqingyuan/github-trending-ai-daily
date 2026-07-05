#!/usr/bin/env bash
# 本地构建镜像并部署到 1Panel 服务器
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
REMOTE_1PANEL_APP="/opt/1panel/resource/apps/local/trending-ai-bot"
REMOTE_IMAGE_TAR="/tmp/${IMAGE_NAME}-${IMAGE_TAG}.tar.gz"

SSH_OPTS=(-i "${SSH_KEY}" -o StrictHostKeyChecking=yes)

echo "==> 构建镜像 ${IMAGE_FULL}"
docker build -t "${IMAGE_FULL}" "${PROJECT_DIR}"

echo "==> 导出镜像"
TMP_TAR="$(mktemp /tmp/${IMAGE_NAME}.XXXXXX.tar.gz)"
docker save "${IMAGE_FULL}" | gzip > "${TMP_TAR}"

echo "==> 上传到服务器 ${SERVER_USER}@${SERVER_IP}"
scp "${SSH_OPTS[@]}" "${TMP_TAR}" "${SERVER_USER}@${SERVER_IP}:${REMOTE_IMAGE_TAR}"
ssh "${SSH_OPTS[@]}" "${SERVER_USER}@${SERVER_IP}" "mkdir -p ${REMOTE_APP_DIR}"
scp "${SSH_OPTS[@]}" "${PROJECT_DIR}/deploy/server/docker-compose.yml" "${SERVER_USER}@${SERVER_IP}:${REMOTE_APP_DIR}/docker-compose.yml"
scp "${SSH_OPTS[@]}" "${PROJECT_DIR}/deploy/server/.env.production.example" "${SERVER_USER}@${SERVER_IP}:${REMOTE_APP_DIR}/.env.production.example"
scp -r "${SSH_OPTS[@]}" "${PROJECT_DIR}/deploy/1panel/trending-ai-bot" "${SERVER_USER}@${SERVER_IP}:${REMOTE_1PANEL_APP}"
scp "${SSH_OPTS[@]}" "${PROJECT_DIR}/scripts/backup_db.sh" "${SERVER_USER}@${SERVER_IP}:${REMOTE_APP_DIR}/backup_db.sh"

rm -f "${TMP_TAR}"

echo "==> 服务器侧部署"
ssh "${SSH_OPTS[@]}" "${SERVER_USER}@${SERVER_IP}" bash -s <<EOF
set -euo pipefail

docker load < "${REMOTE_IMAGE_TAR}"
rm -f "${REMOTE_IMAGE_TAR}"

mkdir -p "${REMOTE_APP_DIR}/data" "${REMOTE_APP_DIR}/logs" "${REMOTE_APP_DIR}/backups"
chmod +x "${REMOTE_APP_DIR}/backup_db.sh" 2>/dev/null || true
chmod +x "${REMOTE_1PANEL_APP}/1.0.0/scripts/init.sh" 2>/dev/null || true

# 确保 1Panel 网络存在
docker network inspect 1panel-network >/dev/null 2>&1 || docker network create 1panel-network

cd "${REMOTE_APP_DIR}"
if [[ ! -f .env ]]; then
  cp .env.production.example .env
  echo "WARN: 已生成默认 .env，请编辑 ${REMOTE_APP_DIR}/.env 填入密钥后重启"
fi

docker compose down 2>/dev/null || true
docker compose up -d

echo "==> 容器状态"
docker compose ps
EOF

echo "==> 部署完成"
echo "Dashboard: http://${SERVER_IP}:8000/dashboard"
