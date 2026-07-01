"""
数据库连接与 ORM 模型定义
使用 SQLite + SQLAlchemy，启动时自动建表，无需手动初始化
"""

from datetime import datetime

from sqlalchemy import Column, Date, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

import config

# 创建数据库引擎（SQLite 本地文件）
engine = create_engine(
    config.DATABASE_URL,
    connect_args={"check_same_thread": False},  # SQLite 多线程兼容
    echo=False,
)

# 会话工厂：业务层通过 get_db() 获取数据库会话
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# ORM 基类
Base = declarative_base()


class TrendingRepo(Base):
    """
    表1：trending_repo 榜单仓库数据表
    存储每日爬取的 GitHub 趋势项目及 AI 分析结果
    """

    __tablename__ = "trending_repo"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    platform = Column(String(20), nullable=False, comment="来源平台：github")
    repo_name = Column(String(200), nullable=False, comment="仓库名称，如 owner/repo")
    repo_url = Column(String(500), nullable=False, comment="仓库主页地址")
    description = Column(Text, default="", comment="榜单页原始简介")
    language = Column(String(50), default="", comment="编程语言")
    readme_content = Column(Text, default="", comment="README 原文（超长已截断）")
    category = Column(String(100), default="", comment="AI 技术分类")
    summary_zh = Column(Text, default="", comment="AI 中文解读")
    recommend_level = Column(String(20), default="", comment="AI 推荐等级：S/A/B/C")
    create_date = Column(Date, nullable=False, comment="榜单日期（北京时间）")


class TaskLog(Base):
    """
    表2：task_log 任务运行日志表
    记录每次爬虫+AI+推送任务的执行状态
    """

    __tablename__ = "task_log"

    id = Column(Integer, primary_key=True, autoincrement=True, comment="主键ID")
    task_type = Column(String(50), nullable=False, comment="任务类型：auto_daily / manual")
    execute_time = Column(DateTime, default=datetime.now, comment="执行时间")
    status = Column(String(20), nullable=False, comment="执行状态：running / success / failed")
    error_msg = Column(Text, default="", comment="失败时的错误信息")


def init_db():
    """初始化数据库，自动创建所有数据表（表不存在时才创建）"""
    Base.metadata.create_all(bind=engine)


def get_db():
    """
    获取数据库会话（生成器模式，供 FastAPI 依赖注入使用）
    使用完毕后自动关闭连接
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
