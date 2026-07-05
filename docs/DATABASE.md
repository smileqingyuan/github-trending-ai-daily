# 数据库说明（SQLite）

本文档描述 Trending AI Bot 持久化存储的内容、表结构、写入时机与查询方式。

> 默认使用 **SQLite**；生产环境可通过 `DATABASE_URL` 切换为 PostgreSQL，表结构相同。

---

## 1. 数据库文件位置

| 环境 | 路径 |
|------|------|
| 本地开发（默认） | 项目根目录 `trending.db` |
| Docker Compose | 容器内 `/app/data/trending.db`（挂载到宿主机 `data/`） |
| 自定义 | 由 `.env` 中 `DATABASE_URL` 决定 |

连接串示例：

```env
# SQLite（默认）
DATABASE_URL=sqlite:///./trending.db

# PostgreSQL（可选）
DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/trending
```

备份命令见 `scripts/backup_db.sh`，默认保留 30 天备份到 `backups/`。

---

## 2. 表概览

| 表名 | 用途 | 典型数据量 |
|------|------|------------|
| `trending_repo` | 每日多榜单仓库 + 爬虫原始信息 + AI 分析结果 | 每天约 40～60 条（取决于启用的榜单数 × `TRENDING_LIMIT`） |
| `task_log` | 定时/手动任务的执行记录 | 每次跑任务 +1 条 |

ORM 定义见 [`db.py`](../db.py)，CRUD 见 [`crud.py`](../crud.py)。

---

## 3. 表 `trending_repo` — 榜单与 AI 分析数据

**一行 = 某个榜单维度下、某一天、某一个 GitHub 仓库的完整快照。**

同一仓库可在同一天出现在多个榜单（如同时出现在「趋势榜」和「Python 热榜」），此时会有**多条记录**，通过 `list_type` 区分。

### 3.1 字段说明

| 字段 | 类型 | 必填 | 说明 | 来源 |
|------|------|------|------|------|
| `id` | INTEGER | 是 | 自增主键 | 数据库 |
| `platform` | VARCHAR(20) | 是 | 平台标识，目前固定 `github` | 爬虫 |
| `repo_name` | VARCHAR(200) | 是 | 仓库全名，如 `pytorch/pytorch` | 爬虫 |
| `repo_url` | VARCHAR(500) | 是 | GitHub 链接 | 爬虫 |
| `description` | TEXT | 否 | 仓库简介（英文） | GitHub 页面 / Search API |
| `language` | VARCHAR(50) | 否 | 主要编程语言 | GitHub 页面 / Search API |
| `readme_content` | TEXT | 否 | README 原文（超长会截断，默认 ≤8000 字符） | 爬虫抓取 raw/API |
| `category` | VARCHAR(100) | 否 | AI 技术分类，如 `AI/机器学习`、`DevOps` | AI 分析 |
| `summary_zh` | TEXT | 否 | AI 中文解读（约 200 字内） | AI 分析 |
| `recommend_level` | VARCHAR(20) | 否 | 推荐等级：`S` / `A` / `B` / `C` | AI 分析 |
| `trending_since` | VARCHAR(20) | 否 | 趋势页周期：`daily` / `weekly` / `monthly`，默认 `daily` | 任务参数 |
| `list_type` | VARCHAR(50) | 否 | 榜单维度，见下表，默认 `trending` | 爬虫 |
| `stars` | INTEGER | 否 | Star 数量 | 爬虫 |
| `forks` | INTEGER | 否 | Fork 数量 | 爬虫 |
| `rank` | INTEGER | 否 | 在该榜单中的排名（1 起） | 爬虫 |
| `create_date` | DATE | 是 | **数据归属日期**（北京时间当天，非爬取时刻） | 任务写入 |

### 3.2 `list_type` 榜单维度

| 值 | 中文名 | 含义 |
|----|--------|------|
| `trending` | 趋势榜 | GitHub 官方 Trending 页 |
| `most_starred` | 每日 Star 最多 | Search API：`created:>{1年}` + `sort:stars` |
| `most_forked` | 每日 Fork 最多 | Search API：`pushed:>{1年}` + `sort:forks` |
| `trending_python` | Python 热榜 | Trending 页 `/python` |
| `topic_deep_learning` | 深度学习 | Search API `topic:deep-learning` |
| `topic_machine_learning` | 机器学习 | Search API `topic:machine-learning` |

启用哪些维度由环境变量 `TRENDING_LIST_TYPES` 控制（逗号分隔）。

### 3.3 `recommend_level` 等级含义

| 等级 | 含义 |
|------|------|
| `S` | 极具创新或实用价值，强烈推荐 |
| `A` | 质量较高，值得关注 |
| `B` | 有一定价值，按需了解 |
| `C` | 普通项目，了解即可 |

### 3.4 示例记录

```text
id:              98
platform:        github
repo_name:       huggingface/speech-to-speech
repo_url:        https://github.com/huggingface/speech-to-speech
description:     A low-latency speech agent pipeline...
language:        Python
readme_content:  (约 8000 字符以内的 README 正文)
category:        AI/机器学习
summary_zh:      一个低延迟、模块化的语音代理管道...
recommend_level: S
trending_since:  daily
list_type:       trending_python
stars:           5274
forks:           646
rank:            10
create_date:     2026-07-04
```

---

## 4. 表 `task_log` — 任务执行日志

**一行 = 一次全流程任务**（爬虫 → AI 分析 → 入库 → 推送）的执行记录。

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | INTEGER | 是 | 自增主键 |
| `task_type` | VARCHAR(50) | 是 | `auto_daily`（定时）或 `manual`（手动/API） |
| `execute_time` | DATETIME | 否 | 任务开始时间（服务器本地时间） |
| `status` | VARCHAR(20) | 是 | `running` / `success` / `failed` |
| `error_msg` | TEXT | 否 | 失败时的错误信息，成功时一般为空 |

Dashboard「任务日志」页与 `GET /task/log` 读取此表。

---

## 5. 数据如何写入

全流程在 [`main.py`](../main.py) 的 `run_full_pipeline()` 中：

```
1. task_log 插入一条 status=running
2. crawl_service 抓取各榜单 → 原始仓库列表
3. ai_service 分析（数据库已有 category+summary_zh 的仓库会跳过 AI，直接复用）
4. delete_repos_by_date(今天)   ← 删除当天旧快照
5. bulk_create_repos(新数据)    ← 批量插入当天全部榜单
6. notify_service 飞书/钉钉/企微推送
7. task_log 更新为 success 或 failed
```

要点：

- **按天覆盖**：同一天重复执行任务会**先删后插**，不会累积重复日期数据。
- **历史保留**：其他日期的 `trending_repo` 记录会保留，除非手动清理。
- **无唯一约束**：`(create_date, repo_name, list_type)` 不建唯一索引；正常流程下同一天同一榜单不会重复插入。
- **AI 缓存跨天**：跳过 AI 时按 `repo_name` 查历史最近一条已分析记录，复用 `category` / `summary_zh` / `recommend_level`。

---

## 6. 数据如何读出

| 场景 | 入口 |
|------|------|
| Web Dashboard | `/dashboard` → 调用 `/report/list`、`/report/stats`、`/report/meta` |
| API 查询 | `GET /report/list`（分页、多条件筛选） |
| 统计图表 | `GET /report/stats`（按榜单 / 分类 / 语言聚合） |
| 导出 | `GET /report/export?format=csv` 或 `json` |
| 飞书日报 | `notify_service.build_daily_report()` 读当天全部 `trending_repo` |
| 任务状态 | `GET /task/status`、`GET /task/log` |

常用筛选参数：`date_from` / `date_to`、`list_type`、`language`、`category`、`recommend_level`、`keyword`、`trending_since`。

---

## 7. 常用 SQL 示例

在 SQLite 命令行或 GUI 工具中（路径按实际调整）：

```bash
sqlite3 trending.db
```

```sql
-- 查看各日期数据量
SELECT create_date, COUNT(*) AS cnt
FROM trending_repo
GROUP BY create_date
ORDER BY create_date DESC;

-- 查看某天各榜单数量
SELECT list_type, COUNT(*) AS cnt
FROM trending_repo
WHERE create_date = '2026-07-04'
GROUP BY list_type;

-- 查看某天 S 级推荐
SELECT list_type, rank, repo_name, stars, forks, recommend_level, category
FROM trending_repo
WHERE create_date = '2026-07-04' AND recommend_level = 'S'
ORDER BY list_type, rank;

-- 最近 10 次任务
SELECT id, task_type, execute_time, status, substr(error_msg, 1, 80) AS err
FROM task_log
ORDER BY execute_time DESC
LIMIT 10;
```

---

## 8.  schema 变更与迁移

- 新库：启动时 `init_db()` 自动 `CREATE TABLE`。
- 旧 SQLite 库：启动时 `_migrate_sqlite_columns()` 用 `ALTER TABLE` 补列（如 `list_type`、`stars`、`forks`、`rank`），**不删历史数据**。
- 从旧版升级后，旧记录的 `stars`/`forks`/`rank` 可能为 0，需**重新执行一次任务**以填充新字段。

---

## 9. 容量与隐私

| 项目 | 说明 |
|------|------|
| 体积增长 | 主要来自 `readme_content`（每条约数 KB）；长期运行建议定期备份并监控磁盘 |
| 敏感信息 | 库内**不存** API Key、Webhook、Token；仅业务数据 |
| Git | `*.db`、`data/`、`logs/` 已在 `.gitignore`，勿提交数据库文件 |

---

## 10. 相关文件

| 文件 | 作用 |
|------|------|
| [`db.py`](../db.py) | 模型、连接、建表、SQLite 迁移 |
| [`crud.py`](../crud.py) | 增删改查与统计 |
| [`main.py`](../main.py) | 写入流水线、API 暴露 |
| [`config.py`](../config.py) | `DATABASE_URL`、`TRENDING_LIST_TYPES` 等 |
| [`scripts/backup_db.sh`](../scripts/backup_db.sh) | 备份脚本 |
| [`.env.example`](../.env.example) | 环境变量模板 |
