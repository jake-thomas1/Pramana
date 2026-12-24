import pytest

from powermind_rag import llm
from powermind_rag.llm import GeminiToolLLM, StandbyChatLLM, retry_when_busy


class Primary:
    calls = 0
    fails = True

    def generate(self, system, user, max_new_tokens=512):
        self.calls += 1
        if self.fails:
            raise TimeoutError("The read operation timed out")
        return "primary"


class Standby:
    def generate_with_images(self, system, user, image_paths, max_new_tokens=512):
        return "standby"


def test_switches_to_the_standby_and_back(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    primary = Primary()
    model = StandbyChatLLM(primary, Standby())
    assert [model.generate("s", "u") for _ in range(3)] == ["standby"] * 3
    assert primary.calls == 1  # not asked again while it is failing
    primary.fails = False
    now[0] += StandbyChatLLM.PAUSE_SECONDS
    assert model.generate("s", "u") == "primary"


def test_the_agent_moves_to_gemini_and_stays_there(monkeypatch):
    sent = []

    class ToolPrimary:
        calls = 0

        def chat(self, messages, tools, allow_tools=True):
            self.calls += 1
            raise RuntimeError("503")

    gemini = GeminiToolLLM("key", "model")
    monkeypatch.setattr(gemini, "_complete", lambda payload: sent.append(payload) or {"content": "ok"})
    primary = ToolPrimary()
    model = StandbyChatLLM(primary, Standby(), gemini)
    call = {"id": "1", "type": "function", "function": {"name": "search", "arguments": "{}"}}

    assert model.chat([{"role": "assistant", "tool_calls": [call]}], [{}]) == {"content": "ok"}
    assert sent[0]["messages"][0]["tool_calls"][0]["extra_content"]  # NVIDIA's call gets the stand-in
    assert "extra_content" not in call

    model._paused_until = 0.0
    signed = {**call, "extra_content": {"google": {"thought_signature": "real"}}}
    model.chat([{"role": "assistant", "tool_calls": [signed]}], [{}], allow_tools=False)
    assert primary.calls == 1
    assert sent[1]["messages"][0]["tool_calls"][0] == signed
    assert "tools" not in sent[1]


def test_tries_once_more_when_the_service_is_busy(monkeypatch):
    waits = []
    monkeypatch.setattr(llm.time, "sleep", waits.append)

    def replies(*items):
        queue = list(items)

        def call():
            reply = queue.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        return call

    assert retry_when_busy(replies(RuntimeError("HTTP 429: quota"), "ok")) == "ok"
    assert retry_when_busy(replies(RuntimeError("HTTP 503: overloaded"), "ok")) == "ok"
    assert waits == [60, 5]
    with pytest.raises(RuntimeError, match="500"):
        retry_when_busy(replies(RuntimeError("HTTP 500"), "not reached"))
