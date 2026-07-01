# GitHub Trending AI 自动日报系统

每日自动爬取 GitHub 趋势榜，用 AI 分析项目并生成中文日报，推送到飞书群。

## 功能

- 爬取 GitHub 日榜趋势项目及 README
- AI 翻译、分类、解读、推荐等级（S/A/B/C）
- 飞书群机器人推送 Markdown 日报
- 北京时间每日定时执行 + 手动触发 API
- Scalar API 文档（访问 `/docs`）

## 环境要求

- Python 3.10+
- [DeepSeek API Key](https://platform.deepseek.com)（或本地 [Ollama](https://ollama.com)）

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/你的用户名/你的仓库名.git
cd 你的仓库名/trending-ai-bot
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
| `CRON_HOUR` | 否 | 定时执行小时（北京时间），默认 `8` |
| `CRON_MINUTE` | 否 | 定时执行分钟，默认 `0` |
| `TRENDING_LIMIT` | 否 | 每次爬取项目数量，默认 `15` |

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

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/dashboard` | Web 查询页面（日期 / 语言 / 分类 / 日志） |
| POST | `/task/run-auto` | 手动执行全流程（爬虫 → AI 分析 → 入库 → 飞书推送） |
| GET | `/report/meta?date=2026-06-24` | 获取筛选项（日期、语言、分类） |
| GET | `/report/list?date=2026-06-24&language=Python&category=AI` | 多条件查询日报数据 |
| GET | `/task/log?status=success&task_type=manual&limit=20` | 查询任务运行日志 |

## 定时任务

服务启动后，默认每天**北京时间 08:00** 自动执行全流程。可通过 `.env` 中的 `CRON_HOUR`、`CRON_MINUTE` 调整。

## 项目结构

```
trending-ai-bot/
├── main.py           # FastAPI 入口 + 定时任务
├── static/
│   └── dashboard.html # Web 查询页面
├── config.py         # 配置（从环境变量读取）
├── crawl_service.py  # GitHub 趋势榜爬虫
├── ai_service.py     # AI 分析
├── notify_service.py # 飞书推送
├── crud.py           # 数据库 CRUD
├── db.py             # 数据库模型
├── requirements.txt
├── .env.example      # 环境变量模板
└── README.md
```

## 生产部署

生产环境建议通过平台环境变量注入密钥，不要将 `.env` 打包进镜像：

```bash
export DEEPSEEK_API_KEY=sk-xxx
export FEISHU_WEBHOOK=https://open.feishu.cn/open-apis/bot/v2/hook/xxx
uvicorn main:app --host 0.0.0.0 --port 8000
```

## 许可证

MIT
