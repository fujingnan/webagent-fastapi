#!/usr/bin/env python3
"""FastAPI application launcher for debugging."""

import sys
import os
import asyncio
from pathlib import Path

# Add the backend directory to Python path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

# Change to backend directory
os.chdir(backend_dir)

# Import and run the app
from app.main import app
import uvicorn

if __name__ == "__main__":
    # 强制使用标准事件循环，避免uvloop与调试器的冲突
    asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
        loop="asyncio"  # 强制使用asyncio而不是uvloop
    )