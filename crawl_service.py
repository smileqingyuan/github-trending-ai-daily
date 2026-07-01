"""
爬虫核心模块
负责爬取 GitHub 日趋势榜，并抓取每个仓库的 README 原文
"""

import logging
from typing import Dict, List

import requests
from bs4 import BeautifulSoup

import config

logger = logging.getLogger(__name__)


def _truncate_readme(content: str) -> str:
    """README 超长自动截断，避免 AI Token 消耗过高"""
    if len(content) <= config.README_MAX_LENGTH:
        return content
    truncated = content[: config.README_MAX_LENGTH]
    return truncated + "\n\n...(README 内容过长，已自动截断)..."


def _safe_request(url: str, timeout: int = None) -> requests.Response:
    """封装 HTTP 请求，统一超时和请求头，失败时抛出异常供上层捕获"""
    timeout = timeout or config.REQUEST_TIMEOUT
    response = requests.get(url, headers=config.REQUEST_HEADERS, timeout=timeout)
    response.raise_for_status()
    return response


def fetch_github_readme(owner: str, repo: str) -> str:
    """
    获取 GitHub 仓库 README 原文
    依次尝试 main/master 分支，以及 GitHub API 接口
    """
    # 方式1：直接访问 raw 文件（速度快，无需 Token）
    for branch in ["main", "master", "develop"]:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md"
        try:
            resp = _safe_request(raw_url, timeout=15)
            if resp.text.strip():
                return _truncate_readme(resp.text)
        except Exception:
            continue

    # 方式2：GitHub 官方 API（部分仓库只有此方式可获取）
    api_url = f"https://api.github.com/repos/{owner}/{repo}/readme"
    try:
        resp = _safe_request(api_url, timeout=15)
        import base64

        data = resp.json()
        content = base64.b64decode(data.get("content", "")).decode("utf-8", errors="ignore")
        if content.strip():
            return _truncate_readme(content)
    except Exception as e:
        logger.warning("GitHub README 获取失败 %s/%s: %s", owner, repo, e)

    return ""


def crawl_github_trending(limit: int = None) -> List[Dict]:
    """
    爬取 GitHub 日趋势榜
    返回列表，每项包含：platform, repo_name, repo_url, description, language
    """
    limit = limit or config.TRENDING_LIMIT
    repos = []

    try:
        logger.info("开始爬取 GitHub 趋势榜: %s", config.GITHUB_TRENDING_URL)
        resp = _safe_request(config.GITHUB_TRENDING_URL)
        soup = BeautifulSoup(resp.text, "html.parser")

        # GitHub 趋势页每行是一个 article.Box-row
        articles = soup.select("article.Box-row")
        if not articles:
            # 兼容旧版页面结构
            articles = soup.select(".Box-row")

        for article in articles[:limit]:
            try:
                # 仓库名链接：h2 > a，格式如 /owner/repo
                link_tag = article.select_one("h2 a")
                if not link_tag:
                    continue

                href = link_tag.get("href", "").strip("/")
                if not href or "/" not in href:
                    continue

                parts = href.split("/")
                owner, repo = parts[0], parts[1]
                repo_name = f"{owner}/{repo}"
                repo_url = f"https://github.com/{repo_name}"

                # 原始简介
                desc_tag = article.select_one("p.col-9, p")
                description = desc_tag.get_text(strip=True) if desc_tag else ""

                # 编程语言
                lang_tag = article.select_one('[itemprop="programmingLanguage"]')
                language = lang_tag.get_text(strip=True) if lang_tag else ""

                # 抓取 README 原文
                logger.info("抓取 GitHub README: %s", repo_name)
                readme_content = fetch_github_readme(owner, repo)

                repos.append(
                    {
                        "platform": "github",
                        "repo_name": repo_name,
                        "repo_url": repo_url,
                        "description": description,
                        "language": language,
                        "readme_content": readme_content,
                    }
                )
            except Exception as e:
                logger.warning("解析 GitHub 单个项目失败，已跳过: %s", e)
                continue

        logger.info("GitHub 趋势榜爬取完成，共 %d 个项目", len(repos))

    except Exception as e:
        logger.error("GitHub 趋势榜爬取失败: %s", e)
        raise

    return repos


def crawl_all_platforms() -> List[Dict]:
    """爬取 GitHub 趋势榜，失败时记录日志并返回空列表"""
    try:
        return crawl_github_trending()
    except Exception as e:
        logger.error("GitHub 爬取异常，已跳过: %s", e)
        return []
