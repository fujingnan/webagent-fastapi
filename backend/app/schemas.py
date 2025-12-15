"""Pydantic schemas for API IO."""

from __future__ import annotations

from datetime import datetime
from typing import List

from pydantic import BaseModel, HttpUrl, field_validator

from app.models import PageType


class SiteCreate(BaseModel):
    url: HttpUrl
    depth_limit: int | None = None
    max_pages: int | None = None


class SiteOut(BaseModel):
    id: int
    url: HttpUrl
    status: str
    depth_limit: int
    max_pages: int
    created_at: datetime

    class Config:
        from_attributes = True


class TaskCreate(BaseModel):
    url: HttpUrl

    depth_limit: int | None = None
    max_pages: int | None = None
    require_login_first: bool = False
    skip_login: bool = False


class TaskResponse(BaseModel):
    task_id: str
    site_id: int
    status: str


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    error: str | None = None


class PageSummary(BaseModel):
    id: int
    url: HttpUrl
    depth: int
    title: str | None
    summary: str | None
    page_type: PageType

    class Config:
        from_attributes = True


class FunctionalPathOut(BaseModel):
    id: int
    action_path: list[str]
    action_label: str
    xpath: str | None
    page_id: int

    class Config:
        from_attributes = True


class QARequest(BaseModel):
    site_id: int
    question: str

    @field_validator("question")
    def validate_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question cannot be empty")
        return value


class QAResponse(BaseModel):
    answer: str
    confidence: float
    sources: List[PageSummary]


class ResumeLoginRequest(BaseModel):
    token: str
