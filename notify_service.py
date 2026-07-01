"""
消息推送核心模块
生成结构化 Markdown 日报，推送到飞书群机器人 Webhook
"""

import base64
import hashlib
import hmac
import logging
import time
from datetime import date
from typing import List

import requests
from sqlalchemy.orm import Session

import config
import crud
from db import TrendingRepo

logger = logging.getLogger(__name__)

# 推荐等级对应的展示 emoji
LEVEL_EMOJI = {
    "S": "🔥",
    "A": "⭐",
    "B": "📌",
    "C": "💡",
}


def _format_repo_item(repo: TrendingRepo) -> str:
    """格式化单个仓库为 Markdown 条目"""
    emoji = LEVEL_EMOJI.get(repo.recommend_level, "📌")
    lines = [
        f"### {emoji} [{repo.repo_name}]({repo.repo_url})",
        f"- **分类**：{repo.category or '未分类'}",
        f"- **语言**：{repo.language or '未知'}",
        f"- **推荐等级**：{repo.recommend_level or 'B'}",
        f"- **解读**：{repo.summary_zh or repo.description or '暂无'}",
        "",
    ]
    return "\n".join(lines)


def build_daily_report(repos: List[TrendingRepo], report_date: date) -> str:
    """构建每日 Markdown 日报正文"""
    date_str = report_date.strftime("%Y-%m-%d")
    github_repos = [r for r in repos if r.platform == "github"]

    lines = [
        f"# 📊 GitHub Trending AI 日报",
        f"",
        f"**日期**：{date_str}",
        f"**项目数**：{len(github_repos)}",
        f"",
        f"---",
        f"",
        f"## 🐙 GitHub 趋势榜 Top {len(github_repos)}",
        f"",
    ]

    if github_repos:
        # 按推荐等级排序：S > A > B > C
        level_order = {"S": 0, "A": 1, "B": 2, "C": 3}
        github_repos.sort(key=lambda r: level_order.get(r.recommend_level, 9))
        for repo in github_repos:
            lines.append(_format_repo_item(repo))
    else:
        lines.append("> 今日暂无 GitHub 趋势数据\n")

    lines.extend([
        f"---",
        f"",
        f"> 🤖 由 Trending AI Bot 自动生成 | 推荐等级：S=强烈推荐 A=值得关注 B=按需了解 C=了解即可",
    ])

    return "\n".join(lines)


def _build_feishu_sign(timestamp: str, secret: str) -> str:
    """生成飞书机器人 Webhook 签名校验（仅启用签名校验时需要）"""
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def send_feishu_markdown(title: str, content: str) -> bool:
    """
    发送 Markdown 消息到飞书群机器人
    使用飞书 interactive 卡片 + lark_md 格式，返回 True 表示推送成功
    """
    if not config.FEISHU_WEBHOOK or "your-hook-id-here" in config.FEISHU_WEBHOOK:
        logger.warning("飞书 Webhook 未配置，跳过推送")
        return False

    # 飞书 interactive 卡片消息体
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": [
                {"tag": "markdown", "content": content},
            ],
        },
    }

    # 若机器人启用了签名校验，需附加 timestamp 和 sign
    if config.FEISHU_SECRET:
        timestamp = str(int(time.time()))
        payload["timestamp"] = timestamp
        payload["sign"] = _build_feishu_sign(timestamp, config.FEISHU_SECRET)

    try:
        resp = requests.post(
            config.FEISHU_WEBHOOK,
            json=payload,
            timeout=config.REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        result = resp.json()

        # 飞书成功响应：{"code": 0, "msg": "success"}
        if result.get("code") == 0:
            logger.info("飞书推送成功")
            return True
        else:
            logger.error("飞书推送失败: %s", result.get("msg", "未知错误"))
            return False

    except Exception as e:
        logger.error("飞书推送异常: %s", e)
        return False


def push_daily_report(db: Session, report_date: date) -> bool:
    """
    查询当日数据，生成日报并推送到飞书
    飞书卡片内容有长度限制，超长时自动截断
    """
    repos = crud.get_repos_by_date(db, report_date)
    if not repos:
        logger.warning("日期 %s 无数据，跳过推送", report_date)
        return False

    title = f"Trending AI 日报 {report_date.strftime('%Y-%m-%d')}"
    content = build_daily_report(repos, report_date)

    # 飞书卡片内容长度限制，超出截断
    max_length = 18000
    if len(content) > max_length:
        content = content[:max_length] + "\n\n...(内容过长，已截断，请通过 API 查看完整日报)..."

    return send_feishu_markdown(title, content)
