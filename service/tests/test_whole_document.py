from __future__ import annotations

import json

import pymupdf
import pytest

from powermind_rag import whole_document as whole
from powermind_rag.whole_document import Page, Plan, answer_from_every_page, make_plan

PAGES = [
    Page("results", 1, "Number | Name | CGPA\nA1 | ASHA RAO | 6.90\nA2 | BINA SEN | 8.10"),
    Page("results", 2, "Number | Name | CGPA\nA3 | CARL DIAZ | 7.00\nA4 | DEV NAIR | 0.00\nA5 | ELA ROY | absent"),
]
PLAN = {
    "scope": "records",
    "record": "students",
    "fields": ["Number", "Name", "CGPA"],
    "filters": [{"field": "CGPA", "op": "<", "value": 7}],
    "title": "students with a CGPA below 7",
}
ROWS = {1: [["A1", "ASHA RAO", "6.90"], ["A2", "BINA SEN", "8.10"]], 2: [["A3", "CARL DIAZ", "7.00"], ["A4", "DEV NAIR", "0.00"], ["A5", "ELA ROY", "absent"]]}


class FakeLLM:
    """Returns a plan, then the rows for whichever page is asked about."""

    def __init__(self, plan, *replies_by_attempt):
        self.plan = plan
        self.replies = replies_by_attempt or (ROWS,)
        self.attempts = {1: 0, 2: 0}

    def generate(self, system, user, max_new_tokens=512):
        if "Decide how to answer" in user:
            return json.dumps(self.plan)
        page = 1 if "ASHA" in user else 2
        reply = self.replies[min(self.attempts[page], len(self.replies) - 1)][page]
        self.attempts[page] += 1
        return json.dumps({"rows": reply})


@pytest.fixture(autouse=True)
def empty_cache():
    whole._read_cache.clear()


def test_condition_is_applied_exactly_across_every_page():
    answer = answer_from_every_page(FakeLLM(PLAN), "list all students below 7", PAGES)
    assert "Found **2** students with a CGPA below 7, out of 5 students." in answer.text
    assert "| A1 | ASHA RAO | 6.90 | [p1:page] |" in answer.text and "| A4 | DEV NAIR | 0.00 | [p2:page] |" in answer.text
    assert "CARL" not in answer.text and "Read all 2 pages." in answer.text
    assert "Left out 1 of the students" in answer.text
    assert [chunk.citation for chunk in answer.retrieved] == ["[p1:page]", "[p2:page]"]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"filters": [], "operation": "average", "of": "CGPA"}, "The average CGPA is **5.5**, across 4 students."),
        ({"filters": [], "sort": {"field": "CGPA", "descending": True}, "limit": 1}, "| A2 | BINA SEN | 8.10 |"),
        ({"filters": [{"field": "Name", "op": "contains", "value": "roy"}]}, "Found **1**"),
    ],
)
def test_other_operations(change, expected):
    assert expected in answer_from_every_page(FakeLLM(PLAN | change), "which students", PAGES).text


def test_invented_values_make_the_page_unreadable_and_say_so():
    wrong = {1: ROWS[1], 2: [["A3", "CARL DIAZ", "5.55"]]}
    text = answer_from_every_page(FakeLLM(PLAN, wrong), "list all students below 7", PAGES).text
    assert "5.55" not in text
    assert "This may be incomplete" in text and "(page 2)" in text


def test_misspelled_name_blank_value_and_repeated_heading_are_put_right():
    first = {1: [["Number", "Name", "CGPA"], ["A1", "ASHA RAAO", None], ROWS[1][1]], 2: ROWS[2]}
    second = {1: [["A1", "ASHA RAAO", "6.90"], ROWS[1][1]], 2: ROWS[2]}
    text = answer_from_every_page(FakeLLM(PLAN, first, second), "list all students below 7", PAGES).text
    assert "| A1 | ASHA RAO | 6.90 |" in text


def test_unreadable_document_is_an_error_not_a_partial_answer():
    with pytest.raises(RuntimeError, match="could not be read"):
        answer_from_every_page(FakeLLM(PLAN, {1: [["Z9", "NOBODY", "1.00"]], 2: [["Z9", "NOBODY", "1.00"]]}), "list all", PAGES)


def test_follow_up_reuses_pages_already_read():
    llm = FakeLLM(PLAN)
    answer_from_every_page(llm, "list all students below 7", PAGES)
    answer_from_every_page(llm, "count all students below 7", PAGES)
    assert llm.attempts[1] == 1


@pytest.mark.parametrize(
    "plan", [{"scope": "lookup"}, {"scope": "records", "fields": []}, PLAN | {"filters": [{"field": "Age", "op": "<", "value": 7}]}]
)
def test_unusable_plans_use_search(plan):
    assert make_plan(FakeLLM(plan), "list all students", PAGES) == Plan("lookup")


def test_simple_question_needs_no_plan():
    assert make_plan(None, "What is the CGPA of A1?", PAGES).scope == "lookup"


def test_remark_beside_the_last_column_stays_separate(tmp_path):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for y, cells in enumerate([("Number", "SGPA", "CGPA", ""), ("A1", "3.00", "6.04", "CREDIT(S)"), ("A2", "7.10", "6.96", ""), ("A3", "8.10", "8.20", "")]):
            for x, text in zip((60, 200, 300, 345), cells):
                page.insert_text((x, 100 + y * 20), text)
        pdf.save(tmp_path / "marks.pdf")
    whole.save_page_text(tmp_path / "marks.pdf", tmp_path)
    text = json.loads((tmp_path / whole.PAGE_TEXT_FILE).read_text(encoding="utf-8"))["1"]
    assert "| A1 | 3.00 | 6.04 | CREDIT(S) |" in text
