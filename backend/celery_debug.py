#!/usr/bin/env python3
"""Celery worker launcher for debugging environment."""

import asyncio
import sys
import os
from pathlib import Path

# Add backend directory to Python path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

# Change to backend directory
os.chdir(backend_dir)

# Import Celery app
from app.celery_app import celery_app

if __name__ == "__main__":
    # 设置调试环境变量
    os.environ['DEBUG'] = '1'
    
    # 使用标准事件循环策略
    asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())
    
    # 启动Celery worker
    celery_app.worker_main([
        'worker',
        '--loglevel=info',
        '--concurrency=1',  # 调试时使用单进程
        '--without-gossip',
        '--without-mingle',
        '--without-heartbeat',
    ])