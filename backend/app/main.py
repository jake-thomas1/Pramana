"""
Pramana Backend - App Factory
-----------------------------
Mounts compatibility API routers and handles startup database init.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app import demo
from app.database import init_db
from app.dependencies import get_pipeline
from app.routers import agent, chat, evals, history, ingest, rag


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if demo.is_demo():
        await run_in_threadpool(_warm_up)
    else:
        init_db()
        ingest.fail_interrupted_ingests()
    yield


def _warm_up() -> None:
    """Load the reports and the search model before the first visitor asks."""
    try:
        pipeline = get_pipeline()
        pipeline.load_from_storage()
        pipeline.embedder.encode_queries(["warm up"])
    except Exception:  # noqa: BLE001 - keep serving, so the host shows the log instead of a crash loop
        logger.exception("Could not load the demo. Check the API keys.")


app = FastAPI(
    title="Pramana API",
    description=(
        "Pramana document QA backend.\n\n"
        "- **/rag** - original compatibility route\n"
        "- Production RAG lives in service/src/powermind_rag."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if demo.is_demo() else "/docs",
    redoc_url=None if demo.is_demo() else "/redoc",
    openapi_url=None if demo.is_demo() else "/openapi.json",
)

if not demo.is_demo():
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Uploads and saved chats stay off the public demo
    app.include_router(chat.router)
    app.include_router(history.router)
    app.include_router(ingest.router)

app.include_router(rag.router)
app.include_router(evals.router)
app.include_router(agent.router)


@app.get("/", tags=["health"])
async def root():
    return {"status": "ok", "service": "Pramana API", "version": "1.0.0"}


@app.get("/health", tags=["health"])
async def health():
    return {"status": "healthy"}
