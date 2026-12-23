from __future__ import annotations

from powermind_rag.pipeline import MultimodalRAGPipeline, _query_identifiers
from powermind_rag.schema import TextChunkRecord
from powermind_rag.text_index import HybridTextIndex


def _record(label: str, page: int, text: str, document_id: str = "results") -> TextChunkRecord:
    return TextChunkRecord(
        chunk_id=f"{document_id}:{label}",
        document_id=document_id,
        page_number=page,
        modality="text",
        text=text,
        context_prefix="",
        embedding=[0.0],
        metadata={"chunk_label": label},
    )


def _pipeline(records: list[TextChunkRecord]) -> MultimodalRAGPipeline:
    pipeline = object.__new__(MultimodalRAGPipeline)
    pipeline.text_index = HybridTextIndex(embedder=None)
    pipeline.text_index.records = records
    return pipeline


def test_identifiers_exclude_words_and_reporting_periods():
    assert _query_identifiers("cgpa of u99zz001 in Q2FY26 and H1-FY2026 since 2024") == ["u99zz001"]


def test_exact_id_is_pinned_after_its_table_heading():
    pipeline = _pipeline(
        [
            _record("c1", 1, "1=SGPA; 2=CGPA"),
            _record("c2", 1, "U99ZZ002; 1=6.10; 2=6.66"),
            _record("c3", 2, "1=SGPA; 2=CGPA"),
            _record("c4", 2, "U99ZZ001; 1=7.10; 2=7.20"),
            _record("c5", 2, "U99ZZ0011; 1=9.10; 2=9.20"),
            _record("c6", 2, "U99ZZ001 CGPA 1.00", document_id="other"),
        ]
    )
    found = pipeline._identifier_evidence("cgpa of u99zz001", ["cgpa", "u99zz001"], {"results"})
    assert [chunk.id for chunk in found] == ["results:c3", "results:c4"]


def test_id_that_appears_everywhere_is_not_pinned():
    pipeline = _pipeline([_record(f"c{i}", i, "Form AB1234") for i in range(1, 10)])
    assert pipeline._identifier_evidence("total on AB1234", ["total"], set()) == []
