"""
爬虫核心模块
负责爬取 GitHub 多维度热榜，并抓取每个仓库的 README 原文
参考：https://github.com/wangqiqi/github-trend
"""

import logging
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

import config

logger = logging.getLogger(__name__)


def _search_lookback_date() -> str:
    """GitHub Search API 日期下限，与 github-trend 一致默认近 1 年"""
    days = config.GITHUB_SEARCH_LOOKBACK_DAYS
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")


def _truncate_readme(content: str) -> str:
    """README 超长自动截断，避免 AI Token 消耗过高"""
    if len(content) <= config.README_MAX_LENGTH:
        return content
    truncated = content[: config.README_MAX_LENGTH]
    return truncated + "\n\n...(README 内容过长，已自动截断)..."


def _safe_request(url: str, timeout: int = None, headers: dict = None) -> requests.Response:
    """封装 HTTP 请求，统一超时和请求头，失败时抛出异常供上层捕获"""
    timeout = timeout or config.REQUEST_TIMEOUT
    req_headers = headers or config.REQUEST_HEADERS
    response = requests.get(url, headers=req_headers, timeout=timeout)
    response.raise_for_status()
    return response


def _parse_count(text: str) -> int:
    """解析 GitHub 页面上的 Star/Fork 数量，如 1,234 / 1.2k / 3.5m"""
    if not text:
        return 0
    raw = text.strip().lower().replace(",", "")
    if not raw or raw == "n/a":
        return 0
    multiplier = 1
    if raw.endswith("k"):
        multiplier = 1000
        raw = raw[:-1]
    elif raw.endswith("m"):
        multiplier = 1_000_000
        raw = raw[:-1]
    try:
        return int(float(raw) * multiplier)
    except ValueError:
        digits = re.sub(r"[^\d.]", "", raw)
        if not digits:
            return 0
        return int(float(digits) * multiplier)


def fetch_github_readme(owner: str, repo: str) -> str:
    """
    获取 GitHub 仓库 README 原文
    依次尝试 main/master 分支，以及 GitHub API 接口
    """
    for branch in ["main", "master", "develop"]:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md"
        try:
            resp = _safe_request(raw_url, timeout=15)
            if resp.text.strip():
                return _truncate_readme(resp.text)
        except Exception:
            continue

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


def _repo_base(
    repo_name: str,
    description: str = "",
    language: str = "",
    stars: int = 0,
    forks: int = 0,
    list_type: str = "trending",
    trending_since: str = "daily",
    rank: int = 0,
    readme_content: str = "",
) -> Dict:
    return {
        "platform": "github",
        "repo_name": repo_name,
        "repo_url": f"https://github.com/{repo_name}",
        "description": description or "",
        "language": language or "",
        "stars": stars,
        "forks": forks,
        "list_type": list_type,
        "trending_since": trending_since,
        "rank": rank,
        "readme_content": readme_content,
    }


def _parse_trending_article(article, rank: int, list_type: str, since: str) -> Optional[Dict]:
    link_tag = article.select_one("h2 a")
    if not link_tag:
        return None

    href = link_tag.get("href", "").strip("/")
    if not href or "/" not in href:
        return None

    parts = href.split("/")
    owner, repo = parts[0], parts[1]
    repo_name = f"{owner}/{repo}"

    desc_tag = article.select_one("p.col-9, p")
    description = desc_tag.get_text(strip=True) if desc_tag else ""

    lang_tag = article.select_one('[itemprop="programmingLanguage"]')
    language = lang_tag.get_text(strip=True) if lang_tag else ""

    stars_tag = article.select_one("a[href$='stargazers']")
    forks_tag = article.select_one("a[href$='forks']")
    stars = _parse_count(stars_tag.get_text(strip=True) if stars_tag else "")
    forks = _parse_count(forks_tag.get_text(strip=True) if forks_tag else "")

    logger.info("抓取 GitHub README: %s [%s]", repo_name, list_type)
    readme_content = fetch_github_readme(owner, repo)

    return _repo_base(
        repo_name=repo_name,
        description=description,
        language=language,
        stars=stars,
        forks=forks,
        list_type=list_type,
        trending_since=since,
        rank=rank,
        readme_content=readme_content,
    )


def crawl_github_trending(
    limit: int = None,
    since: str = None,
    language: str = None,
    list_type: str = "trending",
) -> List[Dict]:
    """
    爬取 GitHub 趋势榜页面
    language: 编程语言 slug，如 python
    """
    limit = limit or config.TRENDING_LIMIT
    since = since or config.TRENDING_SINCE
    if language:
        trending_url = f"https://github.com/trending/{language}?since={since}"
    else:
        trending_url = f"https://github.com/trending?since={since}"

    repos = []
    try:
        logger.info("开始爬取 GitHub 趋势榜: %s", trending_url)
        resp = _safe_request(trending_url)
        soup = BeautifulSoup(resp.text, "html.parser")

        articles = soup.select("article.Box-row") or soup.select(".Box-row")

        for rank, article in enumerate(articles[:limit], start=1):
            try:
                item = _parse_trending_article(article, rank, list_type, since)
                if item:
                    repos.append(item)
            except Exception as e:
                logger.warning("解析 GitHub 单个项目失败，已跳过: %s", e)

        logger.info("GitHub 趋势榜爬取完成 [%s]，共 %d 个项目", list_type, len(repos))
    except Exception as e:
        logger.error("GitHub 趋势榜爬取失败 [%s]: %s", list_type, e)
        raise

    return repos


def _crawl_github_search(
    query: str,
    sort: str,
    list_type: str,
    since: str = "daily",
    limit: int = None,
) -> List[Dict]:
    """
    通过 GitHub Search API 抓取排行仓库
    query 为完整搜索条件，不再自动追加 created 过滤（由调用方指定）
    """
    limit = limit or config.TRENDING_LIMIT
    url = (
        f"https://api.github.com/search/repositories"
        f"?q={quote(query)}&sort={sort}&order=desc&per_page={limit}"
    )

    repos = []
    try:
        logger.info("开始 GitHub API 搜索 [%s]: %s", list_type, url)
        resp = _safe_request(url, timeout=20, headers=config.GITHUB_API_HEADERS)
        data = resp.json()
        if "items" not in data:
            message = data.get("message", "未知错误")
            logger.warning("GitHub API 响应异常 [%s]: %s", list_type, message)
            if "rate limit" in message.lower():
                logger.warning("GitHub API 频率受限，可配置 GITHUB_TOKEN 提高限额")
            return []

        for rank, item in enumerate(data.get("items", [])[:limit], start=1):
            repo_name = item.get("full_name", "")
            if not repo_name:
                continue
            owner, repo = repo_name.split("/", 1)
            logger.info("抓取 GitHub README: %s [%s]", repo_name, list_type)
            readme_content = fetch_github_readme(owner, repo)
            repos.append(
                _repo_base(
                    repo_name=repo_name,
                    description=item.get("description") or "",
                    language=item.get("language") or "",
                    stars=int(item.get("stargazers_count") or 0),
                    forks=int(item.get("forks_count") or 0),
                    list_type=list_type,
                    trending_since=since,
                    rank=rank,
                    readme_content=readme_content,
                )
            )

        logger.info("GitHub API 搜索完成 [%s]，共 %d 个项目", list_type, len(repos))
    except Exception as e:
        logger.error("GitHub API 搜索失败 [%s]: %s", list_type, e)

    return repos


def crawl_most_starred(limit: int = None, since: str = None) -> List[Dict]:
    """
    每日 Star 最多的仓库
    参考 github-trend：近一年创建的仓库，按 Star 数量降序 Top N
    API: q=created:>{date}&sort=stars&order=desc
    """
    lookback = _search_lookback_date()
    return _crawl_github_search(
        query=f"created:>{lookback}",
        sort="stars",
        list_type="most_starred",
        since=since or config.TRENDING_SINCE,
        limit=limit,
    )


def crawl_most_forked(limit: int = None, since: str = None) -> List[Dict]:
    """
    每日 Fork 最多的仓库
    参考 github-trend：近一年有推送的仓库，按 Fork 数量降序 Top N
    API: q=pushed:>{date}&sort=forks&order=desc
    """
    lookback = _search_lookback_date()
    return _crawl_github_search(
        query=f"pushed:>{lookback}",
        sort="forks",
        list_type="most_forked",
        since=since or config.TRENDING_SINCE,
        limit=limit,
    )


def crawl_topic_repos(topic: str, list_type: str, limit: int = None, since: str = None) -> List[Dict]:
    """按 topic 抓取热门仓库（深度学习 / 机器学习等）"""
    lookback = _search_lookback_date()
    return _crawl_github_search(
        query=f"topic:{topic}+pushed:>{lookback}",
        sort="stars",
        list_type=list_type,
        since=since or config.TRENDING_SINCE,
        limit=limit,
    )


def _enabled_list_types() -> List[str]:
    raw = config.TRENDING_LIST_TYPES.strip()
    if not raw:
        return list(config.LIST_TYPE_LABELS.keys())
    return [item.strip() for item in raw.split(",") if item.strip()]


def crawl_all_dimensions(since: str = None) -> List[Dict]:
    """
    爬取全部启用的榜单维度
    同一仓库出现在多个榜单时保留多条记录（list_type 不同）
    """
    since = since or config.TRENDING_SINCE
    all_repos: List[Dict] = []
    enabled = _enabled_list_types()

    crawlers = {
        "trending": lambda: crawl_github_trending(since=since, list_type="trending"),
        "most_starred": lambda: crawl_most_starred(since=since),
        "most_forked": lambda: crawl_most_forked(since=since),
        "trending_python": lambda: crawl_github_trending(
            since=since, language="python", list_type="trending_python"
        ),
        "topic_deep_learning": lambda: crawl_topic_repos(
            "deep-learning", "topic_deep_learning", since=since
        ),
        "topic_machine_learning": lambda: crawl_topic_repos(
            "machine-learning", "topic_machine_learning", since=since
        ),
    }

    for list_type in enabled:
        crawl_fn = crawlers.get(list_type)
        if not crawl_fn:
            logger.warning("未知榜单类型，已跳过: %s", list_type)
            continue
        try:
            repos = crawl_fn()
            all_repos.extend(repos)
            logger.info("榜单 %s 完成，获取 %d 条", list_type, len(repos))
        except Exception as e:
            logger.error("榜单 %s 爬取异常，已跳过: %s", list_type, e)

    logger.info("全部榜单爬取完成，合计 %d 条记录", len(all_repos))
    return all_repos


def crawl_all_platforms(since: str = None) -> List[Dict]:
    """兼容旧接口：爬取全部榜单维度"""
    try:
        return crawl_all_dimensions(since=since)
    except Exception as e:
        logger.error("GitHub 爬取异常: %s", e)
        return []
