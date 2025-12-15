"""Celery application bootstrap module."""

from __future__ import annotations

from celery import Celery
from kombu import Exchange, Queue

from .config import get_settings

settings = get_settings()

celery_app = Celery(
    "web_agent",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.worker"],
)

crawler_exchange = Exchange("crawler", type="topic")

celery_app.conf.update(
    task_queues=(Queue("crawler", crawler_exchange, routing_key="crawler.#"),),
    task_default_queue="crawler",
    task_default_exchange="crawler",
    task_default_exchange_type="topic",
    task_default_routing_key="crawler.default",
    broker_connection_retry_on_startup=True,
    worker_max_tasks_per_child=20,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    beat_max_loop_interval=10,
    timezone="UTC",
    enable_utc=True,
    # 取消 Celery 的硬超时时间，避免长站点爬取被强制 kill，
    # 实际超时控制交给爬虫的 max_pages/depth_limit 以及前端的手动取消。
    task_time_limit=None,
)

__all__ = ["celery_app"]
