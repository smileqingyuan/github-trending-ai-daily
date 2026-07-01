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

# ==================== 数据库配置 ====================
# SQLite 数据库文件路径（相对项目根目录，开箱即用无需安装数据库）
DATABASE_URL = _get_env("DATABASE_URL", "sqlite:///./trending.db")

# ==================== AI 大模型配置 ====================
# AI 提供商切换：deepseek（在线API）或 ollama（本地大模型）
AI_PROVIDER = _get_env("AI_PROVIDER", "deepseek")

# DeepSeek 在线 API 配置（https://platform.deepseek.com 申请密钥）
DEEPSEEK_API_KEY = _get_env("DEEPSEEK_API_KEY")
DEEPSEEK_API_URL = _get_env("DEEPSEEK_API_URL", "https://api.deepseek.com/chat/completions")
DEEPSEEK_MODEL = _get_env("DEEPSEEK_MODEL", "deepseek-chat")

# Ollama 本地大模型配置（AI_PROVIDER 设为 ollama 时生效）
OLLAMA_BASE_URL = _get_env("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = _get_env("OLLAMA_MODEL", "llama3")

# AI 请求超时时间（秒）
AI_TIMEOUT = _get_env_int("AI_TIMEOUT", 120)

# ==================== 飞书推送配置 ====================
# 飞书群机器人 Webhook（飞书群 -> 设置 -> 群机器人 -> 添加机器人 -> 自定义机器人）
FEISHU_WEBHOOK = _get_env("FEISHU_WEBHOOK")

# 飞书机器人签名校验密钥（创建机器人时若启用了「签名校验」则填写；未启用留空即可）
FEISHU_SECRET = _get_env("FEISHU_SECRET")

# ==================== 定时任务配置 ====================
# 每日自动执行时间（北京时间，24小时制）
CRON_HOUR = _get_env_int("CRON_HOUR", 8)
CRON_MINUTE = _get_env_int("CRON_MINUTE", 0)

# ==================== 爬虫配置 ====================
# HTTP 请求超时时间（秒）
REQUEST_TIMEOUT = _get_env_int("REQUEST_TIMEOUT", 30)

# README 最大字符数，超出部分自动截断，避免 AI Token 消耗过高
README_MAX_LENGTH = _get_env_int("README_MAX_LENGTH", 8000)

# GitHub 趋势榜最多爬取的项目数量
TRENDING_LIMIT = _get_env_int("TRENDING_LIMIT", 15)

# 请求头，模拟浏览器访问，降低被反爬拦截概率
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# GitHub 趋势榜地址（日榜）
GITHUB_TRENDING_URL = _get_env(
    "GITHUB_TRENDING_URL",
    "https://github.com/trending?since=daily",
)

# ==================== 日志配置 ====================
LOG_FILE = _get_env("LOG_FILE", "logs/app.log")
LOG_LEVEL = _get_env("LOG_LEVEL", "INFO")
