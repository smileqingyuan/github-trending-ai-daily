# Trending AI Bot

GitHub 多维度热榜爬虫 + DeepSeek AI 分析 + 飞书日报推送 + Web Dashboard。

## 数据持久化（SQLite）

| 宿主机目录 | 容器路径 | 说明 |
|-----------|---------|------|
| `./data` | `/app/data/trending.db` | SQLite 数据库（核心数据） |
| `./logs` | `/app/logs` | 应用日志 |
| `./backups` | `/app/backups` | 数据库备份（建议配置定时任务） |

**重要**：卸载应用前请备份 `data/trending.db`；容器重建不会丢失数据，但删除数据目录会丢失全部历史。

## 访问地址

- Dashboard：`http://<服务器IP>:<端口>/dashboard`
- API 文档：`http://<服务器IP>:<端口>/docs`
- 健康检查：`http://<服务器IP>:<端口>/`

## 手动触发任务

```bash
curl -X POST "http://<服务器IP>:<端口>/task/run" \
  -H "Authorization: Bearer <API_TOKEN>"
```

`API_TOKEN` 在安装时配置；留空则无需鉴权（不推荐生产环境）。
