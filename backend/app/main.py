"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
import os
import sys
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import engine
from .models import Base
from .routers import qa, tasks, ws

# 配置日志系统：控制台 + 按大小滚动的文件日志，便于排查问题并定期清理
PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = PROJECT_ROOT / "storage" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "backend.log"

log_formatter = logging.Formatter(
    "%(asctime)s [%(levelname)s] %(name)s - %(message)s"
)

console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(log_formatter)
console_handler.setLevel(logging.INFO)

file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=10 * 1024 * 1024,
    backupCount=7,
    encoding="utf-8",
)
file_handler.setFormatter(log_formatter)
file_handler.setLevel(logging.INFO)

logging.basicConfig(
    level=logging.INFO,
    handlers=[console_handler, file_handler],
)

# 为核心模块打开更详细的调试日志
for logger_name in [
    "app",
    "app.services",
    "app.services.vector_store",
    "app.services.crawler",
]:
    logging.getLogger(logger_name).setLevel(logging.DEBUG)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ========== Startup ==========
    print("🚀 Starting up...")

    # 1. Initialize database tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 2. Initialize Milvus Lite and VectorStore (preload embedding model)
    from .services.vector_store import get_vector_store
    print("🔄 Initializing VectorStore and preloading embedding model...")
    vector_store = get_vector_store()  # This will trigger model loading during startup
    print("✅ VectorStore initialized successfully.")

    yield
    # ========== Shutdown ==========
    print("🛑 Shutting down...")
    # Optional: close DB engine
    await engine.dispose()


app = FastAPI(
    title="Web Agent",
    description="Autonomous web exploration and QA agent",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://localhost", "http://127.0.0.1"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(tasks.router, prefix="/api", tags=["tasks"])
app.include_router(qa.router, prefix="/api", tags=["qa"])
app.include_router(ws.router, prefix="/ws", tags=["ws"])


@app.get("/health", tags=["health"])
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}