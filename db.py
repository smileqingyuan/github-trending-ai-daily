"""
数据库连接与 ORM 模型定义
支持 SQLite（默认）与 PostgreSQL（生产环境设置 DATABASE_URL 即可）
"""

from datetime import datetime

from sqlalchemy import Column, Date, DateTime, Integer, String, Text, create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

import config

_connect_args = (
    {"check_same_thread": False} if config.DATABASE_URL.startswith("sqlite") else {}
)

engine = create_engine(
    config.DATABASE_URL,
    connect_args=_connect_args,
    echo=False,
    pool_pre_ping=not config.DATABASE_URL.startswith("sqlite"),
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class TrendingRepo(Base):
    """榜单仓库数据表：每日 GitHub 趋势项目及 AI 分析结果"""

    __tablename__ = "trending_repo"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(20), nullable=False)
    repo_name = Column(String(200), nullable=False)
    repo_url = Column(String(500), nullable=False)
    description = Column(Text, default="")
    language = Column(String(50), default="")
    readme_content = Column(Text, default="")
    category = Column(String(100), default="")
    summary_zh = Column(Text, default="")
    recommend_level = Column(String(20), default="")
    trending_since = Column(String(20), default="daily")
    list_type = Column(String(50), default="trending")
    stars = Column(Integer, default=0)
    forks = Column(Integer, default=0)
    rank = Column(Integer, default=0)
    create_date = Column(Date, nullable=False)


class TaskLog(Base):
    """任务运行日志表"""

    __tablename__ = "task_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_type = Column(String(50), nullable=False)
    execute_time = Column(DateTime, default=datetime.now)
    status = Column(String(20), nullable=False)
    error_msg = Column(Text, default="")


def _migrate_sqlite_columns():
    """SQLite 轻量迁移：为旧库补上新列"""
    if not config.DATABASE_URL.startswith("sqlite"):
        return

    with engine.connect() as conn:
        rows = conn.execute(text("PRAGMA table_info(trending_repo)")).fetchall()
        columns = {row[1] for row in rows}
        if "trending_since" not in columns:
            conn.execute(
                text("ALTER TABLE trending_repo ADD COLUMN trending_since VARCHAR(20) DEFAULT 'daily'")
            )
        if "list_type" not in columns:
            conn.execute(
                text("ALTER TABLE trending_repo ADD COLUMN list_type VARCHAR(50) DEFAULT 'trending'")
            )
        if "stars" not in columns:
            conn.execute(text("ALTER TABLE trending_repo ADD COLUMN stars INTEGER DEFAULT 0"))
        if "forks" not in columns:
            conn.execute(text("ALTER TABLE trending_repo ADD COLUMN forks INTEGER DEFAULT 0"))
        if "rank" not in columns:
            conn.execute(text("ALTER TABLE trending_repo ADD COLUMN rank INTEGER DEFAULT 0"))
        conn.commit()


def init_db():
    """初始化数据库，自动建表并执行轻量迁移"""
    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()


def get_db():
    """获取数据库会话（FastAPI 依赖注入）"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
