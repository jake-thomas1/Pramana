"""
Agent Router
------------
POST /agent/ask  → answer in steps, streamed as one JSON object per line
"""
from __future__ import annotations

import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.dependencies import get_pipeline
from app.routers.rag import serialize_answer
from app.schemas import AskRequest

router = APIRouter(prefix="/agent", tags=["agent"])
logger = logging.getLogger(__name__)


@router.post("/ask")
def ask(request: AskRequest) -> StreamingResponse:
    """The agent only reads the index, so it runs alongside other questions."""
    from powermind_rag.agent import DocumentAgent  # noqa: PLC0415
    from powermind_rag.llm import redact_secrets  # noqa: PLC0415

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
            yield json.dumps({"type": "error", "error": redact_secrets(str(exc))[:500]}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")
