"""WebSocket streaming routes."""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.log_stream import task_log_stream

router = APIRouter()


@router.websocket("/tasks/{task_id}")
async def task_logs(websocket: WebSocket, task_id: str) -> None:
    try:
        await task_log_stream.stream(websocket, task_id)
    except WebSocketDisconnect:
        # client disconnected intentionally
        return
