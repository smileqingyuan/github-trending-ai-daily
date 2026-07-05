"""
FastAPI 主入口
- 对外 API 与 Web 查询页
- 内嵌 APScheduler 定时任务（北京时间每日 7 点、22 点）
- 启动时自动初始化数据库
"""

import csv
import io
import logging
import math
import os
from datetime import date, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Dict, List, Optional

import pytz
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel
from scalar_fastapi import get_scalar_api_reference
from scalar_fastapi.scalar_fastapi import Layout
from sqlalchemy.orm import Session

import ai_service
import config
import crawl_service
import crud
import notify_service
from db import SessionLocal, TrendingRepo, TaskLog, get_db, init_db

# ==================== 日志初始化 ====================
_log_dir = os.path.dirname(config.LOG_FILE) or "logs"
os.makedirs(_log_dir, exist_ok=True)

_handlers: List[logging.Handler] = [logging.StreamHandler()]
if config.LOG_MAX_BYTES > 0:
    _handlers.append(
        RotatingFileHandler(
            config.LOG_FILE,
            maxBytes=config.LOG_MAX_BYTES,
            backupCount=config.LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
    )
else:
    _handlers.append(logging.FileHandler(config.LOG_FILE, encoding="utf-8"))

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=_handlers,
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="GitHub Trending AI 自动日报系统",
    description="每日自动爬取趋势榜，AI 智能分析，飞书推送日报",
    version="1.1.0",
    docs_url=None,
    redoc_url=None,
)

BEIJING_TZ = pytz.timezone("Asia/Shanghai")
STATIC_DIR = Path(__file__).parent / "static"


def get_beijing_today() -> date:
    return datetime.now(BEIJING_TZ).date()


def verify_api_token(x_api_token: Optional[str] = Header(None, alias="X-API-Token")) -> None:
    if not config.API_TOKEN:
        return
    if x_api_token != config.API_TOKEN:
        raise HTTPException(status_code=401, detail="无效的 API Token")


@app.get("/docs", include_in_schema=False, summary="API 文档（Scalar）")
def scalar_docs() -> HTMLResponse:
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title=app.title,
        layout=Layout.MODERN,
        show_sidebar=True,
        dark_mode=False,
        hide_models=True,
        default_open_all_tags=True,
    )


def run_full_pipeline(task_type: str = "manual", trending_since: Optional[str] = None) -> dict:
    db = SessionLocal()
    task_log = None
    since = trending_since or config.TRENDING_SINCE

    try:
        task_log = crud.create_task_log(db, task_type=task_type, status="running")
        today = get_beijing_today()
        logger.info(
            "========== 开始执行全流程任务 [%s] 日期: %s since=%s ==========",
            task_type,
            today,
            since,
        )

        repos = crawl_service.crawl_all_platforms(since=since)
        if not repos:
            raise RuntimeError("GitHub 趋势榜未获取到数据，请检查网络或页面结构是否变化")

        analyzed_repos, skipped_count = ai_service.analyze_repos_with_cache(db, repos)

        crud.delete_repos_by_date(db, today)
        repos_data = []
        for repo in analyzed_repos:
            repos_data.append(
                {
                    "platform": repo["platform"],
                    "repo_name": repo["repo_name"],
                    "repo_url": repo["repo_url"],
                    "description": repo.get("description", ""),
                    "language": repo.get("language", ""),
                    "readme_content": repo.get("readme_content", ""),
                    "category": repo.get("category", ""),
                    "summary_zh": repo.get("summary_zh", ""),
                    "recommend_level": repo.get("recommend_level", ""),
                    "trending_since": repo.get("trending_since", since),
                    "list_type": repo.get("list_type", "trending"),
                    "stars": repo.get("stars", 0),
                    "forks": repo.get("forks", 0),
                    "rank": repo.get("rank", 0),
                    "create_date": today,
                }
            )
        saved_count = crud.bulk_create_repos(db, repos_data)
        logger.info("数据入库完成，共 %d 条（跳过 AI 分析 %d 条）", saved_count, skipped_count)

        push_ok = notify_service.push_daily_report(db, today)
        crud.update_task_log(db, task_log.id, status="success")
        logger.info("========== 全流程任务执行成功 ==========")

        return {
            "success": True,
            "message": "全流程执行成功",
            "date": str(today),
            "repo_count": saved_count,
            "skipped_ai_count": skipped_count,
            "new_ai_count": saved_count - skipped_count,
            "push_success": push_ok,
            "task_log_id": task_log.id,
        }

    except Exception as e:
        error_msg = str(e)
        logger.error("全流程任务执行失败: %s", error_msg, exc_info=True)
        if task_log:
            crud.update_task_log(db, task_log.id, status="failed", error_msg=error_msg)
        notify_service.send_task_failure_alert(task_type, error_msg, task_log.id if task_log else None)
        return {
            "success": False,
            "message": f"任务执行失败: {error_msg}",
            "task_log_id": task_log.id if task_log else None,
        }

    finally:
        db.close()


scheduler = BackgroundScheduler(timezone=BEIJING_TZ)


def scheduled_daily_task():
    logger.info("定时任务触发：开始执行每日自动日报")
    result = run_full_pipeline(task_type="auto_daily")
    logger.info("定时任务完成: %s", result)


@app.on_event("startup")
def on_startup():
    init_db()
    logger.info("数据库初始化完成")

    scheduler.add_job(
        scheduled_daily_task,
        CronTrigger(
            hour=config.CRON_HOURS,
            minute=config.CRON_MINUTE,
            timezone=BEIJING_TZ,
        ),
        id="daily_trending_task",
        replace_existing=True,
    )
    scheduler.start()
    cron_times = ", ".join(
        f"{int(h):02d}:{config.CRON_MINUTE:02d}"
        for h in config.CRON_HOURS.split(",")
        if h.strip()
    )
    logger.info("定时任务已启动：每日北京时间 %s 自动执行", cron_times)


@app.on_event("shutdown")
def on_shutdown():
    scheduler.shutdown(wait=False)
    logger.info("定时任务已停止")


class TaskRunResponse(BaseModel):
    success: bool
    message: str
    date: Optional[str] = None
    repo_count: Optional[int] = None
    skipped_ai_count: Optional[int] = None
    new_ai_count: Optional[int] = None
    push_success: Optional[bool] = None
    task_log_id: Optional[int] = None


class RepoItem(BaseModel):
    id: int
    platform: str
    repo_name: str
    repo_url: str
    description: str
    language: str
    readme_content: str
    category: str
    summary_zh: str
    recommend_level: str
    trending_since: str
    list_type: str
    list_type_label: str
    stars: int
    forks: int
    rank: int
    create_date: str

    class Config:
        from_attributes = True


class ReportListResponse(BaseModel):
    date: str
    total: int
    page: int
    page_size: int
    total_pages: int
    github_count: int
    repos: List[RepoItem]


class ReportMetaResponse(BaseModel):
    dates: List[str]
    languages: List[str]
    categories: List[str]
    recommend_levels: List[str]
    trending_since_options: List[str]
    list_types: List[str]
    list_type_labels: Dict[str, str]
    list_type_descriptions: Dict[str, str]


class StatItem(BaseModel):
    name: str
    count: int


class ReportStatsResponse(BaseModel):
    date: str
    category_stats: List[StatItem]
    language_stats: List[StatItem]
    list_type_stats: List[StatItem]


class TaskLogItem(BaseModel):
    id: int
    task_type: str
    execute_time: str
    status: str
    error_msg: str

    class Config:
        from_attributes = True


class TaskLogResponse(BaseModel):
    total: int
    logs: List[TaskLogItem]


class TaskStatusResponse(BaseModel):
    running: bool
    task_log_id: Optional[int] = None
    task_type: Optional[str] = None
    execute_time: Optional[str] = None
    latest_status: Optional[str] = None
    latest_execute_time: Optional[str] = None


def _repo_to_item(repo: TrendingRepo) -> RepoItem:
    list_type = repo.list_type or "trending"
    return RepoItem(
        id=repo.id,
        platform=repo.platform,
        repo_name=repo.repo_name,
        repo_url=repo.repo_url,
        description=repo.description or "",
        language=repo.language or "",
        readme_content=repo.readme_content or "",
        category=repo.category or "",
        summary_zh=repo.summary_zh or "",
        recommend_level=repo.recommend_level or "",
        trending_since=repo.trending_since or "daily",
        list_type=list_type,
        list_type_label=config.LIST_TYPE_LABELS.get(list_type, list_type),
        stars=repo.stars or 0,
        forks=repo.forks or 0,
        rank=repo.rank or 0,
        create_date=str(repo.create_date),
    )


def _parse_optional_date(date_str: Optional[str], field_name: str = "date") -> Optional[date]:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field_name} 格式错误，请使用 YYYY-MM-DD 格式")


def _parse_date_range(
    date: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> tuple[Optional[date], Optional[date]]:
    """解析日期区间；兼容旧版单 date 参数（等价于 from=to）"""
    if date and not date_from and not date_to:
        single = _parse_optional_date(date)
        return single, single

    from_d = _parse_optional_date(date_from, "date_from") if date_from else None
    to_d = _parse_optional_date(date_to, "date_to") if date_to else None
    if from_d and to_d and from_d > to_d:
        raise HTTPException(status_code=400, detail="date_from 不能晚于 date_to")
    return from_d, to_d


def _format_date_range(date_from: Optional[date], date_to: Optional[date]) -> str:
    if date_from and date_to:
        if date_from == date_to:
            return str(date_from)
        return f"{date_from}~{date_to}"
    if date_from:
        return f"{date_from}~"
    if date_to:
        return f"~{date_to}"
    return "all"


@app.post("/task/run-auto", response_model=TaskRunResponse, summary="手动触发全流程任务")
def api_run_auto_task(
    trending_since: Optional[str] = Query(None, description="趋势榜周期：daily / weekly / monthly"),
    _: None = Depends(verify_api_token),
):
    if trending_since and trending_since not in ("daily", "weekly", "monthly"):
        raise HTTPException(status_code=400, detail="trending_since 只能是 daily / weekly / monthly")
    result = run_full_pipeline(task_type="manual", trending_since=trending_since)
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result["message"])
    return result


@app.get("/task/status", response_model=TaskStatusResponse, summary="查询任务执行状态")
def api_task_status(db: Session = Depends(get_db)):
    running = crud.get_latest_running_task(db)
    if running:
        return TaskStatusResponse(
            running=True,
            task_log_id=running.id,
            task_type=running.task_type,
            execute_time=running.execute_time.strftime("%Y-%m-%d %H:%M:%S"),
        )

    latest_logs = crud.get_recent_task_logs(db, limit=1)
    latest = latest_logs[0] if latest_logs else None
    return TaskStatusResponse(
        running=False,
        latest_status=latest.status if latest else None,
        latest_execute_time=latest.execute_time.strftime("%Y-%m-%d %H:%M:%S") if latest else None,
    )


@app.get("/dashboard", include_in_schema=False, summary="日报查询页面")
def dashboard_page():
    dashboard_file = STATIC_DIR / "dashboard.html"
    if not dashboard_file.exists():
        raise HTTPException(status_code=404, detail="dashboard.html 不存在")
    return FileResponse(dashboard_file)


@app.get("/report/meta", response_model=ReportMetaResponse, summary="查询筛选项元数据")
def api_report_meta(
    date: Optional[str] = Query(None, description="兼容旧版：单日筛选", example="2026-06-24"),
    date_from: Optional[str] = Query(None, description="起始日期", example="2026-06-01"),
    date_to: Optional[str] = Query(None, description="结束日期", example="2026-06-24"),
    db: Session = Depends(get_db),
):
    from_d, to_d = _parse_date_range(date, date_from, date_to)
    return ReportMetaResponse(
        dates=[str(item) for item in crud.get_available_dates(db)],
        languages=crud.get_distinct_languages(db, date_from=from_d, date_to=to_d),
        categories=crud.get_distinct_categories(db, date_from=from_d, date_to=to_d),
        recommend_levels=["S", "A", "B", "C"],
        trending_since_options=["daily", "weekly", "monthly"],
        list_types=crud.get_distinct_list_types(db, date_from=from_d, date_to=to_d),
        list_type_labels=config.LIST_TYPE_LABELS,
        list_type_descriptions=config.LIST_TYPE_DESCRIPTIONS,
    )


@app.get("/report/list", response_model=ReportListResponse, summary="查询日报数据")
def api_report_list(
    date: Optional[str] = Query(None, description="兼容旧版：单日查询", example="2026-06-24"),
    date_from: Optional[str] = Query(None, description="起始日期", example="2026-06-01"),
    date_to: Optional[str] = Query(None, description="结束日期", example="2026-06-24"),
    language: Optional[str] = Query(None, description="编程语言筛选"),
    category: Optional[str] = Query(None, description="技术分类筛选"),
    recommend_level: Optional[str] = Query(None, description="推荐等级：S/A/B/C"),
    keyword: Optional[str] = Query(None, description="关键词：仓库名/简介/中文解读"),
    trending_since: Optional[str] = Query(None, description="趋势榜周期：daily / weekly / monthly"),
    list_type: Optional[str] = Query(None, description="榜单类型：trending / most_starred / most_forked 等"),
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(config.DEFAULT_PAGE_SIZE, ge=1, le=config.MAX_PAGE_SIZE, description="每页条数"),
    db: Session = Depends(get_db),
):
    from_d, to_d = _parse_date_range(date, date_from, date_to)
    repos, total = crud.search_repos(
        db,
        date_from=from_d,
        date_to=to_d,
        language=language,
        category=category,
        recommend_level=recommend_level,
        keyword=keyword,
        trending_since=trending_since,
        list_type=list_type,
        page=page,
        page_size=page_size,
    )
    repo_items = [_repo_to_item(repo) for repo in repos]
    total_pages = max(1, math.ceil(total / page_size)) if total else 1

    return ReportListResponse(
        date=_format_date_range(from_d, to_d),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        github_count=len([item for item in repo_items if item.platform == "github"]),
        repos=repo_items,
    )


@app.get("/report/stats", response_model=ReportStatsResponse, summary="分类与语言统计")
def api_report_stats(
    date: Optional[str] = Query(None, description="兼容旧版：单日统计"),
    date_from: Optional[str] = Query(None, description="起始日期"),
    date_to: Optional[str] = Query(None, description="结束日期"),
    trending_since: Optional[str] = Query(None, description="趋势榜周期"),
    list_type: Optional[str] = Query(None, description="榜单类型"),
    db: Session = Depends(get_db),
):
    from_d, to_d = _parse_date_range(date, date_from, date_to)
    category_stats = crud.get_category_stats(
        db, date_from=from_d, date_to=to_d, list_type=list_type, trending_since=trending_since
    )
    language_stats = crud.get_language_stats(
        db, date_from=from_d, date_to=to_d, list_type=list_type, trending_since=trending_since
    )
    list_type_stats = crud.get_list_type_stats(
        db, date_from=from_d, date_to=to_d, trending_since=trending_since
    )
    return ReportStatsResponse(
        date=_format_date_range(from_d, to_d),
        category_stats=[StatItem(name=item["category"], count=item["count"]) for item in category_stats],
        language_stats=[StatItem(name=item["language"], count=item["count"]) for item in language_stats],
        list_type_stats=[
            StatItem(
                name=config.LIST_TYPE_LABELS.get(item["list_type"], item["list_type"]),
                count=item["count"],
            )
            for item in list_type_stats
        ],
    )


@app.get("/report/export", summary="导出日报 CSV / JSON")
def api_report_export(
    export_format: str = Query("csv", alias="format", pattern="^(csv|json)$", description="导出格式"),
    date: Optional[str] = Query(None, description="兼容旧版：单日导出"),
    date_from: Optional[str] = Query(None, description="起始日期"),
    date_to: Optional[str] = Query(None, description="结束日期"),
    language: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    recommend_level: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    trending_since: Optional[str] = Query(None),
    list_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    from_d, to_d = _parse_date_range(date, date_from, date_to)
    repos, _ = crud.search_repos(
        db,
        date_from=from_d,
        date_to=to_d,
        language=language,
        category=category,
        recommend_level=recommend_level,
        keyword=keyword,
        trending_since=trending_since,
        list_type=list_type,
    )
    items = [_repo_to_item(repo) for repo in repos]
    filename_date = _format_date_range(from_d, to_d).replace("~", "_")

    if export_format == "json":
        payload = [item.model_dump() for item in items]
        return JSONResponse(
            content=payload,
            headers={"Content-Disposition": f'attachment; filename="trending-report-{filename_date}.json"'},
        )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "create_date", "list_type", "rank", "repo_name", "repo_url", "language", "category",
        "stars", "forks", "recommend_level", "trending_since", "description", "summary_zh",
    ])
    for item in items:
        writer.writerow([
            item.create_date,
            item.list_type,
            item.rank,
            item.repo_name,
            item.repo_url,
            item.language,
            item.category,
            item.stars,
            item.forks,
            item.recommend_level,
            item.trending_since,
            item.description,
            item.summary_zh,
        ])

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="trending-report-{filename_date}.csv"'},
    )


@app.get("/task/log", response_model=TaskLogResponse, summary="查询任务日志")
def api_task_log(
    status: Optional[str] = Query(None, description="执行状态：running / success / failed"),
    task_type: Optional[str] = Query(None, description="任务类型：auto_daily / manual"),
    limit: int = Query(10, ge=1, le=100, description="返回条数，默认 10"),
    db: Session = Depends(get_db),
):
    logs = crud.get_recent_task_logs(db, limit=limit, status=status, task_type=task_type)
    log_items = [
        TaskLogItem(
            id=log.id,
            task_type=log.task_type,
            execute_time=log.execute_time.strftime("%Y-%m-%d %H:%M:%S"),
            status=log.status,
            error_msg=log.error_msg or "",
        )
        for log in logs
    ]
    return TaskLogResponse(total=len(log_items), logs=log_items)


@app.get("/", summary="健康检查")
def health_check():
    return {
        "status": "ok",
        "service": "Trending AI Bot",
        "env": config.APP_ENV,
        "beijing_time": datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "dashboard": "/dashboard",
        "docs": "/docs",
    }
