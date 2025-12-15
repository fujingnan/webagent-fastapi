#!/usr/bin/env python3
"""诊断脚本：检查所有服务状态"""

import asyncio
import sys
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from app.config import get_settings
from app.services.log_stream import task_log_stream
from redis import Redis
from app.celery_app import celery_app

settings = get_settings()

async def diagnose():
    print("🔍 诊断WebAgent服务状态...")
    
    # 1. 检查Redis连接
    print("\n1. 检查Redis连接...")
    try:
        redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
        redis_client.ping()
        print("✅ Redis连接正常")
    except Exception as e:
        print(f"❌ Redis连接失败: {e}")
        return
    
    # 2. 检查Celery状态
    print("\n2. 检查Celery状态...")
    try:
        inspect = celery_app.control.inspect()
        stats = inspect.stats()
        if stats:
            print(f"✅ Celery Worker状态: {list(stats.keys())}")
            for worker, worker_stats in stats.items():
                print(f"   - {worker}: {worker_stats.get('pool', {}).get('max-concurrency', 'unknown')} 并发")
        else:
            print("❌ 没有活跃的Celery Worker")
    except Exception as e:
        print(f"❌ Celery状态检查失败: {e}")
    
    # 3. 测试日志流
    print("\n3. 测试日志流...")
    try:
        test_task_id = "test_diagnostic"
        await task_log_stream.publish_async(test_task_id, {
            "type": "info", 
            "message": "诊断测试消息"
        })
        print("✅ 日志流发布成功")
    except Exception as e:
        print(f"❌ 日志流测试失败: {e}")
    
    # 4. 检查数据库连接
    print("\n4. 检查数据库连接...")
    try:
        from app.database import engine
        async with engine.begin() as conn:
            await conn.execute("SELECT 1")
        print("✅ 数据库连接正常")
    except Exception as e:
        print(f"❌ 数据库连接失败: {e}")

if __name__ == "__main__":
    asyncio.run(diagnose())