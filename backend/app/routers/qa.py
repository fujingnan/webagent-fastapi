"""QA endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas import QARequest, QAResponse
from app.services.qa_service import QAService

router = APIRouter()


@router.post("/qa/query", response_model=QAResponse)
async def query_qa(payload: QARequest) -> QAResponse:
    return await QAService().answer(payload)
