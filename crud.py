"""
数据库增删改查封装
"""

from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Query, Session

from db import TaskLog, TrendingRepo


def _apply_date_range_filter(
    query: Query,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> Query:
    if date_from:
        query = query.filter(TrendingRepo.create_date >= date_from)
    if date_to:
        query = query.filter(TrendingRepo.create_date <= date_to)
    return query


def _apply_repo_filters(
    query: Query,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    language: Optional[str] = None,
    category: Optional[str] = None,
    recommend_level: Optional[str] = None,
    keyword: Optional[str] = None,
    trending_since: Optional[str] = None,
    list_type: Optional[str] = None,
) -> Query:
    query = _apply_date_range_filter(query, date_from=date_from, date_to=date_to)
    if language:
        query = query.filter(TrendingRepo.language == language)
    if category:
        query = query.filter(TrendingRepo.category == category)
    if recommend_level:
        query = query.filter(TrendingRepo.recommend_level == recommend_level.upper())
    if trending_since:
        query = query.filter(TrendingRepo.trending_since == trending_since)
    if list_type:
        query = query.filter(TrendingRepo.list_type == list_type)
    if keyword:
        like_pattern = f"%{keyword.strip()}%"
        query = query.filter(
            (TrendingRepo.repo_name.ilike(like_pattern))
            | (TrendingRepo.description.ilike(like_pattern))
            | (TrendingRepo.summary_zh.ilike(like_pattern))
        )
    return query


def delete_repos_by_date(db: Session, target_date: date) -> int:
    count = db.query(TrendingRepo).filter(TrendingRepo.create_date == target_date).delete()
    db.commit()
    return count


def bulk_create_repos(db: Session, repos_data: List[dict]) -> int:
    if not repos_data:
        return 0
    objects = [TrendingRepo(**item) for item in repos_data]
    db.add_all(objects)
    db.commit()
    return len(objects)


def get_latest_analyzed_repo(db: Session, repo_name: str) -> Optional[TrendingRepo]:
    """查询该仓库最近一次已完成 AI 分析的记录，用于跳过重复分析"""
    return (
        db.query(TrendingRepo)
        .filter(
            TrendingRepo.repo_name == repo_name,
            TrendingRepo.category != "",
            TrendingRepo.summary_zh != "",
        )
        .order_by(TrendingRepo.create_date.desc(), TrendingRepo.id.desc())
        .first()
    )


def search_repos(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    language: Optional[str] = None,
    category: Optional[str] = None,
    recommend_level: Optional[str] = None,
    keyword: Optional[str] = None,
    trending_since: Optional[str] = None,
    list_type: Optional[str] = None,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
) -> Tuple[List[TrendingRepo], int]:
    query = db.query(TrendingRepo)
    query = _apply_repo_filters(
        query,
        date_from=date_from,
        date_to=date_to,
        language=language,
        category=category,
        recommend_level=recommend_level,
        keyword=keyword,
        trending_since=trending_since,
        list_type=list_type,
    )
    query = query.order_by(
        TrendingRepo.create_date.desc(),
        TrendingRepo.list_type,
        TrendingRepo.rank,
        TrendingRepo.recommend_level,
        TrendingRepo.repo_name,
    )

    total = query.count()
    if page is not None and page_size is not None:
        query = query.offset((page - 1) * page_size).limit(page_size)

    return query.all(), total


def get_repos_by_date(db: Session, target_date: date) -> List[TrendingRepo]:
    repos, _ = search_repos(db, date_from=target_date, date_to=target_date)
    return repos


def get_available_dates(db: Session) -> List[date]:
    rows = (
        db.query(TrendingRepo.create_date)
        .distinct()
        .order_by(TrendingRepo.create_date.desc())
        .all()
    )
    return [row[0] for row in rows]


def get_distinct_languages(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> List[str]:
    query = db.query(TrendingRepo.language).filter(TrendingRepo.language != "")
    query = _apply_date_range_filter(query, date_from=date_from, date_to=date_to)
    rows = query.distinct().order_by(TrendingRepo.language).all()
    return [row[0] for row in rows]


def get_distinct_categories(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> List[str]:
    query = db.query(TrendingRepo.category).filter(TrendingRepo.category != "")
    query = _apply_date_range_filter(query, date_from=date_from, date_to=date_to)
    rows = query.distinct().order_by(TrendingRepo.category).all()
    return [row[0] for row in rows]


def get_distinct_list_types(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> List[str]:
    query = db.query(TrendingRepo.list_type).filter(TrendingRepo.list_type != "")
    query = _apply_date_range_filter(query, date_from=date_from, date_to=date_to)
    rows = query.distinct().order_by(TrendingRepo.list_type).all()
    return [row[0] for row in rows]


def get_list_type_stats(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    trending_since: Optional[str] = None,
) -> List[Dict]:
    query = db.query(TrendingRepo.list_type, func.count(TrendingRepo.id)).filter(
        TrendingRepo.list_type != ""
    )
    query = _apply_repo_filters(
        query, date_from=date_from, date_to=date_to, trending_since=trending_since
    )
    rows = query.group_by(TrendingRepo.list_type).order_by(func.count(TrendingRepo.id).desc()).all()
    return [{"list_type": list_type, "count": count} for list_type, count in rows]


def get_category_stats(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    list_type: Optional[str] = None,
    trending_since: Optional[str] = None,
) -> List[Dict]:
    query = db.query(TrendingRepo.category, func.count(TrendingRepo.id)).filter(
        TrendingRepo.category != ""
    )
    query = _apply_repo_filters(
        query, date_from=date_from, date_to=date_to, list_type=list_type, trending_since=trending_since
    )
    rows = query.group_by(TrendingRepo.category).order_by(func.count(TrendingRepo.id).desc()).all()
    return [{"category": category, "count": count} for category, count in rows]


def get_language_stats(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    list_type: Optional[str] = None,
    trending_since: Optional[str] = None,
) -> List[Dict]:
    query = db.query(TrendingRepo.language, func.count(TrendingRepo.id)).filter(
        TrendingRepo.language != ""
    )
    query = _apply_repo_filters(
        query, date_from=date_from, date_to=date_to, list_type=list_type, trending_since=trending_since
    )
    rows = query.group_by(TrendingRepo.language).order_by(func.count(TrendingRepo.id).desc()).all()
    return [{"language": language, "count": count} for language, count in rows]


def create_task_log(db: Session, task_type: str, status: str = "running") -> TaskLog:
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
    query = db.query(TaskLog)
    if status:
        query = query.filter(TaskLog.status == status)
    if task_type:
        query = query.filter(TaskLog.task_type == task_type)
    return query.order_by(TaskLog.execute_time.desc()).limit(limit).all()


def get_latest_running_task(db: Session) -> Optional[TaskLog]:
    return (
        db.query(TaskLog)
        .filter(TaskLog.status == "running")
        .order_by(TaskLog.execute_time.desc())
        .first()
    )
