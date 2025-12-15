"""Celery worker task definitions."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

# Windows 下 Playwright 需要 ProactorEventLoop 才支持子进程，否则会在 subprocess_exec 抛 NotImplementedError
if sys.platform.startswith("win"):
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except AttributeError:
        # 旧版本 Python 不支持 ProactorPolicy，则退回默认策略（此时 Playwright 可能无法工作）
        pass

worker_loop = asyncio.new_event_loop()
asyncio.set_event_loop(worker_loop)

from celery.utils.log import get_task_logger

from .celery_app import celery_app
from .config import get_settings
from .services.crawler import CrawlConfig, WebCrawler
from .services.log_stream import task_log_stream

logger = get_task_logger(__name__)
settings = get_settings()


@celery_app.task(bind=True, name="app.worker.crawl_site", autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def crawl_site(
    self,
    site_id: int,
    start_url: str,
    depth_limit: int,
    max_pages: int,
    require_login_first: bool = False,
    skip_login: bool = False,
) -> dict[str, Any]:
    """Entrypoint Celery task that runs the asynchronous crawler."""

    task_id = self.request.id
    config = CrawlConfig(
        site_id=site_id,
        start_url=start_url,
        depth_limit=depth_limit,
        max_pages=max_pages,
        third_party_max_depth=settings.third_party_max_depth,
        allowed_third_party=set(settings.allowed_third_party_domains),
        require_login_first=require_login_first,
        skip_login=skip_login,
    )

    logger.info("[task=%s] Starting crawl for %s", task_id, start_url)

    # 通知前端任务已从“排队中”进入“执行中”，避免状态卡在 queued
    try:
      task_log_stream.publish(
        task_id,
        {"type": "status", "status": "running", "message": "Crawler started"},
      )
    except Exception:
      # 日志流失败不影响主流程
      logger.warning("[task=%s] Failed to publish running status to log stream", task_id)

    result = worker_loop.run_until_complete(_execute_crawl(task_id, config))
    logger.info("[task=%s] Crawl finished with status %s", task_id, result.status)
    return result.to_dict()


async def _execute_crawl(task_id: str, config: CrawlConfig):
    crawler = WebCrawler(task_id=task_id, config=config)
    return await crawler.run()
