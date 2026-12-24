"""
Evaluation Router
-----------------
GET  /evals      → saved evaluation reports and the progress of a running one
POST /evals/run  → start an evaluation in the background
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app import demo
from app.dependencies import get_pipeline, get_pipeline_lock

router = APIRouter(prefix="/evals", tags=["evals"])
logger = logging.getLogger(__name__)

_state: dict[str, Any] = {"running": False, "done": 0, "total": 0, "error": None}
# Keeps a reference, because asyncio may otherwise drop the task mid-run.
_task: asyncio.Task | None = None


class RunRequest(BaseModel):
    note: str = Field("", max_length=200, description="What changed since the last run")
    suite: Literal["core", "multistep"] = "core"
    mode: Literal["standard", "agent"] = "standard"


async def _run(pipeline: Any, request: RunRequest) -> None:
    from powermind_rag import evals  # noqa: PLC0415

    lock = get_pipeline_lock()
    try:
        suite = evals.load_suite(request.suite)
        _state["total"] = len(suite["questions"])
        async with lock:
            retrieval = await run_in_threadpool(evals.evaluate_retrieval, pipeline, suite)
        results: list[dict[str, Any]] = []
        for question in suite["questions"]:
            # The lock is released between questions, so the chat keeps working.
            async with lock:
                results.append(
                    await run_in_threadpool(
                        evals.evaluate_question, pipeline, question, suite["document_ids"], request.mode
                    )
                )
            _state["done"] = len(results)
            if evals.too_many_errors(results):
                _state["error"] = f"Stopped after repeated errors, nothing was saved. {results[-1]['answer']}"
                return
        report = await run_in_threadpool(
            evals.build_report,
            pipeline.config,
            results,
            retrieval,
            request.note.strip(),
            request.suite,
            request.mode,
        )
        await run_in_threadpool(evals.save_report, report)
    except Exception:  # noqa: BLE001 - shown on the dashboard
        logger.exception("Evaluation failed")
        _state["error"] = "The evaluation failed. See the backend log for details."
    finally:
        _state["running"] = False


@router.get("")
def list_evals() -> dict[str, Any]:
    from powermind_rag import evals  # noqa: PLC0415

    return {"status": _state, "reports": evals.load_reports()}


@router.post("/run", status_code=202)
async def run_evals(request: RunRequest) -> dict[str, Any]:
    global _task
    if demo.is_demo():
        raise HTTPException(status_code=403, detail="Evaluations cannot be started from the demo.")
    if _state["running"]:
        raise HTTPException(status_code=409, detail="An evaluation is already running.")
    try:
        pipeline = get_pipeline()
    except RuntimeError as exc:  # missing API keys
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    _state.update(running=True, done=0, total=0, error=None)
    _task = asyncio.create_task(_run(pipeline, request))
    return _state
