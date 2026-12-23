"""Score the RAG pipeline against questions with known answers.

Scoring is rule-based: no model marks its own homework, and the same answer always
gets the same score. Run `python -m powermind_rag.evals` for a full evaluation, or add
`--retrieval-only` to compare the search methods without calling any API.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

from powermind_rag.agent import answer_with_agent
from powermind_rag.config import REPO_ROOT
from powermind_rag.llm import redact_secrets
from powermind_rag.pipeline import NOT_FOUND, _expand_query
from powermind_rag.rrf import reciprocal_rank_fusion

EVALS_DIR = REPO_ROOT / "service" / "evals"
RESULTS_DIR = EVALS_DIR / "results"
SEARCH_DEPTH = 10
MAX_CONSECUTIVE_ERRORS = 3
RATE_LIMIT_WAIT_SECONDS = 60
SUITES = {"core": "questions.json", "multistep": "questions_multistep.json"}
MODES = ("standard", "agent")


def load_suite(name: str = "core") -> dict[str, Any]:
    """Load the questions, with page references keyed by document ID."""
    suite = json.loads((EVALS_DIR / SUITES[name]).read_text(encoding="utf-8"))
    ids = {name: document["id"] for name, document in suite["documents"].items()}
    for question in suite["questions"]:
        question.setdefault("facts", [])
        question["pages"] = {ids[name]: pages for name, pages in question.get("pages", {}).items()}
    return {"name": name, "document_ids": list(ids.values()), "questions": suite["questions"]}


# --- Scoring -----------------------------------------------------------------


def _normalize(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d)", "", text.replace("*", ""))
    return " ".join(text.lower().split())


def has_fact(text: str, alternatives: list[str]) -> bool:
    """True if any accepted wording appears, matching numbers only as whole numbers."""
    haystack = _normalize(text)
    return any(
        re.search(rf"(?<![\w.]){re.escape(_normalize(fact))}(?!\w|\.\d)", haystack) for fact in alternatives
    )


def is_refusal(text: str) -> bool:
    """True if the answer opens by saying it was not found. An explanation may follow."""
    return re.sub(r"^fallback: ", "", _normalize(text)).startswith(_normalize(NOT_FOUND).rstrip("."))


def _strip_citations(text: str) -> str:
    return re.sub(r"\[p?\d+:[^\]]*\]", " ", text)


def cites_expected_page(text: str, retrieved: list, pages: dict[str, list[int]]) -> bool:
    """True if a citation in the answer points at a page that holds the answer."""
    sources = {chunk.citation: chunk for chunk in retrieved}
    for citation, page in re.findall(r"(\[p?(\d+):[^\]]*\])", text):
        chunk = sources.get(citation)
        if chunk is not None:
            if chunk.page_number in pages.get(chunk.document_id, []):
                return True
        elif any(
            int(page) in pages.get(item.document_id, []) and item.page_number == int(page) for item in retrieved
        ):
            return True
    return False


def score_answer(question: dict[str, Any], answer: Any) -> dict[str, Any]:
    refused = is_refusal(answer.text)
    if question["category"] == "unanswerable":
        outcome = "correct" if refused else "wrong"
        cited = None
    else:
        # Page numbers inside citations must not count as answers.
        prose = _strip_citations(answer.text)
        found = all(has_fact(prose, fact) for fact in question["facts"])
        outcome = "refused" if refused else "correct" if found else "wrong"
        cited = None if refused else cites_expected_page(answer.text, answer.retrieved, question["pages"])
    return {
        "outcome": outcome,
        "cited": cited,
        "answer": answer.text,
        "seconds": round(answer.timings.get("total", 0.0), 2),
    }


def evaluate_question(
    pipeline: Any, question: dict[str, Any], document_ids: list[str], mode: str = "standard"
) -> dict[str, Any]:
    base = {key: question[key] for key in ("id", "category", "question")}
    base["expected"] = " · ".join(fact[0] for fact in question["facts"]) or NOT_FOUND
    for attempt in range(2):
        try:
            if mode == "agent":
                answer = answer_with_agent(pipeline, question["question"], document_ids)
            else:
                answer = pipeline.answer(question["question"], document_ids)
            return base | score_answer(question, answer)
        except Exception as exc:  # noqa: BLE001 - one failed API call must not lose the run
            message = redact_secrets(str(exc))[:300]
        # Free tiers limit calls per minute. The wait is not part of the answer time.
        if attempt or "429" not in message:
            break
        time.sleep(RATE_LIMIT_WAIT_SECONDS)
    return base | {"outcome": "error", "cited": None, "answer": message, "seconds": None}


# --- Search comparison -------------------------------------------------------


def _hit_rank(hits: list, pages: dict[str, list[int]]) -> int | None:
    for rank, hit in enumerate(hits, start=1):
        if hit.page_number in pages.get(hit.document_id, []):
            return rank
    return None


def evaluate_retrieval(pipeline: Any, suite: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare each search method alone with the combined search. Makes no API calls."""
    if not pipeline.text_records:
        pipeline.load_from_storage()
    index, wanted, total = pipeline.text_index, set(suite["document_ids"]), len(pipeline.text_records)
    ranks: dict[str, list[int | None]] = {"Keyword": [], "BM25": [], "Embeddings": [], "Combined": []}
    for question in suite["questions"]:
        if question["category"] == "unanswerable":
            continue
        expanded, terms = _expand_query(question["question"])
        depth = pipeline.config.text_top_k
        keyword, bm25, dense = (
            pipeline._search_documents(search, query, depth, wanted, total)
            for search, query in (
                (index.keyword_search, terms),
                (index.bm25_search, expanded),
                (index.dense_search, expanded),
            )
        )
        combined = reciprocal_rank_fusion([keyword, bm25, dense], k=pipeline.config.rrf_k)
        for name, hits in zip(ranks, (keyword, bm25, dense, combined)):
            ranks[name].append(_hit_rank(hits[:SEARCH_DEPTH], question["pages"]))
    return [
        {
            "method": name,
            "hit_at_3": _rate([rank is not None and rank <= 3 for rank in values]),
            "hit_at_10": _rate([rank is not None for rank in values]),
            "mrr": round(sum(1 / rank for rank in values if rank) / len(values), 3),
        }
        for name, values in ranks.items()
    ]


# --- Reports -----------------------------------------------------------------


def _rate(values: list[bool]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Failed API calls are counted separately, never as right or wrong answers."""
    scored = [item for item in results if item["outcome"] != "error"]
    answerable = [item for item in scored if item["category"] != "unanswerable"]
    unanswerable = [item for item in scored if item["category"] == "unanswerable"]
    seconds = [item["seconds"] for item in scored if item["seconds"] is not None]
    correct = [item for item in answerable if item["outcome"] == "correct"]
    return {
        "scored": len(scored),
        "errors": len(results) - len(scored),
        "accuracy": _rate([item["outcome"] == "correct" for item in answerable]),
        "refusal": _rate([item["outcome"] == "correct" for item in unanswerable]),
        "citation": _rate([bool(item["cited"]) for item in correct]),
        "median_seconds": round(median(seconds), 1) if seconds else None,
        "max_seconds": round(max(seconds), 1) if seconds else None,
        "categories": {
            category: {
                "correct": sum(item["outcome"] == "correct" for item in scored if item["category"] == category),
                "total": sum(item["category"] == category for item in scored),
            }
            for category in dict.fromkeys(item["category"] for item in results)
        },
    }


def _git_commit() -> str | None:
    try:
        run = lambda *args: subprocess.run(  # noqa: E731
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10, check=True
        ).stdout.strip()
        dirty = run("status", "--porcelain", "--", "service/src")
        return run("rev-parse", "--short", "HEAD") + ("+edits" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return None


def build_report(
    config: Any, results: list, retrieval: list, note: str = "", suite: str = "core", mode: str = "standard"
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "id": now.strftime("%Y%m%dT%H%M%SZ"),
        "created_at": now.isoformat(timespec="seconds"),
        "commit": _git_commit(),
        "note": note,
        "suite": suite,
        "mode": mode,
        "models": {
            "answers": config.nvidia_generation_model if config.generation_provider == "nvidia" else config.generation_provider,
            "relevance": config.gemini_relevance_model if config.relevance_provider == "gemini" else config.relevance_provider,
            "embeddings": config.local_embedding_model if config.embedding_provider == "local" else config.embedding_provider,
        },
        "summary": summarize(results),
        "retrieval": retrieval,
        "results": results,
    }


def save_report(report: dict[str, Any], directory: Path = RESULTS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report['id']}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_reports(directory: Path = RESULTS_DIR) -> list[dict[str, Any]]:
    """Saved reports, newest first. The first reports predate suites and modes."""
    return [
        {"suite": "core", "mode": "standard"} | json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(directory.glob("*.json"), reverse=True)
    ]


def too_many_errors(results: list[dict[str, Any]]) -> bool:
    """Stop early when the provider is down or the quota has run out."""
    tail = results[-MAX_CONSECUTIVE_ERRORS:]
    return len(tail) == MAX_CONSECUTIVE_ERRORS and all(item["outcome"] == "error" for item in tail)


def main() -> None:
    from powermind_rag.pipeline import MultimodalRAGPipeline

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrieval-only", action="store_true", help="compare search methods without any API calls")
    parser.add_argument("--note", default="", help="what changed since the last run")
    parser.add_argument("--suite", choices=SUITES, default="core")
    parser.add_argument("--mode", choices=MODES, default="standard")
    args = parser.parse_args()

    pipeline, suite = MultimodalRAGPipeline(), load_suite(args.suite)
    retrieval = evaluate_retrieval(pipeline, suite)
    print(json.dumps(retrieval, indent=2))
    if args.retrieval_only:
        return
    results: list[dict[str, Any]] = []
    for question in suite["questions"]:
        results.append(evaluate_question(pipeline, question, suite["document_ids"], args.mode))
        print(f"{question['id']} {results[-1]['outcome']}", flush=True)
        if too_many_errors(results):
            raise SystemExit(f"Stopped after repeated errors: {results[-1]['answer']}")
    report = build_report(pipeline.config, results, retrieval, args.note, args.suite, args.mode)
    print(json.dumps(report["summary"], indent=2))
    print(f"Saved {save_report(report)}")


if __name__ == "__main__":
    main()
