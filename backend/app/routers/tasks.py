"""Task management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_session
from app.models import CrawlTask, FunctionalPath, Page, Site
from app.schemas import (
    FunctionalPathOut,
    PageSummary,
    ResumeLoginRequest,
    TaskCreate,
    TaskResponse,
    TaskStatusResponse,
)
from app.services.log_stream import task_log_stream
from app.services.task_manager import (
    cancel_task as cancel_crawl_task,
    enqueue_crawl,
    get_status as fetch_status,
    mark_login_resume,
)

settings = get_settings()
router = APIRouter()


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_task(
    payload: TaskCreate,
    session: AsyncSession = Depends(get_session),
) -> TaskResponse:
    site = Site(
        url=str(payload.url),
        depth_limit=payload.depth_limit or settings.max_crawl_depth,
        max_pages=payload.max_pages or settings.max_pages,
        status="pending",
    )
    session.add(site)
    await session.flush()

    async_result = enqueue_crawl(
        site_id=site.id,
        start_url=str(payload.url),
        depth_limit=site.depth_limit,
        max_pages=site.max_pages,
        require_login_first=payload.require_login_first,
        skip_login=payload.skip_login,
    )

    crawl_entry = CrawlTask(site_id=site.id, task_id=async_result.id, status="queued")
    session.add(crawl_entry)
    await session.commit()

    return TaskResponse(task_id=async_result.id, site_id=site.id, status="queued")


@router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str, session: AsyncSession = Depends(get_session)) -> TaskStatusResponse:
    result = await session.scalar(select(CrawlTask).where(CrawlTask.task_id == task_id))
    if not result:
        raise HTTPException(status_code=404, detail="Task not found")

    celery_status = fetch_status(task_id)
    if celery_status:
        result.status = celery_status["status"]
        result.error = celery_status.get("error")
        await session.commit()

    return TaskStatusResponse(task_id=task_id, status=result.status, error=result.error)


@router.delete("/tasks/{task_id}")
async def cancel_task(task_id: str) -> dict[str, str]:
    await cancel_crawl_task(task_id)
    return {"status": "cancelled"}


@router.get("/sites/{site_id}/pages", response_model=list[PageSummary])
async def list_pages(site_id: int, session: AsyncSession = Depends(get_session)) -> list[PageSummary]:
    pages = (await session.scalars(select(Page).where(Page.site_id == site_id))).all()
    return [PageSummary.model_validate(page) for page in pages]


@router.get("/sites/{site_id}/paths", response_model=list[FunctionalPathOut])
async def list_paths(site_id: int, session: AsyncSession = Depends(get_session)) -> list[FunctionalPathOut]:
    paths = (await session.scalars(select(FunctionalPath).where(FunctionalPath.site_id == site_id))).all()
    response: list[FunctionalPathOut] = []
    for path in paths:
        path_model = FunctionalPathOut(
            id=path.id,
            action_path=list(path.action_path or []),
            action_label=path.action_label,
            xpath=path.xpath,
            page_id=path.page_id,
        )
        response.append(path_model)
    return response


@router.post("/tasks/{task_id}/login/resume")
async def resume_login(task_id: str, payload: ResumeLoginRequest) -> dict[str, str]:
    mark_login_resume(task_id, payload.token)
    await task_log_stream.publish_async(
        task_id,
        {"type": "login_resumed", "token": payload.token},
    )
    return {"status": "resumed"}
