# 项目计划清单

> 在本地编辑本文件，完成后 `git add docs/PLAN.md && git commit && git push` 同步到 GitHub。
>
> 状态说明：`[x]` 已完成 · `[ ]` 待做 · `[-]` 暂缓/取消

最后更新：2026-07-04

---

## 1. 项目目标

- 每天自动抓取 GitHub Trending，用 AI 生成中文解读
- 推送到飞书群，形成「开源趋势日报」
- 提供 Web 页面/API 查询历史数据
- 后续支持稳定部署与运维

---

## 2. 功能清单

### 2.1 已实现

- [x] GitHub 日榜爬虫（含 README 抓取）
- [x] **多榜单维度**（趋势榜 / 每日 Star 最多 / 每日 Fork 最多 / Python / AI 主题，参考 [github-trend](https://github.com/wangqiqi/github-trend)）
- [x] AI 分析：分类 / 中文解读 / 推荐等级（S/A/B/C）
- [x] 支持 DeepSeek API 与 Ollama 本地模型切换
- [x] 飞书群机器人 Markdown 推送
- [x] SQLite 持久化存储
- [x] 北京时间定时任务（APScheduler，07:00 / 22:00）
- [x] 手动触发全流程 API
- [x] 多条件查询 API（日期 / 语言 / 分类 / 等级 / 关键词）
- [x] Web 查询页面 `/dashboard`
- [x] 任务日志查询
- [x] Scalar API 文档 `/docs`
- [x] **重复项目跳过 AI 分析**（SQLite 已有分析结果则复用）
- [x] **生产环境飞书推送 dashboard 链接**
- [x] 查询结果分页
- [x] 导出 CSV / JSON
- [x] 分类 / 语言统计视图
- [x] 支持周榜 / 月榜（`TRENDING_SINCE` / API 参数）
- [x] 多推送渠道（钉钉 / 企业微信 Webhook）
- [x] API Token 鉴权（保护手动触发）
- [x] PostgreSQL 支持（设置 `DATABASE_URL` 即可）
- [x] Docker 部署 + 健康检查
- [x] 日志轮转 + 数据库备份脚本
- [x] 任务失败飞书告警

### 2.2 计划中（功能 backlog）

| 优先级 | 功能 | 简要说明 | 状态 |
|--------|------|----------|------|
| P3 | 用户登录 / 完整鉴权 | 保护 dashboard 与全部查询接口 | [ ] |
| P3 | Email 推送 | 邮件日报 | [ ] |
| P3 | GitHub Actions + GHCR CI | 镜像自动构建推送 | [ ] |
| P3 | K8s CronJob | 容器编排后使用 | [-] |

> 可在上表自行增删行；大功能拆成 Issue 时，在此保留一行链接即可。

---

## 3. 开发计划（TODO）

### 阶段 A：可用性完善

- [x] 添加 `.env.example` 模板文件
- [x] README 中 clone 地址改为真实仓库名
- [x] 查询 API 增加分页参数
- [x] dashboard 前端适配分页
- [x] 补充基础错误提示（空数据 / 网络失败）

### 阶段 B：体验增强

- [x] 日报导出 CSV
- [x] dashboard 增加「按分类统计」卡片
- [x] 任务执行进度提示（长时间 AI 分析时）
- [x] 支持 GitHub 周榜 / 月榜切换
- [x] 重复项目跳过 AI 分析（节省 Token）
- [x] 生产环境推送 dashboard 网页链接

### 阶段 C：生产就绪

- [x] Dockerfile + docker-compose
- [x] 健康检查与启动探针说明
- [x] 日志轮转策略
- [x] 数据库备份脚本
- [x] 部署文档（见 README）

---

## 4. 运维方案

### 4.1 本地开发（当前）

```bash
cd trending-ai-bot
source venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

| 项 | 说明 |
|----|------|
| 数据库 | `trending.db`（项目根目录，已在 `.gitignore`） |
| 日志 | `logs/app.log`（RotatingFileHandler，默认 10MB × 5） |
| 配置 | `.env`（不提交 Git） |
| 页面 | http://localhost:8000/dashboard |

### 4.2 单机生产部署（推荐起步）

**方式一：systemd 守护进程**

- [x] 编写 `deploy/trending-ai-bot.service`
- [x] 使用环境变量注入密钥（不用 `.env` 文件）
- [x] 配置开机自启与异常重启

**方式二：Docker**

- [x] 编写 `Dockerfile`
- [x] 编写 `docker-compose.yml`（挂载 `data/` 与 `logs/`）
- [x] 通过 compose 环境变量配置 API Key / Webhook
- [x] 健康检查探针（`GET /`）

**方式三：云函数 / Serverless**

- [-] 暂不采用（定时任务 + 长耗时 AI 分析更适合常驻进程）

### 4.3 定时任务

| 方案 | 说明 | 状态 |
|------|------|------|
| 内置 APScheduler | 当前方案，服务启动即生效 | 已用 |
| 系统 cron + curl | 外部触发 `POST /task/run-auto`，见 `deploy/cron.example` | [x] 备选 |
| K8s CronJob | 容器化后使用 | [-] 未来 |

### 4.4 数据备份

```bash
# 手动备份
./scripts/backup_db.sh

# 或
cp data/trending.db backups/trending-$(date +%Y%m%d).db
```

- [x] 增加 `scripts/backup_db.sh`
- [x] 约定保留最近 30 天备份（`KEEP_DAYS` 可调）
- [ ] 生产环境备份到对象存储（可选，按需配置 cron + ossutil）

### 4.5 监控与告警

- [x] 健康检查：`GET /` 返回 status=ok
- [x] 任务失败告警：task_log failed 时飞书通知
- [x] 日志关键字监控：`ERROR` / `全流程任务执行失败`（见 logs/app.log）
- [ ] 磁盘空间：`trending.db` 与 `logs/` 增长监控（可选，服务器 cron + df）

### 4.6 安全 checklist

- [x] `.env` 不提交 Git
- [x] `*.db` / `logs/` 不提交 Git
- [x] 生产环境限制 `/task/run-auto` 访问（`API_TOKEN` + `X-API-Token` 请求头）
- [ ] 定期轮换 DeepSeek API Key / 飞书 Webhook（运维流程，按需执行）
- [x] 依赖漏洞扫描（GitHub Dependabot）

---

## 5. 里程碑

| 里程碑 | 目标 | 目标日期 | 状态 |
|--------|------|----------|------|
| M1 | MVP 跑通：爬虫 + AI + 飞书 + 入库 | 2026-06 | [x] |
| M2 | Web 查询页 + 多条件筛选 | 2026-07 | [x] |
| M3 | 分页 + 导出 + `.env.example` | 2026-07 | [x] |
| M4 | Docker 部署 + 备份脚本 | 2026-07 | [x] |
| M5 | 鉴权 + 生产监控告警 | 2026-07 | [x] |

---

## 6. 备注 / 想法

- 重复项目跳过 AI：按 `repo_name` 查历史记录，已有 `category` + `summary_zh` 则复用
- 生产飞书链接：设置 `APP_ENV=production` + `PUBLIC_BASE_URL=https://your-domain.com`
- 后续可考虑 GitHub Actions + GHCR 自动部署

---

## 7. 同步到 GitHub

```bash
cd /Users/weifw/llmworkspace/awsome-github/trending-ai-bot

git add docs/PLAN.md
git commit -m "docs: update project plan"
git push
```

GitHub 上可直接在线预览 Markdown；若某条计划开始开发，建议再开一个 Issue 跟踪细节。
