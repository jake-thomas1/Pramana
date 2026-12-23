from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pymupdf
import pytest

from powermind_rag import evals
from powermind_rag.agent import calculate
from powermind_rag.config import REPO_ROOT


def _answer(text, *chunks):
    retrieved = [SimpleNamespace(document_id=d, page_number=p, citation=f"[p{p}:{c}]") for d, p, c in chunks]
    return SimpleNamespace(text=text, retrieved=retrieved, timings={"total": 1.0})


QUESTION = {"id": "x", "category": "table", "question": "?", "facts": [["2157"]], "pages": {"doc": [2]}}


@pytest.mark.parametrize("suite", evals.SUITES.values())
def test_every_expected_answer_is_on_its_listed_pages(suite):
    raw = json.loads((evals.EVALS_DIR / suite).read_text(encoding="utf-8"))
    pages = {}
    for name, document in raw["documents"].items():
        with pymupdf.open(REPO_ROOT / "service" / "data" / document["file"]) as pdf:
            pages[name] = [page.get_text() for page in pdf]
    for question in raw["questions"]:
        if "working" in question:  # each figure in the sum must be in the listed pages
            text = " ".join(pages[name][number - 1] for name, numbers in question["pages"].items() for number in numbers)
            for figure in re.findall(r"\d[\d.]*", question["working"]):
                assert figure in ("100", "1000") or evals.has_fact(text, [figure]), (question["id"], figure)
            assert evals.has_fact(f"{calculate(question['working']):.2f}", question["facts"][-1]) or any(
                evals.has_fact(f"{calculate(question['working']):.{places}f}%", question["facts"][-1]) for places in (0, 1)
            ), question["id"]
            continue
        if question["category"] == "reasoning":  # worked out from the page, not printed on it
            continue
        for name, numbers in question.get("pages", {}).items():
            for number in numbers:
                for fact in question["facts"]:
                    assert evals.has_fact(pages[name][number - 1], fact), (question["id"], name, number, fact)


@pytest.mark.parametrize(
    ("text", "found"),
    [("Rs. **2,157** crore", True), ("2157.5", False), ("12,157", False), ("2,157.", True), ("FY2157", False)],
)
def test_numbers_match_only_as_whole_numbers(text, found):
    assert evals.has_fact(text, ["2157"]) is found


def test_answer_and_citation_are_scored_separately():
    right_page = evals.score_answer(QUESTION, _answer("It was 2,157 [p2:c9].", ("doc", 2, "c9")))
    wrong_page = evals.score_answer(QUESTION, _answer("It was 2,157 [p5:c9].", ("doc", 5, "c9")))
    wrong_file = evals.score_answer(QUESTION, _answer("It was 2,157 [p2:c9].", ("other", 2, "c9")))
    assert [right_page["outcome"], right_page["cited"]] == ["correct", True]
    assert [wrong_page["outcome"], wrong_page["cited"]] == ["correct", False]
    assert wrong_file["cited"] is False


def test_page_number_in_a_citation_is_not_an_answer():
    question = QUESTION | {"facts": [["28"]]}
    assert evals.score_answer(question, _answer("The score improved [p28:c1]."))["outcome"] == "wrong"


def test_refusals_are_right_only_when_there_is_no_answer():
    refusal = _answer("Not found in the document.")
    assert evals.score_answer(QUESTION, refusal)["outcome"] == "refused"
    assert evals.score_answer(QUESTION | {"category": "unanswerable"}, refusal)["outcome"] == "correct"
    assert evals.score_answer(QUESTION | {"category": "unanswerable"}, _answer("Argentina"))["outcome"] == "wrong"


def test_refusal_may_explain_itself_but_must_come_first():
    assert evals.is_refusal("**Not found in the document.** There is no Airlines segment.")
    assert evals.is_refusal("Fallback: Not found in the document.")
    assert not evals.is_refusal("EBITDA was 450. The margin is not found in the document.")


def test_failed_calls_hide_keys_and_do_not_count_as_wrong(monkeypatch):
    waits = []
    monkeypatch.setattr(evals.time, "sleep", waits.append)

    def fail(*_):
        raise RuntimeError("HTTP 429 for key=abc123&x=1 using AIzaSecret and nvapi-secret")

    failed = evals.evaluate_question(SimpleNamespace(answer=fail), QUESTION, ["doc"])
    assert failed["outcome"] == "error"
    assert waits == [evals.RATE_LIMIT_WAIT_SECONDS]  # retried once after the limit resets
    assert not any(secret in failed["answer"] for secret in ("abc123", "AIzaSecret", "nvapi-secret"))
    passed = evals.evaluate_question(SimpleNamespace(answer=lambda *_: _answer("2157")), QUESTION, ["doc"])
    summary = evals.summarize([failed, passed])
    assert (summary["accuracy"], summary["errors"], summary["scored"]) == (1.0, 1, 1)
    assert evals.too_many_errors([failed] * 3) and not evals.too_many_errors([failed, passed, failed])
