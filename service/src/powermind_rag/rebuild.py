"""Rebuild a stored document from its PDF without calling any API.

    python -m powermind_rag.rebuild data/report.pdf [more.pdf ...]

Saved AI page descriptions are reused, after checking them against the PDF.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from powermind_rag.config import RAGConfig
from powermind_rag.pipeline import MultimodalRAGPipeline, _load_visual_page_analysis


class _OfflinePipeline(MultimodalRAGPipeline):
    def _load_or_analyze_visual_pages(self, *, cache_path: Path, **_):
        return _load_visual_page_analysis(cache_path), []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdfs", nargs="+", type=Path)
    args = parser.parse_args()
    config = replace(RAGConfig.from_env(), mistral_api_key=None, enable_visual_understanding=True)
    for pdf in args.pdfs:
        report = _OfflinePipeline(config).ingest_pdf(pdf)
        print(
            f"{report['document_id']}: {report['text_records']} chunks, "
            f"rejected AI descriptions for pages {report['rejected_descriptions'] or 'none'}"
        )


if __name__ == "__main__":
    main()
