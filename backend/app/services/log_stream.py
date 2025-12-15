"""Redis backed task log streaming utilities."""

from __future__ import annotations

import asyncio
import traceback
from dataclasses import dataclass
import json
from typing import AsyncIterator
import logging

from fastapi import WebSocket
from redis import Redis
from redis import asyncio as aioredis

from app.config import get_settings

settings = get_settings()

# 设置日志记录
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

@dataclass(slots=True)
class TaskLogEvent:
    type: str
    message: str | None = None
    data: dict | None = None

    def to_json(self) -> str:
        payload = {"type": self.type}
        if self.message:
            payload["message"] = self.message
        if self.data:
            payload["data"] = self.data
        return json.dumps(payload, ensure_ascii=False)


class TaskLogStream:
    """Publish-subscribe utility for task logs via Redis."""

    def __init__(self) -> None:
        self.prefix = settings.task_log_channel_prefix
        self._async_client = aioredis.from_url(settings.redis_url, decode_responses=True)
        self._sync_client = Redis.from_url(settings.redis_url, decode_responses=True)

    def channel(self, task_id: str) -> str:
        """构造该任务的日志频道名。

        频道格式：`{prefix}:{task_id}`，其中 prefix 来自 `Settings.task_log_channel_prefix`。
        """
        return f"{self.prefix}:{task_id}"

    def publish(self, task_id: str, payload: dict) -> None:
        """同步发布日志消息。

        - 使用 Redis 的 `publish` 向频道推送 JSON 字符串
        - 失败时记录错误日志但不影响主流程
        """
        try:
            self._sync_client.publish(self.channel(task_id), json.dumps(payload, ensure_ascii=False))
        except Exception as e:
            error_msg = f"Failed to publish log to Redis: {e}"
            logger.error(error_msg)
            logger.error(traceback.format_exc())
            print(error_msg)

    async def stream(self, websocket: WebSocket, task_id: str) -> None:
        """WebSocket 流式传输日志。

        - 首次连接发送 `connected` 事件
        - 若断线自动重连，再次发送提示信息
        - 从 Redis PubSub 监听消息并转发到客户端
        """
        await websocket.accept()
        connected_sent = False
        while True:
            pubsub = self._async_client.pubsub()
            try:
                await pubsub.subscribe(self.channel(task_id))
                if not connected_sent:
                    await websocket.send_text(json.dumps({"type": "connected", "task": task_id}))
                    connected_sent = True
                else:
                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "info",
                                "message": "日志流已自动重新连接",
                                "task": task_id,
                            },
                            ensure_ascii=False,
                        )
                    )
                async for message in pubsub.listen():
                    if message.get("type") != "message":
                        continue
                    data = message.get("data")
                    if isinstance(data, bytes):
                        data = data.decode()
                    await websocket.send_text(data)
                break
            except asyncio.CancelledError:  # pragma: no cover - runtime cancellation
                raise
            except Exception as e:
                error_details = {
                    "type": "error",
                    "message": f"WebSocket stream error: {e}",
                    "task_id": task_id,
                    "traceback": traceback.format_exc(),
                }
                logger.error(f"WebSocket stream error for task {task_id}: {e}")
                logger.error(traceback.format_exc())
                error_msg = json.dumps(error_details, ensure_ascii=False)
                try:
                    await websocket.send_text(error_msg)
                except:
                    pass  # WebSocket 可能已经关闭
                if websocket.client_state.name != "CONNECTED":
                    break
                await asyncio.sleep(2)
                continue
            finally:
                try:
                    await pubsub.unsubscribe(self.channel(task_id))
                    await pubsub.close()
                except:
                    pass
        

    async def publish_async(self, task_id: str, payload: dict) -> None:
        """异步发布日志消息。

        - 与 `publish` 相同，但走异步 Redis 客户端
        - 失败时仅记录日志，避免中断爬虫
        """
        try:
            await self._async_client.publish(
                self.channel(task_id), json.dumps(payload, ensure_ascii=False)
            )
        except Exception as e:
            error_msg = f"Failed to publish async log to Redis: {e}"
            logger.error(error_msg)
            logger.error(traceback.format_exc())
            print(error_msg)

    def log(self, task_id: str, level: str, message: str, url: str = None, **extra_data) -> None:
        """便捷的日志记录方法（同步）。

        统一构造 `type/message/timestamp/url/...` 载荷并调用 `publish`。
        """
        try:
            payload = {
                "type": level.lower(),
                "message": message,
                "timestamp": asyncio.get_event_loop().time(),
            }
            if url:
                payload["url"] = url
            if extra_data:
                payload.update(extra_data)
            self.publish(task_id, payload)
        except Exception as e:
            error_msg = f"Error in log method: {e}"
            logger.error(error_msg)
            logger.error(traceback.format_exc())
            print(error_msg)

    async def log_async(self, task_id: str, level: str, message: str, url: str = None, **extra_data) -> None:
        """便捷的日志记录方法（异步）。

        统一构造 `type/message/timestamp/url/...` 载荷并调用 `publish_async`。
        """
        try:
            payload = {
                "type": level.lower(),
                "message": message,
                "timestamp": asyncio.get_event_loop().time(),
            }
            if url:
                payload["url"] = url
            if extra_data:
                payload.update(extra_data)
            await self.publish_async(task_id, payload)
        except Exception as e:
            error_msg = f"Error in log_async method: {e}"
            logger.error(error_msg)
            logger.error(traceback.format_exc())
            print(error_msg)


task_log_stream = TaskLogStream()
