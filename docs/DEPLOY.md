# Trending AI Bot 生产部署文档

> 服务器：`8.155.24.69`（阿里云 ECS）  
> 部署时间：2026-07-05  
> 管理方式：Docker + 1Panel

---

## 1. 部署概览

| 项目 | 值 |
|------|-----|
| 服务名称 | Trending AI Bot |
| 镜像 | `trending-ai-bot:1.0.0` |
| 容器名 | `trending-ai-bot` |
| 监听端口 | `8000` |
| 运行目录 | `/opt/1panel/apps/trending-ai-bot` |
| 1Panel 本地应用 | `/opt/1panel/resource/apps/local/trending-ai-bot` |
| SSH 密钥 | `~/.ssh/heyuan-key.pem` |

### 访问地址

| 功能 | URL |
|------|-----|
| Dashboard | http://8.155.24.69:8000/dashboard |
| API 文档 | http://8.155.24.69:8000/docs |
| 健康检查 | http://8.155.24.69:8000/ |

> **注意**：服务器本机防火墙已开放 8000 端口。若外网仍无法访问，请在**阿里云 ECS 安全组**入方向放行 TCP `8000`，或通过 1Panel「网站」功能反代到 80/443。

---

## 2. 目录结构（服务器）

```text
/opt/1panel/apps/trending-ai-bot/
├── docker-compose.yml      # 运行编排
├── .env                    # 生产环境变量（含密钥，勿提交 Git）
├── .env.production.example # 环境变量模板
├── backup_db.sh            # SQLite 备份脚本
├── data/
│   └── trending.db         # ★ SQLite 数据库（核心持久化数据）
├── logs/
│   └── app.log             # 应用日志
└── backups/                # 数据库自动备份目录

/opt/1panel/resource/apps/local/trending-ai-bot/
├── logo.png
├── data.yml                # 1Panel 应用元信息
├── README.md
└── 1.0.0/
    ├── data.yml            # 安装表单配置
    ├── docker-compose.yml  # 1Panel 编排模板
    └── scripts/init.sh     # 初始化 data/logs/backups 目录
```

---

## 3. SQLite 数据管理

### 3.1 数据库位置

| 层级 | 路径 |
|------|------|
| 宿主机 | `/opt/1panel/apps/trending-ai-bot/data/trending.db` |
| 容器内 | `/app/data/trending.db` |
| 连接串 | `sqlite:////app/data/trending.db`（由 docker-compose 注入） |

数据通过 **volume 挂载**持久化，容器重建、镜像升级**不会**丢失数据。  
**危险操作**：删除 `data/` 目录会导致全部历史数据丢失。

### 3.2 自动备份

已配置 crontab，每天凌晨 3:00 自动备份：

```cron
0 3 * * * DB_PATH=/opt/1panel/apps/trending-ai-bot/data/trending.db \
  BACKUP_DIR=/opt/1panel/apps/trending-ai-bot/backups \
  /opt/1panel/apps/trending-ai-bot/backup_db.sh \
  >> /opt/1panel/apps/trending-ai-bot/logs/backup.log 2>&1
```

备份文件命名：`backups/trending-YYYYMMDD_HHMMSS.db`，默认保留 30 天。

### 3.3 手动备份

```bash
ssh -i ~/.ssh/heyuan-key.pem root@8.155.24.69
cd /opt/1panel/apps/trending-ai-bot
DB_PATH=./data/trending.db BACKUP_DIR=./backups ./backup_db.sh
```

### 3.4 手动恢复

```bash
# 1. 停止服务
cd /opt/1panel/apps/trending-ai-bot
docker compose down

# 2. 备份当前库（以防万一）
cp data/trending.db data/trending.db.bak

# 3. 覆盖为备份文件
cp backups/trending-20260705_030000.db data/trending.db

# 4. 启动服务
docker compose up -d
```

### 3.5 在 1Panel 中查看 / 管理 SQLite

1Panel 不直接提供 SQLite 图形化管理，推荐以下方式：

| 方式 | 说明 |
|------|------|
| **SSH + sqlite3** | `sqlite3 /opt/1panel/apps/trending-ai-bot/data/trending.db` |
| **1Panel 文件管理** | 面板 → 文件 → 浏览 `data/trending.db`，可下载备份 |
| **1Panel 容器终端** | 面板 → 容器 → `trending-ai-bot` → 终端 → `sqlite3 /app/data/trending.db` |
| **1Panel 计划任务** | 可将 `backup_db.sh` 加入面板计划任务（与 crontab 二选一） |

常用 SQL 见 [DATABASE.md](./DATABASE.md#7-常用-sql-示例)。

### 3.6 数据迁移（换机 / 重装）

只需拷贝整个 `data/` 目录（及可选的 `backups/`）到新服务器相同路径，再 `docker compose up -d` 即可。

---

## 4. 1Panel 管理

### 4.1 当前容器

服务已通过 Docker Compose 直接启动，可在 1Panel 中管理：

- **容器** → 找到 `trending-ai-bot` → 启动 / 停止 / 重启 / 查看日志 / 终端
- 容器已加入 `1panel-network`，可通过 1Panel「网站」做反向代理

### 4.2 本地应用商店（可选）

应用包已注册到 1Panel 本地应用：

1. 登录 1Panel → **应用商店** → **本地应用**
2. 点击 **更新应用列表**（或刷新）
3. 找到 **Trending AI Bot** → 可查看说明；**请勿重复安装**（当前已有一套运行实例）

后续版本升级时，可更新 `1.0.0/` 目录下的 `docker-compose.yml` 与镜像 tag，在面板中操作升级。

### 4.3 推荐：配置网站反代（HTTPS）

在 1Panel「网站」中新建反向代理：

| 配置项 | 建议值 |
|--------|--------|
| 域名 | 你的域名（如 `trend.example.com`） |
| 代理地址 | `127.0.0.1:8000` |
| HTTPS | 开启（Let's Encrypt 自动证书） |

完成后更新 `.env` 中的 `PUBLIC_BASE_URL` 为 `https://你的域名`，并重启容器：

```bash
cd /opt/1panel/apps/trending-ai-bot
# 编辑 .env 中 PUBLIC_BASE_URL
docker compose restart
```

---

## 5. 环境变量（`.env`）

配置文件：`/opt/1panel/apps/trending-ai-bot/.env`

| 变量 | 说明 |
|------|------|
| `APP_ENV` | `production` |
| `PUBLIC_BASE_URL` | 对外访问地址，飞书推送 dashboard 链接用 |
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 |
| `FEISHU_WEBHOOK` | 飞书机器人 Webhook |
| `API_TOKEN` | 手动触发任务鉴权 Token（已随机生成，见服务器 `.env`） |
| `CRON_HOURS` | 定时小时，北京时间，默认 `7,22` |
| `CRON_MINUTE` | 定时分钟，默认 `0` |

修改 `.env` 后执行：

```bash
cd /opt/1panel/apps/trending-ai-bot
docker compose up -d
```

---

## 6. 常用运维命令

```bash
# SSH 登录
ssh -i ~/.ssh/heyuan-key.pem root@8.155.24.69

# 查看状态
cd /opt/1panel/apps/trending-ai-bot && docker compose ps

# 查看日志
docker logs -f trending-ai-bot --tail 100

# 重启
docker compose restart

# 停止 / 启动
docker compose down
docker compose up -d

# 手动触发一次爬取+分析+推送
curl -X POST "http://127.0.0.1:8000/task/run" \
  -H "Authorization: Bearer <API_TOKEN>"
# API_TOKEN 见服务器 /opt/1panel/apps/trending-ai-bot/.env
```

---

## 7. 升级流程

### 7.1 更新应用代码

```bash
# 在本地项目目录
cd trending-ai-bot

# 方式 A：在服务器重新构建镜像（推荐，已验证）
./deploy/scripts/build-on-server.sh

# 方式 B：本地构建后导出上传（需本地 Docker 镜像源正常）
./deploy/scripts/build-and-deploy.sh
```

### 7.2 仅重启（不改镜像）

```bash
ssh -i ~/.ssh/heyuan-key.pem root@8.155.24.69 \
  'cd /opt/1panel/apps/trending-ai-bot && docker compose restart'
```

升级前建议先执行 `backup_db.sh` 备份 SQLite。

---

## 8. 故障排查

| 现象 | 排查 |
|------|------|
| 外网无法访问 8000 | 检查阿里云安全组 + 1Panel 防火墙 |
| 容器启动失败 | `docker logs trending-ai-bot` |
| 数据库为空 | 确认 `data/trending.db` 存在且 volume 挂载正确 |
| 飞书未推送 | 检查 `.env` 中 `FEISHU_WEBHOOK`、`DEEPSEEK_API_KEY` |
| 定时任务未执行 | 查看日志 `logs/app.log`，确认 `CRON_HOURS` 与容器时区 `Asia/Shanghai` |

```bash
# 检查健康
curl http://127.0.0.1:8000/

# 检查 SQLite
sqlite3 /opt/1panel/apps/trending-ai-bot/data/trending.db \
  "SELECT COUNT(*) FROM trending_repo;"
```

---

## 9. 安全建议

1. **API_TOKEN** 已启用，手动触发 `/task/run` 需携带 Bearer Token
2. 不要将 `.env` 提交到 Git 或公开分享
3. 生产环境建议通过 1Panel 反代 + HTTPS 暴露服务，而非直接开放 8000
4. 定期确认 `backups/` 目录有最新备份

---

## 10. 相关文件（仓库内）

| 文件 | 说明 |
|------|------|
| `deploy/server/docker-compose.yml` | 生产 Compose |
| `deploy/1panel/trending-ai-bot/` | 1Panel 本地应用包 |
| `deploy/scripts/build-and-deploy.sh` | 本地构建 + 上传部署脚本 |
| `deploy/scripts/build-on-server.sh` | 服务器构建 + 部署脚本 |
| `scripts/backup_db.sh` | SQLite 备份 |
| `docs/DATABASE.md` | 数据库表结构与 SQL 示例 |
| `Dockerfile` | 镜像构建 |

---

## 11. 本次部署检查清单

- [x] Docker 镜像 `trending-ai-bot:1.0.0` 已在服务器构建
- [x] 容器 `trending-ai-bot` 运行中，健康检查 `healthy`
- [x] SQLite 已初始化：`data/trending.db`
- [x] 1Panel 本地应用包已注册
- [x] 每日 3:00 SQLite 自动备份 crontab 已配置
- [x] 服务器 firewalld 已开放 8000/tcp
- [ ] **待你操作**：阿里云 ECS 安全组放行 8000（或使用 1Panel 网站反代）
- [ ] **可选**：配置域名 HTTPS 反代并更新 `PUBLIC_BASE_URL`
