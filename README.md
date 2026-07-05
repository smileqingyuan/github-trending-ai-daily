# GitHub Trending AI 自动日报系统

每日自动爬取 GitHub 趋势榜，用 AI 分析项目并生成中文日报，推送到飞书群。

## 功能

- 多维度热榜抓取（参考 [github-trend](https://github.com/wangqiqi/github-trend)）：
  - GitHub 日/周/月趋势榜
  - **每日 Star 最多**：近一年创建，按 Star 降序
  - **每日 Fork 最多**：近一年有推送，按 Fork 降序
  - Python / 深度学习 / 机器学习方向热榜
- AI 翻译、分类、解读、推荐等级（S/A/B/C）
- **已有分析结果的项目自动跳过 AI，节省 Token**
- 飞书群机器人推送 Markdown 日报（生产环境可附带 dashboard 链接）
- 可选钉钉 / 企业微信推送
- 北京时间每日定时执行 + 手动触发 API
- Web 查询页：分页、统计、CSV/JSON 导出
- Scalar API 文档（访问 `/docs`）

## 环境要求

- Python 3.10+
- [DeepSeek API Key](https://platform.deepseek.com)（或本地 [Ollama](https://ollama.com)）

## 快速开始

### 1. 克隆仓库

```bash
git clone git@github.com:smileqingyuan/github-trending-ai-daily.git
cd github-trending-ai-daily
```

### 2. 安装依赖

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，至少填写以下两项：

| 变量名 | 必填 | 说明 |
|--------|------|------|
| `DEEPSEEK_API_KEY` | 是* | DeepSeek API 密钥 |
| `FEISHU_WEBHOOK` | 是 | 飞书群机器人 Webhook 地址 |
| `FEISHU_SECRET` | 否 | 飞书签名校验密钥（未启用可留空） |
| `AI_PROVIDER` | 否 | `deepseek` 或 `ollama`，默认 `deepseek` |
| `CRON_HOURS` | 否 | 定时执行小时（北京时间，逗号分隔），默认 `7,22` |
| `CRON_MINUTE` | 否 | 定时执行分钟，默认 `0` |
| `TRENDING_LIMIT` | 否 | 每个榜单抓取 Top N，默认 `10` |
| `TRENDING_SINCE` | 否 | 趋势页周期 `daily` / `weekly` / `monthly`，默认 `daily` |
| `TRENDING_LIST_TYPES` | 否 | 启用的榜单维度，逗号分隔，见下方说明 |
| `GITHUB_SEARCH_LOOKBACK_DAYS` | 否 | Star/Fork 榜回溯天数，默认 `365` |
| `APP_ENV` | 否 | `development` / `production`，生产环境默认推送 dashboard 链接 |
| `PUBLIC_BASE_URL` | 否 | 对外访问地址，如 `https://trend.example.com` |
| `API_TOKEN` | 否 | 手动触发任务鉴权 Token，留空则不鉴权 |
| `DINGTALK_WEBHOOK` | 否 | 钉钉机器人 Webhook（可选） |
| `WECHAT_WEBHOOK` | 否 | 企业微信机器人 Webhook（可选） |

\* 使用 Ollama 本地模型时可不填 `DEEPSEEK_API_KEY`，将 `AI_PROVIDER` 设为 `ollama`。

### 4. 启动服务

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

访问地址：

- 查询页面：http://localhost:8000/dashboard
- 健康检查：http://localhost:8000/
- API 文档：http://localhost:8000/docs

### 5. 手动触发任务

```bash
curl -X POST http://localhost:8000/task/run-auto
```

## 多榜单维度

抓取逻辑参考 [wangqiqi/github-trend](https://github.com/wangqiqi/github-trend)，一次任务可并行抓取多个榜单，每个榜单默认 Top 10，经 AI 分析后入库并在 Dashboard 分榜展示。

| `list_type` | 中文名 | 数据来源 | 排序规则 |
|-------------|--------|----------|----------|
| `trending` | 趋势榜 | GitHub Trending 页面 | 官方趋势算法 |
| `most_starred` | 每日 Star 最多 | GitHub Search API | `created:>{1年}` + `sort:stars` |
| `most_forked` | 每日 Fork 最多 | GitHub Search API | `pushed:>{1年}` + `sort:forks` |
| `trending_python` | Python 热榜 | GitHub Trending `/python` | 官方趋势算法 |
| `topic_deep_learning` | 深度学习 | GitHub Search `topic:deep-learning` | 按 Star 降序 |
| `topic_machine_learning` | 机器学习 | GitHub Search `topic:machine-learning` | 按 Star 降序 |

**Star / Fork 榜说明**（与 github-trend 一致）：

- **每日 Star 最多**：筛选近一年内**创建**的仓库，按 **Star 数量从高到低**取 Top N
- **每日 Fork 最多**：筛选近一年内**有推送**的仓库，按 **Fork 数量从高到低**取 Top N

可通过 `.env` 自定义启用榜单：

```env
TRENDING_LIST_TYPES=trending,most_starred,most_forked
GITHUB_SEARCH_LOOKBACK_DAYS=365
TRENDING_LIMIT=10
```

> Star/Fork 榜使用 GitHub Search API，未认证时约 10 次/分钟；若频繁触发可配置 `GITHUB_TOKEN`（后续版本支持）。

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/dashboard` | Web 查询页面（日期 / 榜单类型 / 语言 / 分类 / 日志） |
| POST | `/task/run-auto` | 手动执行全流程（多榜爬虫 → AI 分析 → 入库 → 飞书推送） |
| GET | `/report/meta?date=2026-06-24` | 获取筛选项（日期、榜单类型、语言、分类） |
| GET | `/report/list?date=2026-06-24&list_type=most_starred&page=1` | 多条件查询日报（支持分页） |
| GET | `/report/stats?date=2026-06-24` | 榜单 / 分类 / 语言统计 |
| GET | `/report/export?format=csv&date=2026-06-24` | 导出 CSV / JSON |
| GET | `/task/status` | 查询当前任务是否在执行 |
| GET | `/task/log?status=success&task_type=manual&limit=20` | 查询任务运行日志 |

## 项目计划

功能清单、开发 TODO、运维方案见 [docs/PLAN.md](docs/PLAN.md)。数据库表结构与字段说明见 [docs/DATABASE.md](docs/DATABASE.md)。

## 定时任务

服务启动后，默认每天**北京时间 07:00、22:00** 各自动执行一次全流程。可通过 `.env` 中的 `CRON_HOURS`、`CRON_MINUTE` 调整。

## 项目结构

```
trending-ai-bot/
├── main.py           # FastAPI 入口 + 定时任务
├── static/
│   └── dashboard.html # Web 查询页面
├── config.py         # 配置（从环境变量读取）
├── crawl_service.py  # GitHub 多维度热榜爬虫
├── ai_service.py     # AI 分析
├── notify_service.py # 飞书推送
├── crud.py           # 数据库 CRUD
├── db.py             # 数据库模型
├── deploy/           # systemd / cron 示例
├── scripts/          # 备份脚本等
├── requirements.txt
├── Dockerfile        # Docker 镜像
├── docker-compose.yml
├── .env.example      # 环境变量模板
└── README.md
```

## Docker 部署（推荐）

### 1. 服务器准备

确保已安装 Docker 与 Docker Compose：

```bash
docker --version
docker compose version
```

### 2. 拉取代码

```bash
git clone git@github.com:smileqingyuan/github-trending-ai-daily.git
cd github-trending-ai-daily
```

### 3. 配置环境变量

```bash
cp .env.example .env
vim .env   # 填写 DEEPSEEK_API_KEY、FEISHU_WEBHOOK 等
```

`.env` 不会被打包进镜像，只在容器启动时注入。

### 4. 构建并启动

```bash
docker compose up -d --build
```

首次启动会自动创建 `data/`（SQLite 数据库）和 `logs/`（应用日志）目录。

### 5. 验证

```bash
# 查看容器状态
docker compose ps

# 查看日志
docker compose logs -f

# 健康检查
curl http://localhost:8000/

# 手动触发一次任务
curl -X POST http://localhost:8000/task/run-auto
```

浏览器访问：

- 查询页面：`http://<服务器IP>:8000/dashboard`
- API 文档：`http://<服务器IP>:8000/docs`

### 6. 常用运维命令

```bash
# 停止
docker compose down

# 更新代码后重新部署
git pull
docker compose up -d --build

# 备份数据库
./scripts/backup_db.sh
# 或
cp data/trending.db backups/trending-$(date +%Y%m%d).db
```

生产环境建议设置：

```env
APP_ENV=production
PUBLIC_BASE_URL=https://your-domain.com
API_TOKEN=your-random-token
FEISHU_PUSH_DASHBOARD_LINK=true
```

### 7. 防火墙 / 安全组

若需从外网访问页面或 API，在服务器安全组放行 **8000** 端口。生产环境建议前面加 Nginx 反向代理并配置 HTTPS。

## 生产部署（非 Docker）

生产环境建议通过平台环境变量注入密钥，不要将 `.env` 打包进镜像：

```bash
export DEEPSEEK_API_KEY=sk-xxx
export FEISHU_WEBHOOK=https://open.feishu.cn/open-apis/bot/v2/hook/xxx
uvicorn main:app --host 0.0.0.0 --port 8000
```

## 许可证

MIT
