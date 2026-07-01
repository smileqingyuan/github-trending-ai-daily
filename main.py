"""
FastAPI 主入口
- 注册 3 个对外接口
- 内嵌 APScheduler 定时任务（北京时间每日 8 点）
- 启动时自动初始化数据库
"""

import logging
import os
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

import pytz
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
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
os.makedirs(os.path.dirname(config.LOG_FILE) or "logs", exist_ok=True)

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(config.LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

# ==================== FastAPI 应用实例 ====================
# 关闭默认 Swagger UI，改用 Scalar 文档（界面类似 Knife4j，更现代好用）
app = FastAPI(
    title="GitHub Trending AI 自动日报系统",
    description="每日自动爬取趋势榜，AI 智能分析，飞书推送日报",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
)

# 北京时区（定时任务必须使用，避免时区偏差）
BEIJING_TZ = pytz.timezone("Asia/Shanghai")
STATIC_DIR = Path(__file__).parent / "static"


def get_beijing_today() -> date:
    """获取北京时间今天的日期"""
    return datetime.now(BEIJING_TZ).date()


@app.get("/docs", include_in_schema=False, summary="API 文档（Scalar）")
def scalar_docs() -> HTMLResponse:
    """
    Scalar API 文档页（替代默认 Swagger UI）
    左侧导航 + 在线调试，体验接近 Java 的 Knife4j
    """
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title=app.title,
        layout=Layout.MODERN,       # 现代布局，侧边栏分组清晰
        show_sidebar=True,          # 显示左侧接口导航
        dark_mode=False,            # 浅色主题（更接近 Knife4j 风格）
        hide_models=True,           # 隐藏底部 Schemas，页面更简洁
        default_open_all_tags=True, # 默认展开所有接口分组
    )


# ==================== 核心业务：全流程任务 ====================


def run_full_pipeline(task_type: str = "manual") -> dict:
    """
    一键执行完整流程：爬虫 -> AI 分析 -> 入库 -> 飞书推送
    供定时任务和手动接口共同调用
    """
    db = SessionLocal()
    task_log = None

    try:
        # 1. 创建任务日志（状态：running）
        task_log = crud.create_task_log(db, task_type=task_type, status="running")
        today = get_beijing_today()
        logger.info("========== 开始执行全流程任务 [%s] 日期: %s ==========", task_type, today)

        # 2. 爬取 GitHub 趋势榜（含 README）
        repos = crawl_service.crawl_all_platforms()
        if not repos:
            raise RuntimeError("GitHub 趋势榜未获取到数据，请检查网络或页面结构是否变化")

        # 3. AI 批量分析（翻译、分类、解读、推荐等级）
        analyzed_repos = ai_service.analyze_repos_batch(repos)

        # 4. 数据入库（同一天重复执行时，先删后插）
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
                    "create_date": today,
                }
            )
        saved_count = crud.bulk_create_repos(db, repos_data)
        logger.info("数据入库完成，共 %d 条", saved_count)

        # 5. 生成日报并推送到飞书
        push_ok = notify_service.push_daily_report(db, today)

        # 6. 更新任务日志为成功
        crud.update_task_log(db, task_log.id, status="success")
        logger.info("========== 全流程任务执行成功 ==========")

        return {
            "success": True,
            "message": "全流程执行成功",
            "date": str(today),
            "repo_count": saved_count,
            "push_success": push_ok,
            "task_log_id": task_log.id,
        }

    except Exception as e:
        error_msg = str(e)
        logger.error("全流程任务执行失败: %s", error_msg, exc_info=True)
        if task_log:
            crud.update_task_log(db, task_log.id, status="failed", error_msg=error_msg)
        return {
            "success": False,
            "message": f"任务执行失败: {error_msg}",
            "task_log_id": task_log.id if task_log else None,
        }

    finally:
        db.close()


# ==================== 定时任务（APScheduler） ====================

scheduler = BackgroundScheduler(timezone=BEIJING_TZ)


def scheduled_daily_task():
    """定时任务回调：北京时间每日 8 点自动执行"""
    logger.info("定时任务触发：开始执行每日自动日报")
    result = run_full_pipeline(task_type="auto_daily")
    logger.info("定时任务完成: %s", result)


@app.on_event("startup")
def on_startup():
    """应用启动时：初始化数据库 + 启动定时任务"""
    # 自动建表
    init_db()
    logger.info("数据库初始化完成")

    # 注册定时任务：北京时间 CRON_HOUR:CRON_MINUTE 执行
    scheduler.add_job(
        scheduled_daily_task,
        CronTrigger(
            hour=config.CRON_HOUR,
            minute=config.CRON_MINUTE,
            timezone=BEIJING_TZ,
        ),
        id="daily_trending_task",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "定时任务已启动：每日北京时间 %02d:%02d 自动执行",
        config.CRON_HOUR,
        config.CRON_MINUTE,
    )


@app.on_event("shutdown")
def on_shutdown():
    """应用关闭时：停止定时任务"""
    scheduler.shutdown(wait=False)
    logger.info("定时任务已停止")


# ==================== 响应模型（接口文档用） ====================


class TaskRunResponse(BaseModel):
    success: bool
    message: str
    date: Optional[str] = None
    repo_count: Optional[int] = None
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
    create_date: str

    class Config:
        from_attributes = True


class ReportListResponse(BaseModel):
    date: str
    total: int
    github_count: int
    repos: List[RepoItem]


class ReportMetaResponse(BaseModel):
    dates: List[str]
    languages: List[str]
    categories: List[str]
    recommend_levels: List[str]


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


def _repo_to_item(repo: TrendingRepo) -> RepoItem:
    """ORM 对象转 API 响应模型"""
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
        create_date=str(repo.create_date),
    )


def _parse_optional_date(date_str: Optional[str], field_name: str = "date") -> Optional[date]:
    """解析可选日期参数"""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field_name} 格式错误，请使用 YYYY-MM-DD 格式")


# ==================== 对外接口（共 3 个） ====================


@app.post("/task/run-auto", response_model=TaskRunResponse, summary="手动触发全流程任务")
def api_run_auto_task():
    """
    手动一键触发：爬虫 + AI 分析 + 入库 + 飞书推送
    适合测试或补跑某天的日报
    """
    result = run_full_pipeline(task_type="manual")
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result["message"])
    return result


@app.get("/dashboard", include_in_schema=False, summary="日报查询页面")
def dashboard_page():
    """Web 查询界面：按日期、语言、分类筛选，并查看任务日志"""
    dashboard_file = STATIC_DIR / "dashboard.html"
    if not dashboard_file.exists():
        raise HTTPException(status_code=404, detail="dashboard.html 不存在")
    return FileResponse(dashboard_file)


@app.get("/report/meta", response_model=ReportMetaResponse, summary="查询筛选项元数据")
def api_report_meta(
    date: Optional[str] = Query(None, description="限定某天时返回对应语言/分类", example="2026-06-24"),
    db: Session = Depends(get_db),
):
    """返回可选日期、语言、分类等筛选项"""
    target_date = _parse_optional_date(date)
    return ReportMetaResponse(
        dates=[str(item) for item in crud.get_available_dates(db)],
        languages=crud.get_distinct_languages(db, target_date),
        categories=crud.get_distinct_categories(db, target_date),
        recommend_levels=["S", "A", "B", "C"],
    )


@app.get("/report/list", response_model=ReportListResponse, summary="查询日报数据")
def api_report_list(
    date: Optional[str] = Query(None, description="查询日期，格式：2026-06-24", example="2026-06-24"),
    language: Optional[str] = Query(None, description="编程语言筛选"),
    category: Optional[str] = Query(None, description="技术分类筛选"),
    recommend_level: Optional[str] = Query(None, description="推荐等级：S/A/B/C"),
    keyword: Optional[str] = Query(None, description="关键词：仓库名/简介/中文解读"),
    db: Session = Depends(get_db),
):
    """
    查询日报数据，支持按日期、语言、分类、推荐等级、关键词组合筛选
    """
    target_date = _parse_optional_date(date)
    repos = crud.search_repos(
        db,
        target_date=target_date,
        language=language,
        category=category,
        recommend_level=recommend_level,
        keyword=keyword,
    )
    repo_items = [_repo_to_item(repo) for repo in repos]

    return ReportListResponse(
        date=date or "all",
        total=len(repo_items),
        github_count=len([item for item in repo_items if item.platform == "github"]),
        repos=repo_items,
    )


@app.get("/task/log", response_model=TaskLogResponse, summary="查询任务日志")
def api_task_log(
    status: Optional[str] = Query(None, description="执行状态：running / success / failed"),
    task_type: Optional[str] = Query(None, description="任务类型：auto_daily / manual"),
    limit: int = Query(10, ge=1, le=100, description="返回条数，默认 10"),
    db: Session = Depends(get_db),
):
    """查询任务运行日志，支持按状态、类型筛选"""
    logs = crud.get_recent_task_logs(
        db,
        limit=limit,
        status=status,
        task_type=task_type,
    )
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
    """服务健康检查接口"""
    return {
        "status": "ok",
        "service": "Trending AI Bot",
        "beijing_time": datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "dashboard": "/dashboard",
        "docs": "/docs",
    }
