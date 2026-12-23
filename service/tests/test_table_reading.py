from __future__ import annotations

import pymupdf
import pytest

from powermind_rag.config import REPO_ROOT
from powermind_rag.document import extract_pdf_text
from powermind_rag.grounding import keep_supported
from powermind_rag.pipeline import _local_propositions, _supported_by_grade, _trim_generation_text
from powermind_rag.schema import RetrievedChunk

DATA = REPO_ROOT / "service" / "data"


@pytest.fixture(scope="module")
def presentation(tmp_path_factory):
    """Pages of the earnings presentation by page number, only those the tests need."""
    numbers = (3, 20, 26)
    path = tmp_path_factory.mktemp("pdf") / "pages.pdf"
    with pymupdf.open(DATA / "AEL_Earnings_Presentation_Q2-FY26_copy.pdf") as source, pymupdf.open() as pdf:
        for number in numbers:
            pdf.insert_pdf(source, from_page=number - 1, to_page=number - 1)
        pdf.save(path)
    return dict(zip(numbers, extract_pdf_text(path)))


def _row(tables, start):
    return next(line for table in tables for line in table.splitlines() if line.startswith(start))


def test_rows_keep_their_label_values_and_empty_cells(presentation):
    tables = presentation[26].tables
    assert _row(tables, "| Road |") == "| Road | 8,038 | 14,588 | - | 14,588 | 15,172 | - | 15,172 |"
    assert _row(tables, "| Net External Debt |") == "| Net External Debt | 30,966 |  |  | 49,306 |  |  | 60,070 |"
    assert all("As at Mar-24" in table and "As at Sep-25" in table for table in tables)


def test_split_table_repeats_its_period_headings(presentation):
    table = next(table for table in presentation[20].tables if "Kurmitar" in table)
    assert table.index("H1-25") < table.index("Kurmitar")


def test_loose_table_values_are_not_stored_as_text(presentation):
    assert "38,035" not in presentation[26].text
    assert "Navi Mumbai" in presentation[3].text


def test_page_of_prose_has_no_tables(tmp_path):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Revenue grew in 2024 and 2025.\nNo table here.")
        path = tmp_path / "prose.pdf"
        pdf.save(path)
    assert extract_pdf_text(path)[0].tables == ()


PAGE = "Revenue 1,200 EBITDA 340 margin 28.3% in 2025, up from 1,100 and 310 in 2024"


def test_invented_description_is_dropped():
    assert keep_supported("Airports earned $300M, up from $275M\nTraffic 12.3M", PAGE) == ""
    assert keep_supported("| Airport A | +8% |", PAGE) == ""
    assert keep_supported("Revenue: $X.XXB", PAGE) == ""


def test_single_wrong_line_is_removed_and_the_rest_kept():
    text = "Bar chart of results\nRevenue 1,200 vs 1,100\nEBITDA 340 vs 310\nEBITDA 23,554\nMargin 28.3%"
    assert keep_supported(text, PAGE) == text.replace("EBITDA 23,554\n", "")


def test_scanned_page_description_is_kept():
    assert keep_supported("Total due 4,500", "") == "Total due 4,500"


def test_best_graded_chunks_come_first():
    chunks = [RetrievedChunk(str(i), "", "d", 1, "text", i, 0.0) for i in range(4)]
    graded = list(zip(chunks, (0.5, 0.1, 1.0, 0.5)))
    assert [chunk.id for chunk in _supported_by_grade(graded, 0.4)] == ["2", "0", "3"]


def test_table_rows_stay_on_separate_lines_for_the_model():
    assert _trim_generation_text("| a  | 1 |\n\n| b | 2 |", 100) == "| a | 1 |\n| b | 2 |"


def test_bullets_are_stored_whole():
    bullets = [f"• Business {index} won the Outstanding Contribution award for its work" for index in range(12)]
    assert _local_propositions(" ".join(bullets)) == bullets


def test_long_passages_overlap_and_keep_every_word():
    words = [f"word{index}" for index in range(200)]
    passages = [passage.split() for passage in _local_propositions(" ".join(words))]
    assert all(left[-20:] == right[:20] for left, right in zip(passages, passages[1:]))
    assert passages[0][0] == "word0" and passages[-1][-1] == "word199"
