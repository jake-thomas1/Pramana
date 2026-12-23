# Pramana Service

This is the production multimodal RAG package used by Pramana. It is runnable as:

```powershell
python -m powermind_rag.cli ...
```

from the repo root.

See also:

- [Frontend Docs](../docs/frontend.md)
- [Backend Docs](../docs/backend.md)
- [AI Workflow Docs](../docs/ai_workflow.md)

## Default Pipeline

The default service flow is API-first:

- Embeddings: `BAAI/bge-base-en-v1.5`, which runs locally
- OCR: Mistral OCR
- Ingestion page VLM: Gemini first, NVIDIA Phi fallback
- Retrieval: BM25 + keyword + dense FAISS + RRF
- CRAG relevance: Gemini JSON-mode scoring
- Generation: NVIDIA hosted model
- Last visual check when not found: NVIDIA first, Gemini fallback

No local model is required by default.

## Optional Components

These remain available but are off by default:

- ColPali/byaldi visual index:
  `POWERMIND_ENABLE_COLPALI_VISUAL_INDEX=1`
- Local Qwen/Qwen-VL classes from earlier experiments.
- Lettuce verification code from earlier experiments.

Keep `POWERMIND_ENABLE_COLPALI_VISUAL_INDEX=0` for the API-first Pramana pipeline.

## Important Environment

```env
POWERMIND_STORAGE_DIR="D:\PowerMind\service\storage"
POWERMIND_DEVICE="api"

NVIDIA_KEY="..."
POWERMIND_EMBEDDING_PROVIDER="local"
LOCAL_EMBEDDING_MODEL="BAAI/bge-base-en-v1.5"
GEMINI_EMBEDDING_MODEL="gemini-embedding-2"
NVIDIA_EMBEDDING_MODEL="nvidia/nemotron-3.5-embed-1b"
NVIDIA_VLM_MODEL="nvidia/nemotron-3.5-super-vl-120b-a12b"
NVIDIA_GENERATION_MODEL="nvidia/nemotron-3.5-super-vl-120b-a12b"

MISTRAL_API_KEY="..."

GEMINI_API_KEY_1="..."
GEMINI_API_KEY_2="..."
GEMINI_API_KEY_3="..."
GEMINI_API_KEY_4="..."
GEMINI_API_KEY_5="..."
GEMINI_API_KEY_6="..."

POWERMIND_ENABLE_VISUAL_UNDERSTANDING="true"
POWERMIND_VISUAL_UNDERSTANDING_PROVIDER="gemini_nvidia"
POWERMIND_IMAGE_PROVIDER="nvidia_gemini"
POWERMIND_ENABLE_QUERY_VLM_FALLBACK="1"

POWERMIND_RELEVANCE_PROVIDER="gemini"
POWERMIND_ALLOW_LEXICAL_CRAG_FALLBACK="0"
POWERMIND_ENABLE_COLPALI_VISUAL_INDEX="0"
```

## Install

```powershell
cd D:\PowerMind\service
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps
```

## Ingest

```powershell
cd D:\PowerMind
python -m powermind_rag.cli ingest "D:\PowerMind\service\data\AEL_Earnings_Presentation_Q2-FY26_copy.pdf"
```

The command prints a visual analysis summary. If both hosted VLMs fail on any page, those pages are also saved to:

```text
service/storage/<document_id>/visual_page_failures.json
```

## Ask

```powershell
cd D:\PowerMind
python -m powermind_rag.cli ask "What is the consolidated total income in H1-26?" --show-timings
```

If stored embeddings were created with an older model, the first query auto-re-embeds them with the current NVIDIA embedder and saves the upgraded records.

## Test Set

Questions live in:

```text
service/tests.json
```

Run the built-in batch:

```powershell
cd D:\PowerMind
python -m powermind_rag.cli ask-batch --output service\outputs\qa_results.md --json-output service\outputs\qa_results.json
```

## Evaluation

`service/evals/questions.json` holds 26 questions about the three public reports, with answers and page numbers checked against the PDFs. Scoring is rule-based, so the same answer always gets the same score.

- **Dashboard:** open `/evals` on the website and choose **Run evaluation**. It takes a few minutes and uses the API keys.
- **Command line:** `python -m powermind_rag.evals --note "what changed"` from `service/`
- **Search only, no API calls:** add `--retrieval-only`

Reports are saved in `service/evals/results/`. Failed API calls are counted separately, not as wrong answers.

### Rebuilding a stored report

`python -m powermind_rag.rebuild data/report.pdf` (from `service/`) re-reads a PDF without calling any API. Tables are rebuilt from word positions, and AI page descriptions are kept only when their numbers appear in the PDF.

## Agent mode

For questions that need several facts or a calculation, `powermind_rag.agent` lets the model choose its own steps through native tool calls:

| Tool | What it does |
|---|---|
| `search` | Hybrid search, spread across pages |
| `read_page` | All text and tables on one page |
| `look_at_page` | Reads a chart from the page picture |
| `calculate` | Exact arithmetic, without running code |

- All tools are read-only, limited to the selected documents, and capped at 12 steps.
- Every figure and citation in the answer is checked against what the tools returned. Unsupported ones are sent back once, then flagged to the reader.
- `POST /agent/ask` streams each step as a JSON line.
- Compare modes with `python -m powermind_rag.evals --suite multistep --mode agent`.

## Questions that need every page

Search returns the few best passages, so it cannot answer "list all…", "how many…", "average…" or "summarise". For these, `powermind_rag.whole_document` has the model copy the records from each page. Filtering, counting and sorting are then done in code. Values that are not on the page are rejected, and the answer says so if a page could not be read.
