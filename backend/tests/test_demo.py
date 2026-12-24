import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "service" / "src")]

HEADERS = {"X-Demo-Key": "test-key", "X-Visitor-Id": "visitor-1"}


class FakePipeline:
    error: Exception | None = None

    def answer(self, query, document_ids):
        if self.error:
            raise self.error
        return SimpleNamespace(text="42", is_fallback=False, verifier_report={}, retrieved=[])


@pytest.fixture
def demo(monkeypatch):
    """The app as it starts with DEMO_MODE on, without loading the real reports."""
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("DEMO_KEY", "test-key")
    for name in [name for name in sys.modules if name == "app" or name.startswith("app.")]:
        del sys.modules[name]
    from app import demo as demo_module
    from app import main
    from app.routers import agent, rag

    pipeline = FakePipeline()
    monkeypatch.setattr(rag, "get_pipeline", lambda: pipeline)
    monkeypatch.setattr(agent, "get_pipeline", lambda: pipeline)
    monkeypatch.setattr(demo_module, "limiter", demo_module.QuestionLimiter(per_visitor=2, total=3, at_once=2))
    # Without "with", the client skips startup, which would load the reports
    return SimpleNamespace(client=TestClient(main.app), module=demo_module, pipeline=pipeline)


def ask(demo, headers=HEADERS, query="What was EBITDA?", path="/rag/ask"):
    return demo.client.post(path, json={"query": query}, headers=headers)


def test_uploads_chats_and_docs_are_not_served(demo):
    for path in ["/ingest/files", "/history/sessions", "/docs", "/openapi.json"]:
        assert demo.client.get(path).status_code == 404
    assert demo.client.post("/ingest/file", files={"file": ("a.txt", b"x")}).status_code == 404
    assert demo.client.post("/chat/sessions", json={}).status_code == 404
    assert demo.client.post("/evals/run", json={}).status_code == 403


@pytest.mark.parametrize("path", ["/rag/ask", "/agent/ask"])
def test_only_the_website_can_ask(demo, path):
    assert ask(demo, headers={}, path=path).status_code == 403
    assert ask(demo, headers={**HEADERS, "X-Demo-Key": "wrong"}, path=path).status_code == 403
    assert ask(demo, headers={"X-Demo-Key": "test-key"}, path=path).status_code == 403


def test_refuses_questions_without_a_configured_key(demo, monkeypatch):
    monkeypatch.delenv("DEMO_KEY")
    assert ask(demo, headers={**HEADERS, "X-Demo-Key": ""}).status_code == 503


def test_limits_per_visitor_and_in_total(demo):
    assert [ask(demo).status_code for _ in range(3)] == [200, 200, 429]
    other = {**HEADERS, "X-Visitor-Id": "visitor-2"}
    assert ask(demo, headers=other).status_code == 200
    assert "limit for today" in ask(demo, headers=other).json()["detail"]


def test_long_questions_are_refused_and_not_counted(demo):
    assert ask(demo, query="x" * 501).status_code == 422
    assert [ask(demo).status_code for _ in range(2)] == [200, 200]


def test_errors_hide_details_and_free_the_place(demo):
    demo.pipeline.error = RuntimeError("provider said: secret detail")
    response = ask(demo)
    assert response.status_code == 502
    assert "secret detail" not in response.text
    demo.pipeline.error = None
    assert ask(demo).status_code == 200


def test_agent_answers_count_and_free_the_place(demo, monkeypatch):
    import powermind_rag.agent

    class FakeAgent:
        def __init__(self, *args):
            pass

        def run(self, question):
            yield {"type": "step", "tool": "search", "title": "t", "detail": "d"}
            raise RuntimeError("secret detail")

    monkeypatch.setattr(powermind_rag.agent, "DocumentAgent", FakeAgent)
    first = ask(demo, path="/agent/ask")
    assert first.status_code == 200
    assert "secret detail" not in first.text and "could not finish" in first.text
    assert [ask(demo, path="/agent/ask").status_code for _ in range(2)] == [200, 429]


def test_one_question_at_a_time_and_a_new_day_resets(demo):
    day = ["2026-01-01"]
    limiter = demo.module.QuestionLimiter(per_visitor=1, total=10, at_once=2, today=lambda: day[0])
    limiter.start("a")
    with pytest.raises(HTTPException, match="still being answered"):
        limiter.start("a")
    limiter.start("b")
    with pytest.raises(HTTPException, match="busy"):
        limiter.start("c")
    limiter.finish("a")
    with pytest.raises(HTTPException, match="Come back tomorrow"):
        limiter.start("a")
    day[0] = "2026-01-02"
    limiter.start("a")
