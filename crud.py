"""
数据库增删改查封装
业务层直接调用本模块函数，无需编写原生 SQL
"""

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from db import TaskLog, TrendingRepo


# ==================== trending_repo 表操作 ====================


def delete_repos_by_date(db: Session, target_date: date) -> int:
    """
    删除指定日期的所有榜单数据
    用于同一天重复执行任务时，先清理旧数据再写入新数据
    """
    count = db.query(TrendingRepo).filter(TrendingRepo.create_date == target_date).delete()
    db.commit()
    return count


def create_repo(db: Session, repo_data: dict) -> TrendingRepo:
    """插入单条仓库记录"""
    repo = TrendingRepo(**repo_data)
    db.add(repo)
    db.commit()
    db.refresh(repo)
    return repo


def bulk_create_repos(db: Session, repos_data: List[dict]) -> int:
    """批量插入仓库记录，返回插入条数"""
    if not repos_data:
        return 0
    objects = [TrendingRepo(**item) for item in repos_data]
    db.add_all(objects)
    db.commit()
    return len(objects)


def get_repos_by_date(db: Session, target_date: date) -> List[TrendingRepo]:
    """按日期查询当日所有榜单仓库，按平台和推荐等级排序"""
    return search_repos(db, target_date=target_date)


def search_repos(
    db: Session,
    target_date: Optional[date] = None,
    language: Optional[str] = None,
    category: Optional[str] = None,
    recommend_level: Optional[str] = None,
    keyword: Optional[str] = None,
) -> List[TrendingRepo]:
    """多条件查询榜单仓库"""
    query = db.query(TrendingRepo)

    if target_date:
        query = query.filter(TrendingRepo.create_date == target_date)
    if language:
        query = query.filter(TrendingRepo.language == language)
    if category:
        query = query.filter(TrendingRepo.category == category)
    if recommend_level:
        query = query.filter(TrendingRepo.recommend_level == recommend_level.upper())
    if keyword:
        like_pattern = f"%{keyword.strip()}%"
        query = query.filter(
            (TrendingRepo.repo_name.ilike(like_pattern))
            | (TrendingRepo.description.ilike(like_pattern))
            | (TrendingRepo.summary_zh.ilike(like_pattern))
        )

    return query.order_by(
        TrendingRepo.create_date.desc(),
        TrendingRepo.recommend_level,
        TrendingRepo.repo_name,
    ).all()


def get_available_dates(db: Session) -> List[date]:
    """获取已有日报的日期列表（倒序）"""
    rows = (
        db.query(TrendingRepo.create_date)
        .distinct()
        .order_by(TrendingRepo.create_date.desc())
        .all()
    )
    return [row[0] for row in rows]


def get_distinct_languages(db: Session, target_date: Optional[date] = None) -> List[str]:
    """获取可选编程语言"""
    query = db.query(TrendingRepo.language).filter(TrendingRepo.language != "")
    if target_date:
        query = query.filter(TrendingRepo.create_date == target_date)
    rows = query.distinct().order_by(TrendingRepo.language).all()
    return [row[0] for row in rows]


def get_distinct_categories(db: Session, target_date: Optional[date] = None) -> List[str]:
    """获取可选技术分类"""
    query = db.query(TrendingRepo.category).filter(TrendingRepo.category != "")
    if target_date:
        query = query.filter(TrendingRepo.create_date == target_date)
    rows = query.distinct().order_by(TrendingRepo.category).all()
    return [row[0] for row in rows]


def get_repos_by_date_and_platform(
    db: Session, target_date: date, platform: str
) -> List[TrendingRepo]:
    """按日期和平台查询榜单仓库"""
    return (
        db.query(TrendingRepo)
        .filter(TrendingRepo.create_date == target_date, TrendingRepo.platform == platform)
        .all()
    )


# ==================== task_log 表操作 ====================


def create_task_log(db: Session, task_type: str, status: str = "running") -> TaskLog:
    """创建任务日志（任务开始时调用，状态默认为 running）"""
    log = TaskLog(
        task_type=task_type,
        execute_time=datetime.now(),
        status=status,
        error_msg="",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def update_task_log(db: Session, log_id: int, status: str, error_msg: str = "") -> Optional[TaskLog]:
    """更新任务日志状态（任务结束成功或失败时调用）"""
    log = db.query(TaskLog).filter(TaskLog.id == log_id).first()
    if log:
        log.status = status
        log.error_msg = error_msg
        db.commit()
        db.refresh(log)
    return log


def get_recent_task_logs(
    db: Session,
    limit: int = 10,
    status: Optional[str] = None,
    task_type: Optional[str] = None,
) -> List[TaskLog]:
    """查询任务运行日志，支持状态与类型筛选"""
    query = db.query(TaskLog)

    if status:
        query = query.filter(TaskLog.status == status)
    if task_type:
        query = query.filter(TaskLog.task_type == task_type)

    return query.order_by(TaskLog.execute_time.desc()).limit(limit).all()
