from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from powermind_rag import agent as agent_module
from powermind_rag.agent import DocumentAgent, calculate
from powermind_rag.pipeline import MultimodalRAGPipeline
from powermind_rag.schema import TextChunkRecord
from powermind_rag.text_index import HybridTextIndex


def _record(document, page, label, text):
    return TextChunkRecord(text, [1.0, 0.0], f"{document}:{label}", document, page, "text", "Context", {"chunk_label": label})


class ScriptedLLM:
    """Replays messages, and keeps what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.allowed: list[bool] = []
        self.messages: list[dict] = []

    def chat(self, messages, tools, allow_tools=True):
        self.messages = list(messages)
        self.allowed.append(allow_tools)
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def _call(name, **arguments):
    return {"content": None, "tool_calls": [{"id": "1", "function": {"name": name, "arguments": json.dumps(arguments)}}]}


@pytest.fixture
def make_agent(tmp_path):
    def build(*replies, documents=("report",)):
        pipeline = object.__new__(MultimodalRAGPipeline)
        pipeline.config = SimpleNamespace(
            text_top_k=12, final_top_k=16, rrf_k=60, local_only=True, relevance_provider="none", storage_dir=tmp_path
        )
        embedder = SimpleNamespace(encode_queries=lambda queries: np.array([[1.0, 0.0]], dtype="float32"))
        pipeline.text_index = HybridTextIndex(embedder)
        pipeline.text_records = [
            _record("report", 2, "c1", "Airports EBITDA 2,157 total income 5,882"),
            _record("private", 1, "c1", "Airports secret 9,999"),
        ]
        pipeline.text_index.build(pipeline.text_records)
        pipeline.visual_index = None
        llm = ScriptedLLM(*replies)
        pipeline._agent_llm = lambda: llm
        pipeline._generation_llm = lambda: None  # these questions never need every page
        return DocumentAgent(pipeline, list(documents)), llm

    return build


def _finish(agent, question="What is the Airports margin?"):
    events = list(agent.run(question))
    return events[:-1], events[-1]


def test_searches_calculates_and_cites(make_agent):
    agent, _ = make_agent(
        _call("search", query="Airports EBITDA"),
        _call("calculate", expression="2,157 / 5,882 * 100"),
        {"content": "The margin was 36.67% [p2:c1]."},
    )
    steps, final = _finish(agent)
    assert [step["tool"] for step in steps] == ["search", "calculate"]
    assert final["unverified"] == []
    assert [chunk.page_number for chunk in final["answer"].retrieved] == [2]


def test_unsupported_figure_is_sent_back_then_flagged(make_agent):
    agent, llm = make_agent(_call("search", query="Airports"), {"content": "It was 4,321 [p2:c1] [p9:c9]."})
    steps, final = _finish(agent)
    assert steps[-1]["tool"] == "check"
    assert "4321" in llm.messages[-1]["content"]
    assert final["unverified"] == ["[p9:c9]", "4321"]


def test_badly_formed_citations_are_tidied_or_flagged(make_agent):
    agent, _ = make_agent(_call("search", query="Airports"), {"content": "2,157 [p2:c1, report] and 5,882 [p2:c1-3]"})
    _, final = _finish(agent)
    assert final["answer"].text == "2,157 [p2:c1] and 5,882 [p2:c1-3]"
    assert final["unverified"] == ["[p2:c1-3]"]


def test_only_selected_documents_can_be_read(make_agent):
    agent, llm = make_agent(
        _call("search", query="Airports secret"), _call("read_page", document="private", page=1), {"content": "Done"}
    )
    steps, _ = _finish(agent)
    assert steps[-1]["tool"] == "error"
    assert "9,999" not in json.dumps(llm.messages)


def test_stops_offering_tools_after_the_step_limit(make_agent):
    agent, llm = make_agent(_call("search", query="Airports"))
    steps, final = _finish(agent)
    assert len(steps) == agent_module.MAX_STEPS
    assert llm.allowed[-1] is False
    assert final["answer"].text == "Not found in the document."


def test_bad_tool_calls_are_reported_to_the_model(make_agent):
    broken = {"content": None, "tool_calls": [{"id": "1", "function": {"name": "search", "arguments": "{oops"}}]}
    agent, llm = make_agent(broken, _call("delete_everything"), {"content": "Not found in the document."})
    steps, _ = _finish(agent)
    assert [step["detail"] for step in steps] == [
        "The tool call was not valid JSON.",
        "There is no tool called delete_everything.",
    ]


def test_search_can_name_a_document_and_ignores_unknown_options(make_agent):
    agent, _ = make_agent(
        _call("search", query="Airports", document="report", limit=3),
        _call("search", query="Airports", document="private"),
        _call("search"),
        {"content": "Not found in the document."},
    )
    steps, _ = _finish(agent)
    assert [step["tool"] for step in steps] == ["search", "error", "error"]


@pytest.mark.parametrize(("expression", "result"), [("(2,157 - 1426) / 1426 * 100", 51.262), ("-5 + 2 * 3", 1)])
def test_calculate(expression, result):
    assert calculate(expression) == pytest.approx(result, abs=0.001)


@pytest.mark.parametrize("expression", ["__import__('os')", "9 ** 999999", "1 / 0", "a + 1", "True + 1", "2 +"])
def test_calculate_refuses_anything_else(expression):
    with pytest.raises(ValueError):
        calculate(expression)
