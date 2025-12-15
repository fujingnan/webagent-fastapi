"""Celery 任务编排管理器

本模块负责管理爬虫任务的生命周期，包括：
1. 任务投递到 Celery 队列
2. 任务状态查询和监控
3. 任务取消和登录恢复机制
4. 与 Redis 的协调通信

核心组件：
- enqueue_crawl(): 投递新任务到队列
- get_status(): 查询任务执行状态
- cancel_task(): 取消运行中的任务
- mark_login_resume(): 标记登录恢复状态
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict

from celery.result import AsyncResult
from redis import Redis
from redis import asyncio as aioredis

from ..celery_app import celery_app
from ..config import get_settings
from .log_stream import task_log_stream

# 配置和连接初始化
settings = get_settings()
redis_async = aioredis.from_url(settings.redis_url, decode_responses=True)  # 异步 Redis 客户端
redis_sync = Redis.from_url(settings.redis_url, decode_responses=True)     # 同步 Redis 客户端


def enqueue_crawl(
    site_id: int,
    start_url: str,
    depth_limit: int,
    max_pages: int,
    require_login_first: bool,
    skip_login: bool,
) -> AsyncResult:
    """将爬虫请求投递至 Celery 并返回异步结果句柄。

    参数：
    - site_id：站点主键
    - start_url：起始 URL
    - depth_limit / max_pages：爬虫限制参数
    - require_login_first / skip_login：登录流程控制

    说明：
    - 避免循环依赖，函数内局部导入 `app.worker.crawl_site`
    - 返回值中包含 `id`（即 Celery task_id），用于后续状态跟踪
    """

    from app.worker import crawl_site  # local import to avoid circular dependency

    return crawl_site.apply_async(
        kwargs={
            "site_id": site_id,
            "start_url": start_url,
            "depth_limit": depth_limit,
            "max_pages": max_pages,
            "require_login_first": require_login_first,
            "skip_login": skip_login,
        }
    )


def get_status(task_id: str) -> Dict[str, Any]:
    """查询 Celery 的最新状态并返回统一载荷。

    返回：
    - status：Celery 状态字符串（PENDING/STARTED/SUCCESS/FAILURE 等）
    - error：失败时的错误信息（可选）
    - result：成功时的任务结果（可选）
    """

    result = AsyncResult(task_id, app=celery_app)
    payload: Dict[str, Any] = {"status": result.status}
    if result.failed():
        payload["error"] = str(result.result)
    elif result.state == "SUCCESS":
        payload["result"] = result.result
    return payload


async def cancel_task(task_id: str) -> bool:
    """请求取消一个运行中的爬虫任务。

    - 在 Redis 设置取消标记，爬虫循环会定期检查并抛出 `CrawlCancelled`
    - 通过 Celery 控制接口发送 `revoke`，尝试终止任务进程
    - 通过日志流发布取消事件
    """

    await redis_async.set(f"task:{task_id}:cancelled", "1", ex=3600)

    def _revoke() -> None:
        celery_app.control.revoke(task_id, terminate=True, signal="SIGTERM")

    await asyncio.to_thread(_revoke)
    await task_log_stream.publish_async(task_id, {"type": "cancelled"})
    return True


def mark_login_resume(task_id: str, token: str) -> None:
    """在 Redis 持久化登录续跑信号（供 FastAPI 路由同步调用）。

    - key：`task:{task_id}:login_status`
    - value：前端提交的 token
    - TTL：来自 `settings.login_wait_timeout`
    """

    redis_sync.set(f"task:{task_id}:login_status", token, ex=settings.login_wait_timeout)
