"""
RAG Router
----------
Preserves the original single-turn RAG endpoints for backward compatibility.

POST /rag/ask     → single-turn query (no session / history)
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from app import demo
from app.dependencies import get_pipeline, get_pipeline_lock
from app.schemas import AnswerResponse, AskRequest, RetrievedChunkResponse

router = APIRouter(prefix="/rag", tags=["rag"])
logger = logging.getLogger(__name__)


def serialize_answer(answer: Any) -> AnswerResponse:
    return AnswerResponse(
        text=answer.text,
        is_fallback=answer.is_fallback,
        verifier_report=answer.verifier_report,
        retrieved=[
            RetrievedChunkResponse(
                id=chunk.id,
                document_id=chunk.document_id,
                page_number=chunk.page_number,
                modality=chunk.modality,
                rank=chunk.rank,
                score=chunk.score,
                citation=chunk.citation,
                metadata=chunk.metadata,
            )
            for chunk in answer.retrieved
        ],
    )


def _answer(pipeline: Any, request: AskRequest) -> Any:
    def answer() -> Any:
        return pipeline.answer(request.query, request.document_ids)

    if not demo.is_demo():
        return answer()
    from powermind_rag.llm import retry_when_busy  # noqa: PLC0415

    return retry_when_busy(answer)


@router.post("/ask", response_model=AnswerResponse)
async def ask(request: AskRequest, visitor: str | None = Depends(demo.get_visitor)) -> AnswerResponse:
    """
    Single-turn RAG query — no session or history.
    Preserved for backward compatibility with existing integrations.
    """
    demo.check_question(request.query)
    try:
        pipeline = get_pipeline()
    except RuntimeError as exc:  # missing API keys
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    lock = get_pipeline_lock()
    try:
        with demo.question_slot(visitor):
            async with lock:
                answer = await run_in_threadpool(_answer, pipeline, request)
    except (RuntimeError, TimeoutError) as exc:
        if "No ingested records" in str(exc):
            raise HTTPException(status_code=400, detail=str(exc))
        if demo.is_demo():
            logger.exception("Question failed")
            raise HTTPException(status_code=502, detail=demo.FAILED_MESSAGE) from exc
        # The pipeline reports failed provider calls (bad key, rate limit) this way.
        raise HTTPException(status_code=502, detail=str(exc)[:1024]) from exc
    return serialize_answer(answer)
