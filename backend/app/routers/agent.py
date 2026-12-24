"""
Agent Router
------------
POST /agent/ask  → answer in steps, streamed as one JSON object per line
"""
from __future__ import annotations

import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app import demo
from app.dependencies import get_pipeline
from app.routers.rag import serialize_answer
from app.schemas import AskRequest

router = APIRouter(prefix="/agent", tags=["agent"])
logger = logging.getLogger(__name__)


class AgentStream(StreamingResponse):
    """JSON lines that free the visitor's place at the end, even if they leave early."""

    def __init__(self, events: Iterator[str], visitor: str | None) -> None:
        super().__init__(events, media_type="application/x-ndjson")
        self.visitor = visitor

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            demo.finish_question(self.visitor)


@router.post("/ask")
def ask(request: AskRequest, visitor: str | None = Depends(demo.get_visitor)) -> StreamingResponse:
    """The agent only reads the index, so it runs alongside other questions."""
    from powermind_rag.agent import DocumentAgent  # noqa: PLC0415
    from powermind_rag.llm import redact_secrets  # noqa: PLC0415

    demo.check_question(request.query)
    try:
        agent = DocumentAgent(get_pipeline(), request.document_ids)
    except RuntimeError as exc:  # missing API keys or no documents
        raise HTTPException(status_code=503, detail=redact_secrets(str(exc))[:1024]) from exc

    def events() -> Iterator[str]:
        try:
            for event in agent.run(request.query):
                if event["type"] == "answer":
                    answer = serialize_answer(event["answer"])
                    event = {
                        "type": "answer",
                        "answer": answer.text,
                        "sources": [chunk.model_dump() for chunk in answer.retrieved],
                        "unverified": event["unverified"],
                    }
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as exc:  # noqa: BLE001 - the response has started, so report it in the stream
            logger.exception("Agent failed")
            error = demo.FAILED_MESSAGE if demo.is_demo() else redact_secrets(str(exc))[:500]
            yield json.dumps({"type": "error", "error": error}) + "\n"

    # Before the response starts, so a visitor over the limit gets a normal error
    demo.start_question(visitor)
    return AgentStream(events(), visitor)
