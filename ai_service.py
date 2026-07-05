"""
AI 分析核心模块
对爬取的仓库进行翻译、分类、解读、推荐等级评级
支持 DeepSeek 在线 API 和 Ollama 本地大模型切换
"""

import json
import logging
import re
from typing import Dict, List, Optional, Tuple

import requests

import config

logger = logging.getLogger(__name__)

# ==================== 固定 AI 提示词 ====================
# 强制 AI 返回结构化 JSON，杜绝乱返回纯文本
SYSTEM_PROMPT = """你是一位资深开源项目分析师。请根据用户提供的开源项目信息，输出严格 JSON 格式分析结果。

输出格式要求（必须是合法 JSON，不要包含 markdown 代码块）：
{
  "category": "技术分类（如：AI/机器学习、Web开发、DevOps、数据库、工具库等）",
  "summary_zh": "200字以内的中文核心功能解读，通俗易懂",
  "recommend_level": "推荐等级，只能是 S/A/B/C 之一"
}

推荐等级标准：
- S：极具创新或实用价值，强烈推荐关注
- A：质量较高，值得关注和学习
- B：有一定价值，可按需了解
- C：普通项目，了解即可

注意：只返回 JSON，不要有其他文字。"""


def _build_user_prompt(repo: Dict) -> str:
    """构建单个项目的 AI 分析用户提示词"""
    readme_preview = repo.get("readme_content", "")[:3000]  # 再截一层，控制 Token
    return f"""请分析以下开源项目：

【平台】{repo.get('platform', '')}
【仓库名】{repo.get('repo_name', '')}
【原始简介】{repo.get('description', '无')}
【编程语言】{repo.get('language', '未知')}
【README 内容】
{readme_preview if readme_preview else '（无 README 内容）'}
"""


def _extract_json(text: str) -> Dict:
    """
    从 AI 返回文本中提取 JSON
    兼容 AI 偶尔包裹 markdown 代码块的情况
    """
    text = text.strip()

    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试提取 ```json ... ``` 代码块
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 尝试提取第一个 { ... } 块
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    raise ValueError(f"无法解析 AI 返回的 JSON: {text[:200]}")


def _call_deepseek(prompt: str) -> str:
    """调用 DeepSeek 在线 API"""
    headers = {
        "Authorization": f"Bearer {config.DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
        "response_format": {"type": "json_object"},  # 强制 JSON 模式
    }

    resp = requests.post(
        config.DEEPSEEK_API_URL,
        headers=headers,
        json=payload,
        timeout=config.AI_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def _call_ollama(prompt: str) -> str:
    """调用 Ollama 本地大模型（config.AI_PROVIDER = ollama 时使用）"""
    url = f"{config.OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": config.OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "format": "json",  # Ollama 支持 JSON 格式输出
    }

    resp = requests.post(url, json=payload, timeout=config.AI_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return data["message"]["content"]


def _call_ai(prompt: str) -> str:
    """根据 config.AI_PROVIDER 配置，路由到对应的 AI 后端"""
    if config.AI_PROVIDER == "ollama":
        return _call_ollama(prompt)
    return _call_deepseek(prompt)


def _validate_result(result: Dict) -> Dict:
    """校验并规范化 AI 返回的结构化 JSON"""
    category = str(result.get("category", "未分类")).strip()
    summary_zh = str(result.get("summary_zh", "暂无解读")).strip()
    recommend_level = str(result.get("recommend_level", "B")).strip().upper()

    # 推荐等级只允许 S/A/B/C
    if recommend_level not in ("S", "A", "B", "C"):
        recommend_level = "B"

    return {
        "category": category,
        "summary_zh": summary_zh,
        "recommend_level": recommend_level,
    }


def analyze_single_repo(repo: Dict) -> Dict:
    """
    对单个仓库进行 AI 分析
    失败时返回默认值，不中断整体流程
    """
    repo_name = repo.get("repo_name", "unknown")
    try:
        logger.info("AI 分析项目: %s", repo_name)
        prompt = _build_user_prompt(repo)
        raw_response = _call_ai(prompt)
        parsed = _extract_json(raw_response)
        validated = _validate_result(parsed)
        logger.info("AI 分析完成: %s -> %s", repo_name, validated["recommend_level"])
        return validated
    except Exception as e:
        logger.error("AI 分析失败 %s: %s", repo_name, e)
        return {
            "category": "未分类",
            "summary_zh": f"AI 分析失败: {str(e)[:100]}",
            "recommend_level": "C",
        }


def analyze_repos_batch(repos: List[Dict]) -> List[Dict]:
    """
    批量 AI 分析仓库列表
    逐个分析（同步方式，新手易调试），将 AI 结果合并到原数据中
    """
    analyzed = []
    for repo in repos:
        ai_result = analyze_single_repo(repo)
        merged = {**repo, **ai_result}
        analyzed.append(merged)
    logger.info("批量 AI 分析完成，共 %d 个项目", len(analyzed))
    return analyzed


def analyze_repos_with_cache(db, repos: List[Dict]) -> Tuple[List[Dict], int]:
    """
    批量分析：数据库中已有 AI 结果的仓库跳过分析，直接复用
    返回 (分析结果列表, 跳过数量)
    """
    from crud import get_latest_analyzed_repo

    result: List[Optional[Dict]] = [None] * len(repos)
    repos_for_ai: List[Dict] = []
    ai_indices: List[int] = []
    skipped_count = 0

    for index, repo in enumerate(repos):
        existing = get_latest_analyzed_repo(db, repo["repo_name"])
        if existing:
            result[index] = {
                **repo,
                "category": existing.category,
                "summary_zh": existing.summary_zh,
                "recommend_level": existing.recommend_level,
            }
            skipped_count += 1
            logger.info("跳过 AI 分析（已有记录）: %s", repo["repo_name"])
        else:
            repos_for_ai.append(repo)
            ai_indices.append(index)

    if repos_for_ai:
        analyzed_batch = analyze_repos_batch(repos_for_ai)
        for index, analyzed_repo in zip(ai_indices, analyzed_batch):
            result[index] = analyzed_repo

    logger.info(
        "AI 分析完成：共 %d 个，跳过 %d 个，新分析 %d 个",
        len(repos),
        skipped_count,
        len(repos_for_ai),
    )
    return [item for item in result if item is not None], skipped_count
