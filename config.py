"""
统一配置文件
敏感信息通过环境变量或 .env 文件注入，详见 .env.example
"""

import os

from dotenv import load_dotenv

load_dotenv()


def _get_env(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _get_env_int(key: str, default: int) -> int:
    value = os.getenv(key)
    if value is None or value == "":
        return default
    return int(value)


def _get_env_bool(key: str, default: bool = False) -> bool:
    value = os.getenv(key)
    if value is None or value == "":
        return default
    return value.lower() in ("1", "true", "yes", "on")


# ==================== 应用环境 ====================
APP_ENV = _get_env("APP_ENV", "development")
PUBLIC_BASE_URL = _get_env("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")
API_TOKEN = _get_env("API_TOKEN", "")

# ==================== 数据库配置 ====================
DATABASE_URL = _get_env("DATABASE_URL", "sqlite:///./trending.db")

# ==================== AI 大模型配置 ====================
AI_PROVIDER = _get_env("AI_PROVIDER", "deepseek")

DEEPSEEK_API_KEY = _get_env("DEEPSEEK_API_KEY")
DEEPSEEK_API_URL = _get_env("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")
DEEPSEEK_MODEL = _get_env("DEEPSEEK_MODEL", "deepseek-chat")

OLLAMA_BASE_URL = _get_env("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = _get_env("OLLAMA_MODEL", "llama3")

AI_TIMEOUT = _get_env_int("AI_TIMEOUT", 120)

# ==================== 飞书推送配置 ====================
FEISHU_WEBHOOK = _get_env("FEISHU_WEBHOOK")
FEISHU_SECRET = _get_env("FEISHU_SECRET")
FEISHU_PUSH_DASHBOARD_LINK = _get_env_bool(
    "FEISHU_PUSH_DASHBOARD_LINK",
    default=(APP_ENV == "production"),
)

# ==================== 其他推送渠道（可选） ====================
DINGTALK_WEBHOOK = _get_env("DINGTALK_WEBHOOK")
WECHAT_WEBHOOK = _get_env("WECHAT_WEBHOOK")

# ==================== 定时任务配置 ====================
CRON_HOURS = _get_env("CRON_HOURS", "7,22")
CRON_MINUTE = _get_env_int("CRON_MINUTE", 0)

# ==================== 爬虫配置 ====================
REQUEST_TIMEOUT = _get_env_int("REQUEST_TIMEOUT", 30)
README_MAX_LENGTH = _get_env_int("README_MAX_LENGTH", 8000)
TRENDING_LIMIT = _get_env_int("TRENDING_LIMIT", 10)
TRENDING_SINCE = _get_env("TRENDING_SINCE", "daily")
# Star/Fork 榜 Search API 回溯天数（与 github-trend 一致，默认近 1 年）
GITHUB_SEARCH_LOOKBACK_DAYS = _get_env_int("GITHUB_SEARCH_LOOKBACK_DAYS", 365)

# 多榜单维度（参考 github-trend）：逗号分隔，留空则抓取全部
# trending / most_starred / most_forked / trending_python / topic_deep_learning / topic_machine_learning
TRENDING_LIST_TYPES = _get_env(
    "TRENDING_LIST_TYPES",
    "trending,most_starred,most_forked,trending_python,topic_deep_learning,topic_machine_learning",
)

LIST_TYPE_LABELS = {
    "trending": "趋势榜",
    "most_starred": "每日 Star 最多",
    "most_forked": "每日 Fork 最多",
    "trending_python": "Python 热榜",
    "topic_deep_learning": "深度学习",
    "topic_machine_learning": "机器学习",
}

# 各榜单说明（文档 / API 元数据）
LIST_TYPE_DESCRIPTIONS = {
    "trending": "GitHub 官方趋势页，按日/周/月周期抓取",
    "most_starred": "近一年创建的仓库，按 Star 数量降序 Top N（GitHub Search API）",
    "most_forked": "近一年有推送的仓库，按 Fork 数量降序 Top N（GitHub Search API）",
    "trending_python": "GitHub 趋势页 Python 语言榜",
    "topic_deep_learning": "topic:deep-learning 主题热门仓库",
    "topic_machine_learning": "topic:machine-learning 主题热门仓库",
}

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

GITHUB_API_HEADERS = {
    **REQUEST_HEADERS,
    "Accept": "application/vnd.github.v3+json",
}

GITHUB_TRENDING_URL = _get_env(
    "GITHUB_TRENDING_URL",
    f"https://github.com/trending?since={TRENDING_SINCE}",
)

# ==================== 日志配置 ====================
LOG_FILE = _get_env("LOG_FILE", "logs/app.log")
LOG_LEVEL = _get_env("LOG_LEVEL", "INFO")
LOG_MAX_BYTES = _get_env_int("LOG_MAX_BYTES", 10 * 1024 * 1024)
LOG_BACKUP_COUNT = _get_env_int("LOG_BACKUP_COUNT", 5)

# ==================== 分页默认值 ====================
DEFAULT_PAGE_SIZE = _get_env_int("DEFAULT_PAGE_SIZE", 20)
MAX_PAGE_SIZE = _get_env_int("MAX_PAGE_SIZE", 100)
