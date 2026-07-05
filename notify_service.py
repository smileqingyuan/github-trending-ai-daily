"""
消息推送核心模块
生成结构化 Markdown 日报，推送到飞书 / 钉钉 / 企业微信 Webhook
"""

import base64
import hashlib
import hmac
import logging
import time
from datetime import date
from typing import Dict, List, Optional

import requests
from sqlalchemy.orm import Session

import config
import crud
from db import TrendingRepo

logger = logging.getLogger(__name__)

LEVEL_EMOJI = {
    "S": "🔥",
    "A": "⭐",
    "B": "📌",
    "C": "💡",
}

LIST_TYPE_ORDER = [
    "trending",
    "most_starred",
    "most_forked",
    "trending_python",
    "topic_deep_learning",
    "topic_machine_learning",
]


def _format_stars_forks(stars: int, forks: int) -> str:
    parts = []
    if stars:
        parts.append(f"⭐ {stars:,}")
    if forks:
        parts.append(f"🍴 {forks:,}")
    return " · ".join(parts) if parts else ""


def _format_repo_item(repo: TrendingRepo) -> str:
    emoji = LEVEL_EMOJI.get(repo.recommend_level, "📌")
    metrics = _format_stars_forks(repo.stars or 0, repo.forks or 0)
    lines = [
        f"### {emoji} [{repo.repo_name}]({repo.repo_url})",
        f"- **分类**：{repo.category or '未分类'}",
        f"- **语言**：{repo.language or '未知'}",
        f"- **推荐等级**：{repo.recommend_level or 'B'}",
    ]
    if metrics:
        lines.append(f"- **数据**：{metrics}")
    lines.extend([
        f"- **解读**：{repo.summary_zh or repo.description or '暂无'}",
        "",
    ])
    return "\n".join(lines)


def _group_repos_by_list_type(repos: List[TrendingRepo]) -> Dict[str, List[TrendingRepo]]:
    grouped: Dict[str, List[TrendingRepo]] = {}
    for repo in repos:
        if repo.platform != "github":
            continue
        key = repo.list_type or "trending"
        grouped.setdefault(key, []).append(repo)

    level_order = {"S": 0, "A": 1, "B": 2, "C": 3}
    for items in grouped.values():
        items.sort(key=lambda r: (r.rank or 999, level_order.get(r.recommend_level, 9)))
    return grouped


def build_daily_report(repos: List[TrendingRepo], report_date: date) -> str:
    date_str = report_date.strftime("%Y-%m-%d")
    grouped = _group_repos_by_list_type(repos)
    github_count = sum(len(items) for items in grouped.values())

    lines = [
        "# 📊 GitHub Trending AI 日报",
        "",
        f"**日期**：{date_str}",
        f"**项目数**：{github_count}",
        "",
        "---",
        "",
    ]

    ordered_types = [t for t in LIST_TYPE_ORDER if t in grouped]
    for key in grouped:
        if key not in ordered_types:
            ordered_types.append(key)

    if not ordered_types:
        lines.append("> 今日暂无 GitHub 数据\n")
    else:
        for list_type in ordered_types:
            items = grouped[list_type]
            label = config.LIST_TYPE_LABELS.get(list_type, list_type)
            lines.extend([
                f"## {label} Top {len(items)}",
                "",
            ])
            for repo in items:
                lines.append(_format_repo_item(repo))

    lines.extend([
        "---",
        "",
        "> 🤖 由 Trending AI Bot 自动生成 | 推荐等级：S=强烈推荐 A=值得关注 B=按需了解 C=了解即可",
    ])

    if config.FEISHU_PUSH_DASHBOARD_LINK:
        dashboard_url = f"{config.PUBLIC_BASE_URL}/dashboard?date={date_str}"
        lines.extend([
            "",
            f"📎 **[在线查看完整日报]({dashboard_url})**",
        ])

    return "\n".join(lines)


def _build_feishu_sign(timestamp: str, secret: str) -> str:
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def send_feishu_markdown(title: str, content: str) -> bool:
    if not config.FEISHU_WEBHOOK or "your-hook-id-here" in config.FEISHU_WEBHOOK:
        logger.warning("飞书 Webhook 未配置，跳过推送")
        return False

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
        if result.get("code") == 0:
            logger.info("飞书推送成功")
            return True
        logger.error("飞书推送失败: %s", result.get("msg", "未知错误"))
        return False
    except Exception as e:
        logger.error("飞书推送异常: %s", e)
        return False


def send_dingtalk_markdown(title: str, content: str) -> bool:
    if not config.DINGTALK_WEBHOOK:
        return False

    payload = {
        "msgtype": "markdown",
        "markdown": {
            "title": title,
            "text": f"### {title}\n\n{content[:18000]}",
        },
    }
    try:
        resp = requests.post(config.DINGTALK_WEBHOOK, json=payload, timeout=config.REQUEST_TIMEOUT)
        resp.raise_for_status()
        result = resp.json()
        if result.get("errcode") == 0:
            logger.info("钉钉推送成功")
            return True
        logger.error("钉钉推送失败: %s", result.get("errmsg", "未知错误"))
        return False
    except Exception as e:
        logger.error("钉钉推送异常: %s", e)
        return False


def send_wechat_markdown(title: str, content: str) -> bool:
    if not config.WECHAT_WEBHOOK:
        return False

    payload = {
        "msgtype": "markdown",
        "markdown": {
            "content": f"### {title}\n\n{content[:18000]}",
        },
    }
    try:
        resp = requests.post(config.WECHAT_WEBHOOK, json=payload, timeout=config.REQUEST_TIMEOUT)
        resp.raise_for_status()
        result = resp.json()
        if result.get("errcode") == 0:
            logger.info("企业微信推送成功")
            return True
        logger.error("企业微信推送失败: %s", result.get("errmsg", "未知错误"))
        return False
    except Exception as e:
        logger.error("企业微信推送异常: %s", e)
        return False


def push_to_all_channels(title: str, content: str) -> dict:
    max_length = 18000
    if len(content) > max_length:
        content = content[:max_length] + "\n\n...(内容过长，已截断)..."

    return {
        "feishu": send_feishu_markdown(title, content),
        "dingtalk": send_dingtalk_markdown(title, content),
        "wechat": send_wechat_markdown(title, content),
    }


def push_daily_report(db: Session, report_date: date) -> bool:
    repos = crud.get_repos_by_date(db, report_date)
    if not repos:
        logger.warning("日期 %s 无数据，跳过推送", report_date)
        return False

    title = f"Trending AI 日报 {report_date.strftime('%Y-%m-%d')}"
    content = build_daily_report(repos, report_date)
    results = push_to_all_channels(title, content)
    return any(results.values())


def send_task_failure_alert(task_type: str, error_msg: str, task_log_id: Optional[int] = None) -> bool:
    if not config.FEISHU_WEBHOOK:
        return False

    lines = [
        "## ⚠️ Trending AI 任务执行失败",
        "",
        f"- **任务类型**：{task_type}",
        f"- **日志 ID**：{task_log_id or '-'}",
        f"- **错误信息**：{error_msg[:500]}",
    ]
    if config.FEISHU_PUSH_DASHBOARD_LINK:
        lines.append(f"- **日志页面**：{config.PUBLIC_BASE_URL}/dashboard")

    title = "Trending AI 任务失败告警"
    content = "\n".join(lines)
    results = push_to_all_channels(title, content)
    return any(results.values())
